"""Optional Blender adapter. Bind once at neutral, then bake sampled poses.

Objects and pose bones must use ordinary rigid parenting. Only import this
module inside Blender. The engine has no Blender dependency.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from math import atan2, ceil, degrees, floor, isfinite

import bpy
from mathutils import Matrix, Quaternion, Vector

from .geometry import Head, Pose, interpolate_rotation, lerp


_FRONT = Vector((0, 1, 0))
_ROTATIONS = ("rotation_euler", "rotation_quaternion", "rotation_axis_angle")


def _unit(xyz):
    v = Vector(xyz)
    if len(v) != 3 or not isfinite(v.length) or v.length < 1e-10:
        raise ValueError("Expected a nonzero finite xyz direction")
    return v.normalized()


def _world(joint):
    if isinstance(joint, bpy.types.PoseBone):
        return joint.id_data.matrix_world @ joint.matrix
    return joint.matrix_world


def _rotation(matrix):
    axes = matrix.to_3x3().normalized()
    if not axes.is_orthogonal or axes.determinant() < 0.999:
        raise ValueError("A gaze joint has mirrored, degenerate or sheared axes")
    return axes.to_quaternion()


def _under(joint, head):
    while joint:
        if joint == head:
            return True
        if isinstance(joint, bpy.types.PoseBone):
            if not joint.bone.use_inherit_rotation:
                return False
            joint = joint.parent or joint.id_data
        elif joint.parent_type == "BONE" and joint.parent:
            joint = joint.parent.pose.bones[joint.parent_bone]
        else:
            joint = joint.parent
    return False


def _curves(joint):
    ad = joint.id_data.animation_data
    if not ad or not ad.action:
        return
    action = ad.action
    if hasattr(action, "layers") and action.is_action_layered:
        if ad.action_slot:
            for layer in action.layers:
                for strip in layer.strips:
                    bag = strip.channelbag(ad.action_slot)
                    if bag:
                        yield from bag.fcurves
    else:
        yield from action.fcurves


def _check_output(joint):
    # Reject ambiguous writes before inserting the first key. Actions on
    # other bones of the same armature are common and stay editable.
    paths = {joint.path_from_id(attr) for attr in _ROTATIONS}
    ad = joint.id_data.animation_data
    if any(not c.mute and c.influence for c in joint.constraints):
        raise ValueError(f"{joint.name}: bake onto an unconstrained rotation control")
    if ad:
        if any(f.data_path in paths for f in (*ad.drivers, *_curves(joint))):
            raise ValueError(f"{joint.name}: output already has rotation keys or drivers")
        if ad.action and ad.action.users - int(ad.action.use_fake_user) > 1:
            raise ValueError(f"{joint.name}: make its shared action single-user before baking")
        if ad.use_nla and any(not track.mute and track.strips for track in ad.nla_tracks):
            raise ValueError(f"{joint.name}: flatten active NLA before baking")
    if isinstance(joint, bpy.types.Object):
        if joint.delta_rotation_euler.to_matrix() != Matrix.Identity(3) or (
            joint.delta_rotation_quaternion.to_matrix() != Matrix.Identity(3)
        ):
            raise ValueError(f"{joint.name}: apply delta rotations before baking")


def _frame(scene, frame):
    scene.frame_set(floor(frame), subframe=frame - floor(frame))


@contextmanager
def _restore_frame(scene):
    frame, subframe = scene.frame_current, scene.frame_subframe
    try:
        yield
    finally:
        scene.frame_set(frame, subframe=subframe)


@dataclass(frozen=True)
class Reading:
    """Head pose, interocular distance in metres and head-local gaze rays."""

    center: tuple[float, float, float]
    head: tuple[float, float, float, float]
    ipd: float
    left: tuple[float, float, float]
    right: tuple[float, float, float]

    def errors(self, point):
        """Left and right deviations from a canonical point, in degrees."""
        local = Vector(Head(self.center, self.head).local(point))

        def angle(ray, x):
            a = Vector(ray)
            b = _unit(local - Vector((x, 0, 0)))
            return degrees(atan2(a.cross(b).length, a.dot(b)))

        return angle(self.left, -self.ipd / 2), angle(self.right, self.ipd / 2)


class Rig:
    """A neutral calibration for one head joint and its two eye joints."""

    def __init__(self, head, left, right, *, forward=None, up=(0, 0, 1), eye_axis=None):
        if head == left or head == right or left == right:
            raise ValueError("Expected three distinct joints")
        self.scene = bpy.context.scene
        bpy.context.view_layer.update()
        self.head = head
        self.eyes = (left, right)
        self._meters = self.scene.unit_settings.scale_length
        a, b = (_world(j).translation for j in self.eyes)
        self._origin = (a + b) / 2
        x = _unit(b - a)
        if forward is None:
            y = _unit(Vector(up).cross(x))
        else:
            y = _unit(forward)
            lateral = _unit(y.cross(Vector(up)))
            if lateral.dot(x) < 0.99:
                raise ValueError("Check anatomical left/right, forward and up against eye centers")
            # Preserve the actual eye baseline, even for a slightly tilted
            # bind pose or rounded forward/up hints.
            y = _unit(y - x * y.dot(x))
        self._base = Matrix((x, y, x.cross(y))).transposed().to_quaternion()
        inv = self._base.inverted()
        self.ipd = (b - a).length * self._meters
        pivot = _world(head).translation
        self.neck = tuple(inv @ (self._origin - pivot) * self._meters)
        self._rest = inv @ _rotation(_world(head))
        self._straight = []
        self._axes = []
        if eye_axis is None or len(eye_axis) == 3:
            eye_axis = (eye_axis, eye_axis)
        if len(eye_axis) != 2:
            raise ValueError("eye_axis must be one xyz vector or a left/right pair")
        for j, axis in zip(self.eyes, eye_axis):
            neutral = inv @ _rotation(_world(j))
            ray = neutral.inverted() @ _FRONT if axis is None else _unit(axis)
            self._axes.append(ray)
            self._straight.append((neutral @ ray).rotation_difference(_FRONT) @ neutral)

    def point(self, world_xyz):
        """Map a Blender world point to canonical metres, relative to the bind pose."""
        return tuple(self._base.inverted() @ (Vector(world_xyz) - self._origin) * self._meters)

    def sample(self):
        """Read the currently evaluated scene. Call view_layer.update() after manual edits."""
        eyes = [_world(j) for j in self.eyes]
        a, b = [m.translation for m in eyes]
        frame = _rotation(_world(self.head)) @ self._rest.inverted()
        return Reading(
            self.point((a + b) / 2),
            tuple(self._base.inverted() @ frame),
            (b - a).length * self._meters,
            *(tuple(frame.inverted() @ _rotation(m) @ axis) for m, axis in zip(eyes, self._axes)),
        )

    def _fps(self, fps):
        if fps is None:
            fps = self.scene.render.fps / self.scene.render.fps_base
        if not isfinite(fps) or fps <= 0:
            raise ValueError("fps must be finite and positive")
        return fps

    def at(self, t, *, frame_start=1, fps=None):
        """Evaluate seconds from frame_start and restore the current time."""
        with _restore_frame(self.scene):
            _frame(self.scene, frame_start + t * self._fps(fps))
            return self.sample()

    def _capture(self, duration, read, frame_start, fps, sample_rate):
        fps = self._fps(fps)
        if not isfinite(duration) or duration <= 0:
            raise ValueError("duration must be finite and positive")
        rate = self._fps(sample_rate) if sample_rate is not None else 2 * fps
        count = max(1, ceil(duration * rate - 1e-10))
        samples = []
        with _restore_frame(self.scene):
            for i in range(count + 1):
                t = duration if i == count else i / rate
                _frame(self.scene, frame_start + t * fps)
                samples.append(read())

        def interval(t):
            t = min(max(t, 0.0), duration)
            i = min(floor(t * rate), count - 1)
            start, end = i / rate, duration if i + 1 == count else (i + 1) / rate
            return samples[i], samples[i+1], (t-start)/(end-start)
        return interval

    def motion(self, duration, *, frame_start=1, fps=None, sample_rate=None):
        """Read an existing take once, returning an interpolated Head(t) callable."""
        interval = self._capture(duration, self.sample, frame_start, fps, sample_rate)

        def head(t):
            a,b,u = interval(t)
            return Head(lerp(a.center,b.center,u), interpolate_rotation(a.head,b.head,u))
        return head

    def targets(self, marks, duration, *, frame_start=1, fps=None, sample_rate=None):
        """Capture named objects or pose bones, optionally (joint, local_xyz).

        Read all marks in one pass before baking. Local offsets use Blender
        units. Results are calibrated to this viewer in metres. The callbacks
        are pure and never seek the Blender scene during solving.
        """
        bindings = {}
        for name, spec in marks.items():
            if not isinstance(name,str) or not name.strip():
                raise ValueError("target names must be nonempty strings")
            joint, offset = spec if isinstance(spec,tuple) else (spec,(0.,0.,0.))
            if not isinstance(joint,(bpy.types.Object,bpy.types.PoseBone)):
                raise ValueError(f"{name} needs an object or pose bone")
            v = Vector(offset)
            if len(v)!=3 or not isfinite(v.length):
                raise ValueError(f"{name} needs a finite local offset")
            bindings[name] = (joint,v)
        if not bindings:
            raise ValueError("supply at least one target")

        def read():
            return {name:self.point(_world(joint) @ v)
                    for name,(joint,v) in bindings.items()}

        interval = self._capture(duration,read,frame_start,fps,sample_rate)

        def path(name):
            def sample(t):
                a,b,u = interval(t)
                return lerp(a[name],b[name],u)
            return sample
        return {name:path(name) for name in bindings}

    def _reproject(self, pose, current, rays):
        # The solver and Blender may sample a rotation key on different
        # temporal grids. Carry each eye's angular miss across to the actual
        # socket at this frame, preserving pursuit lag and misalignment.
        local = Vector(Head(pose.center, pose.head).local(pose.target))
        for i, eye in enumerate(self.eyes):
            offset = (i - .5) * self.ipd
            goal = local - Vector((offset, 0, 0))
            socket = self.point(_world(eye).translation)
            actual = current.inverted() @ self._base @ (Vector(pose.target) - Vector(socket))
            rays[i] = _unit(goal).rotation_difference(_unit(actual)) @ rays[i]

    def bake(self, poses, *, frame_start=1, fps=None, eyes_only=False):
        """Insert quaternion keys at frame_start + pose.time * fps. Return the key times."""
        fps = self._fps(fps)
        if not eyes_only and not all(_under(eye, self.head) for eye in self.eyes):
            raise ValueError("Both eyes must inherit rotation from the animated head")
        joints = list(self.eyes)
        if not eyes_only:
            joints.append(self.head)
        for joint in joints:
            _check_output(joint)

        # Solve before writing. All matrices are evaluated *before* applying
        # the new head rotation. The eyes inherit that change automatically.
        frames = []
        keys = [[] for _ in joints]
        with _restore_frame(self.scene):
            for pose in poses:
                frame = frame_start + pose.time * fps
                if not isfinite(frame) or (frames and frame <= frames[-1]):
                    raise ValueError("Expected finite, strictly increasing sample times")
                frames.append(frame)
                _frame(self.scene, frame)
                current = _rotation(_world(self.head)) @ self._rest.inverted()
                rays = [_unit(pose.left), _unit(pose.right)]
                if eyes_only and isinstance(pose, Pose):
                    self._reproject(pose, current, rays)
                desired = [
                    current @ _FRONT.rotation_difference(ray) @ straight
                    for ray, straight in zip(rays, self._straight)
                ]
                if not eyes_only:
                    q = Quaternion(pose.head)
                    if not isfinite(q.magnitude) or q.magnitude < 1e-10:
                        raise ValueError("Expected a finite nonzero head quaternion (wxyz)")
                    desired.append(self._base @ q.normalized() @ self._rest)
                for joint, track, target in zip(joints, keys, desired):
                    # Remove parent, parent-inverse and rest bone orientation.
                    local = _rotation(joint.matrix_basis) @ _rotation(_world(joint)).inverted() @ target
                    local.normalize()
                    if track and track[-1].dot(local) < 0:
                        local.negate()
                    track.append(local)
            if not frames:
                raise ValueError("No gaze samples to bake")

            for joint, track in zip(joints, keys):
                joint.rotation_mode = "QUATERNION"
                for frame, q in zip(frames, track):
                    joint.rotation_quaternion = q
                    if not joint.keyframe_insert(data_path="rotation_quaternion", frame=frame):
                        raise RuntimeError(f"Could not insert rotation keys on {joint.name}")
                path = joint.path_from_id("rotation_quaternion")
                for curve in _curves(joint):
                    if curve.data_path == path:
                        for key in curve.keyframe_points:
                            key.interpolation = "LINEAR"
                        curve.update()
        return frames


def bind(head, left, right, *, forward=None, up=(0, 0, 1), eye_axis=None):
    """Calibrate at the current neutral pose. Left and right are anatomical."""
    return Rig(head, left, right, forward=forward, up=up, eye_axis=eye_axis)


def bake(poses, head, left, right, *, frame_start=1, fps=None, eyes_only=False, **calibration):
    """Bind and bake once. Returns the reusable calibration for readback."""
    rig = bind(head, left, right, **calibration)
    rig.bake(poses, frame_start=frame_start, fps=fps, eyes_only=eyes_only)
    return rig

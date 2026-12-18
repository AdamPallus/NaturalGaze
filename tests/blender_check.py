"""Run with blender --background --factory-startup --python-exit-code 1 --python tests/blender_check.py."""
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from naturalgaze.blender import bake, bind  # noqa: E402

scene = bpy.context.scene
scene.render.fps = 25
scene.unit_settings.scale_length = 0.01
FRONT = Vector((0, 1, 0))


def empty(name, parent=None):
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    obj.parent = parent
    obj.rotation_mode = "QUATERNION"
    return obj


def near(actual, expected, tolerance=5e-6):
    error = (Vector(actual) - Vector(expected)).length
    assert error < tolerance, (error, actual, expected)


def rejects(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("Invalid input was accepted")


def samples():
    for i in range(8):
        q = Quaternion((0, 0, 1), -0.05 * i) @ Quaternion((1, 0, 0), 0.02 * i)
        q = q @ Quaternion((0, 1, 0), 0.03 * i)
        if i % 2:
            q.negate()
        yield SimpleNamespace(
            time=i / 20,
            head=tuple(q),
            left=tuple(Vector((0.1 + 0.02 * i, 1, -0.02 * i)).normalized()),
            right=tuple(Vector((-0.1 + 0.02 * i, 1, -0.02 * i)).normalized()),
        )


def check_objects():
    base = Quaternion((1, 2, 3), 0.82)
    rest = Quaternion((0, 1, 1), 0.77)
    pivot = Vector((2, 4, -2))
    parent = empty("body")
    parent.location = pivot
    for frame, q in ((2, base), (11, Quaternion((2, 3, 1), 0.25))):
        parent.rotation_quaternion = q
        parent.keyframe_insert("rotation_quaternion", frame=frame)
    head = empty("neck", parent)
    inverse = Quaternion((1, 2, 1), 0.15)
    head.matrix_parent_inverse = inverse.to_matrix().to_4x4()
    head.rotation_quaternion = inverse.inverted() @ rest
    eyes = [empty("left", head), empty("right", head)]
    axes = (Vector((1, 0, 0)), Vector((0, 0, -1)))
    for eye, axis, x in zip(eyes, axes, (-3.2, 3.2)):
        eye.location = rest.inverted() @ Vector((x, 0, 0))
        eye.rotation_quaternion = rest.inverted() @ axis.rotation_difference(FRONT)
    scene.frame_set(2)
    rig = bind(head, *eyes, forward=base @ FRONT, up=base @ Vector((0, 0, 1)), eye_axis=axes)
    near(rig.point(pivot + base @ Vector((3, 100, 7))), (0.03, 1, 0.07))
    assert abs(rig.sample().ipd - 0.064) < 1e-6
    rejects(lambda: rig.bake([*samples(), *samples()]))
    assert not head.animation_data and not eyes[0].animation_data
    frames = rig.bake(samples(), frame_start=2)
    assert scene.frame_current == 2 and frames[-1] == 10.75
    rejects(lambda: rig.bake(samples(), frame_start=2))
    for pose, frame in zip(samples(), frames):
        scene.frame_set(math.floor(frame), subframe=frame % 1)
        read = rig.sample()
        near(Quaternion(read.head) @ FRONT, Quaternion(pose.head) @ FRONT)
        for eye, axis, ray in zip(eyes, axes, (pose.left, pose.right)):
            near(eye.matrix_world.to_quaternion() @ axis, base @ Quaternion(pose.head) @ Vector(ray))
        near(read.left, pose.left)
        near(read.right, pose.right)
    print("PASS  objects, animated parent, inverse, axes, subframes, re-bake protection")


def check_bones():
    arm = bpy.data.armatures.new("test")
    rig_obj = bpy.data.objects.new("Actor", arm)
    scene.collection.objects.link(rig_obj)
    rig_obj.rotation_euler.z = math.radians(167)
    rig_obj.location = (-8, 7, 16)
    bpy.context.view_layer.objects.active = rig_obj
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, origin, direction, parent=None):
        b = arm.edit_bones.new(name)
        b.head = origin
        b.tail = b.head + Vector(direction)
        b.parent = parent
        b.roll = 0.1
        return b

    spine = bone("spine", (0, 0, 0), (0, 0, 21))
    skull = bone("head", (0, 0, 21), (0, 0, 15), spine)
    bone("L", (-3.2, 8, 30), (0, 2, 0), skull)
    bone("R", (3.2, 8, 30), (0, 2, 0), skull)
    bpy.ops.object.mode_set(mode="OBJECT")
    spine, head, left, right = (rig_obj.pose.bones[name] for name in ("spine", "head", "L", "R"))
    for frame, angle in ((1, 0), (10, 0.12)):
        spine.rotation_quaternion = Quaternion((1, 1, 0), angle)
        spine.keyframe_insert("rotation_quaternion", frame=frame)
    scene.frame_set(1)
    rig = bake(samples(), head, left, right, fps=20)
    near(rig.neck, (0, .08, .09))
    marks = rig.targets({'face': (head,(0,1,0))},.35,fps=20,sample_rate=20)
    for pose in samples():
        read = rig.at(pose.time, fps=20)
        near(Quaternion(read.head) @ FRONT, Quaternion(pose.head) @ FRONT)
        near(read.left, pose.left)
        near(read.right, pose.right)
        assert abs(read.ipd - 0.064) < 1e-6
        scene.frame_set(round(pose.time * 20) + 1)
        near(marks['face'](pose.time),rig.point(rig_obj.matrix_world @ head.matrix @ Vector((0,1,0))))
        for bone, ray in ((left, pose.left), (right, pose.right)):
            near(bone.matrix.to_quaternion() @ FRONT, Quaternion(pose.head) @ Vector(ray))
    print("PASS  pose bones, shared armature action, moving spine, rotated armature")


def check_animated_head():
    head = empty("existing take")
    head.rotation_mode = "XYZ"
    head.location = (4, 2, 7)
    eyes = (empty("L", head), empty("R", head))
    eyes[0].location, eyes[1].location = (-3.2, 8, 11), (3.2, 8, 11)
    for frame in (3, 12):
        f = frame - 3
        head.rotation_euler = (0.03*f, 0.05*f, 0.07*f)
        head.location.x = 4 + f
        head.keyframe_insert("rotation_euler", frame=frame)
        head.keyframe_insert("location", frame=frame)
    scene.frame_set(3)
    rig = bind(head, *eyes)
    near(rig.neck, (0, .08, .11))
    assert abs(rig.ipd - .064) < 1e-6
    motion = rig.motion(.36, frame_start=3)
    half = rig.motion(.28, frame_start=3, sample_rate=25)
    near(half(.28).center, motion(.28).center)
    near(half(1).center, motion(.28).center)
    near(half(.1).center, (Vector(half(.08).center) + Vector(half(.12).center))/2)
    near(rig.motion(.331, frame_start=3)(.331).center, rig.at(.331, frame_start=3).center)
    rejects(lambda: rig.bake(samples(), frame_start=3))
    action = head.animation_data.action
    target = Vector((1, 99, 18))
    mark = Vector(rig.point(target))
    saved, poses = [], []
    for i in range(10):
        t = i / 25
        read = rig.at(t, frame_start=3)
        assert scene.frame_current == 3
        saved.append(read)
        local = Vector(motion(t).local(mark))
        rays = [(local - Vector((side * read.ipd / 2, 0, 0))).normalized() for side in (-1, 1)]
        poses.append(SimpleNamespace(time=t, left=rays[0], right=rays[1]))
    rig.bake(poses, frame_start=3, eyes_only=True)
    assert head.rotation_mode == "XYZ" and head.animation_data.action == action
    for i, original in enumerate(saved):
        scene.frame_set(3 + i)
        near(rig.sample().center, original.center)
        near(rig.sample().head, original.head)
        assert max(rig.sample().errors(mark)) < .001
        for eye in eyes:
            near(eye.matrix_world.to_quaternion() @ FRONT, (target - eye.matrix_world.translation).normalized())
    print("PASS  eyes-only, existing Euler keys, translation, exact binocular world fixation")


def check_engine():
    """Run the real controller through Blender, including a nonzero neck offset."""
    from naturalgaze import Gaze, Strabismus

    head = empty("Core")
    head.location = (-13, 11, 8)
    head.rotation_quaternion = Quaternion((0, 0, 1), 0.72)
    eyes = (empty("L", head), empty("R", head))
    eyes[0].location, eyes[1].location = (-3.2, 8, 11), (3.2, 8, 11)
    scene.frame_set(1)
    rig = bind(head, *eyes)
    gaze = Gaze(ipd=rig.ipd, neck=rig.neck)
    mark = (1.0, 1.35, -0.1)
    gaze.look(0, (0, 2, 0)).look(.75, mark)
    poses = list(gaze.sample(duration=2, fps=50))
    rig.bake(poses)
    for pose in poses:
        read = rig.at(pose.time)
        near(read.center, pose.center)
        near(read.left, pose.left)
        near(read.right, pose.right)
        near(read.errors(pose.target), pose.errors(rig.ipd), .001)
    assert max(rig.at(2).errors(mark)) < .001

    # Transfer a fresh pair of eyes onto the generated head take.
    fresh = (empty("L", head), empty("R", head))
    fresh[0].location, fresh[1].location = eyes[0].location, eyes[1].location
    rig = bind(head, *fresh)
    motion = rig.motion(2, sample_rate=100)
    mark = (.28, 1.35, 0)
    gaze = Gaze(ipd=rig.ipd, head=motion).look(0, mark)
    rig.bake(gaze.sample(duration=2, fps=50), eyes_only=True)
    errors = [max(rig.at(i / 50).errors(mark)) for i in range(101)]
    assert max(errors) < .001, max(errors)
    print(f"PASS  Gaze to Blender, recaptured take, worst fixation error {max(errors):.7f} deg")

    # Reprojection for mismatched sampling rates must preserve the angular
    # deviation of the other eye, including when the viewing eye changes.
    fresh = (empty("L", head), empty("R", head))
    fresh[0].location, fresh[1].location = eyes[0].location, eyes[1].location
    rig = bind(head, *fresh)
    gaze = Gaze(ipd=rig.ipd, head=rig.motion(2, sample_rate=37),
                strabismus=Strabismus("exo", 12, "A", 8))
    poses = gaze.look(0, mark).switch(.92, "right").sample(duration=2, fps=50)
    rig.bake(poses, eyes_only=True)
    for pose in poses:
        near(rig.at(pose.time).errors(mark), pose.errors(rig.ipd), .001)
    print("PASS  A-pattern exotropia and fixation transfer, 37 Hz capture and 50 Hz bake")


check_objects()
check_bones()
check_animated_head()
check_engine()


def check_named_targets():
    """A directed shot with a moving target, including a local offset and a cut."""
    from naturalgaze import Performance

    head = empty("Director")
    left, right = empty("Viewer L", head), empty("Viewer R", head)
    left.location, right.location = (-3.2, 6.6, 4.4), (3.2, 6.6, 4.4)
    page = empty("Letter")
    page.location = (0, 47.6, -19.9)
    listener = empty("Listener")
    for f,x in [(1,0.), (28,0.), (44,36.), (51,36.)]:
        listener.location = (x, 100., 4.4)
        listener.keyframe_insert('location',frame=f)
    scene.frame_set(1)
    rig = bind(head,left,right)
    scene.frame_set(14,subframe=.25)
    marks = rig.targets({'page.word':(page,(8.4,0,0)), 'listener':listener},
                        2.,sample_rate=100)
    assert scene.frame_current == 14 and abs(scene.frame_subframe-.25)<1e-6
    near(marks['page.word'](.4),(.084,.41,-.243))
    near(marks['listener'](2.),(.36,.934,0.))
    actor = Performance(marks,neck=rig.neck,ipd=rig.ipd)
    actor.look_at('page.word',at=0).look_at('listener',at=.48)
    poses = actor.sample(2.,fps=100)
    assert actor.sample(2.,fps=100,start=1.25) == poses[125:]
    rig.bake(poses)
    for pose in poses[::4]:
        sample = rig.at(pose.time)
        near(sample.errors(pose.target),pose.errors(rig.ipd),.002)
        near(sample.center,pose.center)
    print("PASS  named moving object and page offset, timeline cut, sampled head and eyes")


check_named_targets()

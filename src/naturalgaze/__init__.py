"""Plausible binocular gaze for animation. Metres, seconds, degrees and WXYZ."""
from .alignment import Strabismus
from .geometry import Head, Pose, bearing, direction, rotate, rotation
from .solver import Gaze
from .performance import Performance, Finding

__all__ = ['Performance', 'Finding', 'Gaze', 'Head', 'Pose', 'Strabismus', 'bearing', 'direction', 'rotate', 'rotation']
__version__ = '0.3.0'

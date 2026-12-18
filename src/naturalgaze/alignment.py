"""Signed horizontal deviation from bifoveal demand. Positive values are exo."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Strabismus:
    kind: str
    angle: float
    pattern: str | None = None
    spread: float = 0.
    fixating: str = 'left'
    curve: tuple[tuple[float, float], ...] = ()

    def __post_init__(self):
        if self.kind not in ('exo', 'eso', 'exotropia', 'esotropia'):
            raise ValueError("kind must be 'exo' or 'eso'")
        if self.fixating not in ('left', 'right'):
            raise ValueError("fixating must be 'left' or 'right'")
        if not all(isfinite(x) and x >= 0 for x in (self.angle, self.spread)):
            raise ValueError("angle and spread must be finite and nonnegative")
        if self.pattern not in ('A', 'V', None) or (self.spread and not self.pattern):
            raise ValueError("spread requires an A or V pattern")
        if self.pattern and not self.spread:
            raise ValueError("specify spread in degrees for the A or V pattern")
        if self.curve:
            if self.pattern or self.angle:
                raise ValueError("custom signed curve requires angle=0 and no pattern")
            curve = tuple((float(a), float(b)) for a, b in self.curve)
            if (len(curve) < 2 or any(not isfinite(a+b) for a, b in curve)
                    or any(a[0] >= b[0] for a, b in zip(curve, curve[1:]))):
                raise ValueError("curve needs at least two finite knots in increasing elevation")
            object.__setattr__(self, 'curve', curve)

    def deviation(self, elevation: float) -> float:
        if self.curve:
            last_x, last_y = self.curve[0]
            for x, y in self.curve[1:]:
                if elevation < x:
                    return last_y + (y-last_y)*max(0., (elevation-last_x)/(x-last_x))
                last_x, last_y = x, y
            return last_y
        primary = self.angle if self.kind.startswith('ex') else -self.angle
        sign = 1 if self.pattern == 'V' else -1
        return primary + sign*self.spread*max(-.5, min(.5, elevation/50))

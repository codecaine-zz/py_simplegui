"""Convenience root re-export so `import rad_stdlib` works directly from the repository root."""

from py_simplegui.rad import *  # noqa: F401, F403
from py_simplegui import rad as _mod

__doc__ = _mod.__doc__
__all__ = _mod.__all__

"""Convenience root re-export so `import simple_cli` works directly from the repository root."""

from py_simplegui.simplecli import *  # noqa: F401, F403
from py_simplegui import simplecli as _mod

__doc__ = _mod.__doc__
__all__ = _mod.__all__

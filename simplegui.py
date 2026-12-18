"""Convenience root re-export so `import simplegui` works directly from the repository root."""

from py_simplegui import *  # noqa: F401, F403
from py_simplegui import simplegui as _ns

__doc__ = _ns.__doc__

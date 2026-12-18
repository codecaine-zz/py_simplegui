"""Codecaine File Manager for Python (`py_simplegui.filemanager`).

Pure Python port based strictly on `/Users/codecaine/bun_rad_studio`.
"""
from .fm_cli import is_file_manager_cli_invocation, run_file_manager_cli
from .fm_core import FmContext, create_context
from .fm_paths import FmError
from .fm_server import (
    API_OPERATIONS,
    API_OPERATIONS_MAP,
    APP_ID,
    APP_NAME,
    APP_VERSION,
    FileManagerServer,
    start_file_manager_server,
)
from .fm_studio import create_file_manager_studio, main

__all__ = [
    "API_OPERATIONS",
    "API_OPERATIONS_MAP",
    "APP_ID",
    "APP_NAME",
    "APP_VERSION",
    "FileManagerServer",
    "FmContext",
    "FmError",
    "create_context",
    "create_file_manager_studio",
    "is_file_manager_cli_invocation",
    "main",
    "run_file_manager_cli",
    "start_file_manager_server",
]

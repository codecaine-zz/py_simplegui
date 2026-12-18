"""Focused backend engines for `cli_apps/`."""

from __future__ import annotations

from .app_bundler_engine import (
    bundle_icon,
    bundle_linux_icon,
    bundle_windows_icon,
    ensure_assets_copied,
    generate_linux_desktop_entry,
    generate_plist,
    generate_windows_manifest,
    sanitize_bundle_name,
)
from .fd_engine import (
    execute_fd_search,
    native_fd,
    native_rip,
    native_ripgrep,
    native_sd,
    parse_duration_ms,
    parse_size_filter,
    run_fd_command,
)
from .jq_engine import evaluateBunJsonQuery, evaluate_json_query
from .launcher_engine import DetectedApp, launch_application, scan_all_applications, toggle_favorite
from .math_engine import evaluateSafeMath, evaluate_safe_math
from .rad_catalog import RAD_MODULES_CATALOG
from .rip_engine import (
    bury_targets,
    decompose_graveyard,
    generate_completions,
    get_graveyard_dir,
    get_graveyard_stats,
    inspect_targets,
    seance_graveyard,
    unbury_targets,
)
from .system_engine import SI_CATEGORIES, SI_METHODS, execute_si_method

__all__ = [
    "DetectedApp",
    "RAD_MODULES_CATALOG",
    "SI_CATEGORIES",
    "SI_METHODS",
    "bundle_icon",
    "bundle_linux_icon",
    "bundle_windows_icon",
    "bury_targets",
    "decompose_graveyard",
    "ensure_assets_copied",
    "evaluateBunJsonQuery",
    "evaluateSafeMath",
    "evaluate_json_query",
    "evaluate_safe_math",
    "execute_fd_search",
    "execute_si_method",
    "generate_completions",
    "generate_linux_desktop_entry",
    "generate_plist",
    "generate_windows_manifest",
    "get_graveyard_dir",
    "get_graveyard_stats",
    "inspect_targets",
    "launch_application",
    "native_fd",
    "native_rip",
    "native_ripgrep",
    "native_sd",
    "parse_duration_ms",
    "parse_size_filter",
    "run_fd_command",
    "sanitize_bundle_name",
    "scan_all_applications",
    "seance_graveyard",
    "toggle_favorite",
    "unbury_targets",
]

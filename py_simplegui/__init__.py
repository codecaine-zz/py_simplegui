"""py_simplegui — Lightweight, fluent Python RAD GUI toolkit & visual designer powered by pywebview."""

from __future__ import annotations

from typing import Any

from .controls import SimpleControlRef
from .dialogs import DialogResult, SimpleDialogs
from .dx_helpers import (
    AUTOFORM_PRESETS,
    CRON_PRESETS,
    NODE_GRAPH_PRESETS,
    UNIT_PRESETS,
    UndoRedoController,
    compile_query_predicate,
    compile_query_sql,
    convert_unit_value,
    describe_cron,
    encode_qr_matrix,
    encode_qr_svg,
    get_next_cron_runs,
)
from .host import BrowserHostServer, HostedHub, HostedSession
from .system import (
    clear_clipboard,
    copy_to_clipboard,
    desktop_dir,
    documents_dir,
    downloads_dir,
    get_app_state_dir,
    get_displays,
    get_env_info,
    get_primary_display,
    get_system_places,
    home_dir,
    is_screenshot_mode,
    load_state_from_file,
    notify,
    open_path,
    open_url,
    read_clipboard_text,
    redact_system_info,
    reveal_in_folder,
    save_state_to_file,
    temp_dir,
)
from .themes import (
    DEFAULT_FAVORITE_SIMPLEGUI_THEMES,
    SIMPLEGUI_THEMES,
    build_semantic_palette,
    fx_css_vars,
    fx_root_attrs,
    get_saved_theme,
    get_semantic_colors,
    get_syntax_palette,
    get_theme,
    get_theme_fx,
    get_theme_keys,
    is_fx_theme,
    list_themes,
    register_theme,
    save_theme,
    semantic_css_vars,
)
from . import filemanager
from .window import SimpleWindow, should_persist_control


def create_window(
    title: str = "SimpleGUI Application",
    width: int = 860,
    height: int = 620,
    options: dict[str, Any] | None = None,
    **kwargs: Any,
) -> SimpleWindow:
    """Create a new `SimpleWindow` desktop application window."""
    return SimpleWindow(title=title, width=width, height=height, options=options, **kwargs)


new_window = create_window
new_simple_window = create_window
createWindow = create_window
newWindow = create_window
newSimpleWindow = create_window


class _SimpleGuiNamespace:
    """Namespace mirror of `bun_rad_studio`'s `simplegui` import (`from py_simplegui import simplegui`)."""

    SimpleWindow = SimpleWindow
    SimpleControlRef = SimpleControlRef
    SimpleDialogs = SimpleDialogs
    DialogResult = DialogResult
    SIMPLEGUI_THEMES = SIMPLEGUI_THEMES
    DEFAULT_FAVORITE_SIMPLEGUI_THEMES = DEFAULT_FAVORITE_SIMPLEGUI_THEMES

    @staticmethod
    def create_window(*args: Any, **kwargs: Any) -> SimpleWindow:
        return create_window(*args, **kwargs)

    createWindow = create_window
    newWindow = create_window
    newSimpleWindow = create_window
    new_simple_window = create_window
    get_theme = staticmethod(get_theme)
    getTheme = staticmethod(get_theme)
    get_theme_keys = staticmethod(get_theme_keys)
    getThemeKeys = staticmethod(get_theme_keys)
    list_themes = staticmethod(list_themes)
    listThemes = staticmethod(list_themes)
    get_saved_theme = staticmethod(get_saved_theme)
    getSavedTheme = staticmethod(get_saved_theme)
    save_theme = staticmethod(save_theme)
    saveTheme = staticmethod(save_theme)
    register_theme = staticmethod(register_theme)
    registerTheme = staticmethod(register_theme)
    get_theme_fx = staticmethod(get_theme_fx)
    getThemeFx = staticmethod(get_theme_fx)
    is_fx_theme = staticmethod(is_fx_theme)
    isFxTheme = staticmethod(is_fx_theme)
    get_semantic_colors = staticmethod(get_semantic_colors)
    getSemanticColors = staticmethod(get_semantic_colors)
    get_syntax_palette = staticmethod(get_syntax_palette)
    getSyntaxPalette = staticmethod(get_syntax_palette)
    save_state_to_file = staticmethod(save_state_to_file)
    saveStateToFile = staticmethod(save_state_to_file)
    load_state_from_file = staticmethod(load_state_from_file)
    loadStateFromFile = staticmethod(load_state_from_file)
    home_dir = staticmethod(home_dir)
    homeDir = staticmethod(home_dir)
    desktop_dir = staticmethod(desktop_dir)
    desktopDir = staticmethod(desktop_dir)
    downloads_dir = staticmethod(downloads_dir)
    downloadsDir = staticmethod(downloads_dir)
    documents_dir = staticmethod(documents_dir)
    documentsDir = staticmethod(documents_dir)
    temp_dir = staticmethod(temp_dir)
    tempDir = staticmethod(temp_dir)


simplegui = _SimpleGuiNamespace()

__all__ = [
    "AUTOFORM_PRESETS",
    "BrowserHostServer",
    "CRON_PRESETS",
    "DEFAULT_FAVORITE_SIMPLEGUI_THEMES",
    "DialogResult",
    "HostedHub",
    "HostedSession",
    "NODE_GRAPH_PRESETS",
    "SIMPLEGUI_THEMES",
    "SimpleControlRef",
    "SimpleDialogs",
    "SimpleWindow",
    "UNIT_PRESETS",
    "UndoRedoController",
    "build_semantic_palette",
    "clear_clipboard",
    "compile_query_predicate",
    "compile_query_sql",
    "convert_unit_value",
    "copy_to_clipboard",
    "createWindow",
    "create_window",
    "describe_cron",
    "desktop_dir",
    "documents_dir",
    "downloads_dir",
    "encode_qr_matrix",
    "encode_qr_svg",
    "filemanager",
    "fx_css_vars",
    "fx_root_attrs",
    "get_app_state_dir",
    "get_displays",
    "get_env_info",
    "get_next_cron_runs",
    "get_primary_display",
    "get_saved_theme",
    "get_semantic_colors",
    "get_syntax_palette",
    "get_system_places",
    "get_theme",
    "get_theme_fx",
    "get_theme_keys",
    "home_dir",
    "is_fx_theme",
    "is_screenshot_mode",
    "list_themes",
    "load_state_from_file",
    "newSimpleWindow",
    "newWindow",
    "new_simple_window",
    "new_window",
    "notify",
    "open_path",
    "open_url",
    "read_clipboard_text",
    "redact_system_info",
    "register_theme",
    "reveal_in_folder",
    "save_state_to_file",
    "save_theme",
    "semantic_css_vars",
    "should_persist_control",
    "simplegui",
    "temp_dir",
]

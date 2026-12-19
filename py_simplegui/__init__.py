"""py_simplegui — Lightweight, fluent Python RAD GUI toolkit & visual designer powered by pywebview."""

from __future__ import annotations

from typing import Any

from .components import (
    PACK_AI_DEV_SIZES,
    PACK_GRID_VIZ_SIZES,
    UI_CLIENT_HTML,
    UI_DEFAULT_SIZES,
    get_ui_client_html,
    get_ui_default_sizes,
    render_ui_component,
)
from .controls import SimpleControlRef
from .dialogs import DIALOG_CLIENT_HTML, DialogResult, SimpleDialogs, psq, run_native_file_dialog
from .dx_helpers import (
    AUTOFORM_PRESETS,
    CRON_PRESETS,
    NODE_GRAPH_PRESETS,
    UNIT_PRESETS,
    UndoRedoController,
    attach_health_pill,
    attach_shortcut_help_modal,
    attach_undo_redo,
    build_auto_form,
    compile_query_predicate,
    compile_query_sql,
    convert_unit_value,
    describe_cron,
    encode_qr_matrix,
    encode_qr_svg,
    get_next_cron_runs,
)
from .host import (
    MAX_HOST_MESSAGE,
    BrowserHostServer,
    HostedHub,
    HostedSession,
    create_hosted_hub,
    hosted_page,
)
from .system import (
    PathWatcher,
    SingleInstanceLock,
    SleepInhibitor,
    build_notify_command,
    build_open_in_terminal_command,
    build_open_path_command,
    build_reveal_in_folder_command,
    clear_clipboard,
    clipboard,
    copy_to_clipboard,
    delete_secret,
    desktop_dir,
    documents_dir,
    downloads_dir,
    force_exit,
    get_app_cache_dir,
    get_app_config_dir,
    get_app_config_file,
    get_app_data_dir,
    get_app_log_dir,
    get_app_runtime_dir,
    get_app_state_dir,
    get_app_state_file,
    get_displays,
    get_env_info,
    get_primary_display,
    get_secret,
    get_system_appearance,
    get_system_places,
    home_dir,
    is_keychain_available,
    is_screenshot_mode,
    load_state_from_file,
    move_single_to_xdg_trash,
    move_to_trash,
    notify,
    open_external,
    open_external_target,
    open_in_editor,
    open_in_terminal,
    open_path,
    open_url,
    parse_linux_color_scheme,
    parse_mac_accent_color,
    parse_windows_dwm_accent,
    pick_file,
    pick_files,
    pick_folder,
    prevent_sleep,
    read_clipboard_image,
    read_clipboard_text,
    redact_system_info,
    request_single_instance_lock,
    resolve_user_path,
    reveal_in_folder,
    save_file_dialog,
    save_state_to_file,
    secrets,
    send_notification,
    set_dock_badge,
    set_secret,
    show_item_in_folder,
    temp_dir,
    trash_item,
    watch_path,
    watch_system_appearance,
    write_clipboard_image,
    write_file_atomic,
)
from .themes import (
    DEFAULT_FAVORITE_SIMPLEGUI_THEMES,
    FX_FALLBACK_THEMES,
    SIMPLEGUI_THEMES,
    VLANG_THEME_NAMES,
    auto_short_theme_name,
    build_semantic_palette,
    detect_theme_hardware,
    fx_css_vars,
    fx_root_attrs,
    get_fallback_theme_key,
    get_saved_theme,
    get_semantic_colors,
    get_short_theme_name,
    get_syntax_palette,
    get_theme,
    get_theme_fx,
    get_theme_keys,
    get_theme_names,
    get_themes,
    is_bright_accent_color,
    is_bright_color,
    is_fx_theme,
    list_short_themes,
    list_themes,
    register_theme,
    resolve_theme_for_hardware,
    save_theme,
    semantic_css_vars,
    srgb_to_display_p3,
)
from . import filemanager
from . import rad
from . import simplecli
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
    open_in_terminal = staticmethod(open_in_terminal)
    openInTerminal = staticmethod(open_in_terminal)
    open_in_editor = staticmethod(open_in_editor)
    openInEditor = staticmethod(open_in_editor)
    move_to_trash = staticmethod(move_to_trash)
    moveToTrash = staticmethod(move_to_trash)
    trashItem = staticmethod(trash_item)
    get_secret = staticmethod(get_secret)
    getSecret = staticmethod(get_secret)
    set_secret = staticmethod(set_secret)
    setSecret = staticmethod(set_secret)
    delete_secret = staticmethod(delete_secret)
    deleteSecret = staticmethod(delete_secret)
    is_keychain_available = staticmethod(is_keychain_available)
    isKeychainAvailable = staticmethod(is_keychain_available)
    watch_path = staticmethod(watch_path)
    watchPath = staticmethod(watch_path)
    get_system_appearance = staticmethod(get_system_appearance)
    getSystemAppearance = staticmethod(get_system_appearance)
    watch_system_appearance = staticmethod(watch_system_appearance)
    watchSystemAppearance = staticmethod(watch_system_appearance)
    request_single_instance_lock = staticmethod(request_single_instance_lock)
    requestSingleInstanceLock = staticmethod(request_single_instance_lock)
    prevent_sleep = staticmethod(prevent_sleep)
    preventSleep = staticmethod(prevent_sleep)
    set_dock_badge = staticmethod(set_dock_badge)
    setDockBadge = staticmethod(set_dock_badge)
    clipboard = clipboard
    secrets = secrets
    render_ui_component = staticmethod(render_ui_component)
    renderUIComponent = staticmethod(render_ui_component)
    UI_CLIENT_HTML = UI_CLIENT_HTML
    UI_DEFAULT_SIZES = UI_DEFAULT_SIZES
    PACK_AI_DEV_SIZES = PACK_AI_DEV_SIZES
    PACK_GRID_VIZ_SIZES = PACK_GRID_VIZ_SIZES
    DIALOG_CLIENT_HTML = DIALOG_CLIENT_HTML
    psq = staticmethod(psq)
    run_native_file_dialog = staticmethod(run_native_file_dialog)
    runNativeFileDialog = staticmethod(run_native_file_dialog)
    build_auto_form = staticmethod(build_auto_form)
    buildAutoForm = staticmethod(build_auto_form)
    attach_undo_redo = staticmethod(attach_undo_redo)
    attachUndoRedo = staticmethod(attach_undo_redo)
    attach_shortcut_help_modal = staticmethod(attach_shortcut_help_modal)
    attachShortcutHelpModal = staticmethod(attach_shortcut_help_modal)
    attach_health_pill = staticmethod(attach_health_pill)
    attachHealthPill = staticmethod(attach_health_pill)
    MAX_HOST_MESSAGE = MAX_HOST_MESSAGE
    create_hosted_hub = staticmethod(create_hosted_hub)
    createHostedHub = staticmethod(create_hosted_hub)
    hosted_page = staticmethod(hosted_page)
    hostedPage = staticmethod(hosted_page)
    FX_FALLBACK_THEMES = FX_FALLBACK_THEMES
    VLANG_THEME_NAMES = VLANG_THEME_NAMES
    auto_short_theme_name = staticmethod(auto_short_theme_name)
    autoShortThemeName = staticmethod(auto_short_theme_name)
    get_short_theme_name = staticmethod(get_short_theme_name)
    getShortThemeName = staticmethod(get_short_theme_name)
    list_short_themes = staticmethod(list_short_themes)
    listShortThemes = staticmethod(list_short_themes)
    get_themes = staticmethod(get_themes)
    getThemes = staticmethod(get_themes)
    get_theme_names = staticmethod(get_theme_names)
    getThemeNames = staticmethod(get_theme_names)
    get_fallback_theme_key = staticmethod(get_fallback_theme_key)
    getFallbackThemeKey = staticmethod(get_fallback_theme_key)
    detect_theme_hardware = staticmethod(detect_theme_hardware)
    detectThemeHardware = staticmethod(detect_theme_hardware)
    resolve_theme_for_hardware = staticmethod(resolve_theme_for_hardware)
    resolveThemeForHardware = staticmethod(resolve_theme_for_hardware)
    is_bright_color = staticmethod(is_bright_color)
    isBrightColor = staticmethod(is_bright_color)
    is_bright_accent_color = staticmethod(is_bright_accent_color)
    isBrightAccentColor = staticmethod(is_bright_accent_color)
    srgb_to_display_p3 = staticmethod(srgb_to_display_p3)
    srgbToDisplayP3 = staticmethod(srgb_to_display_p3)
    get_app_cache_dir = staticmethod(get_app_cache_dir)
    getAppCacheDir = staticmethod(get_app_cache_dir)
    get_app_config_dir = staticmethod(get_app_config_dir)
    getAppConfigDir = staticmethod(get_app_config_dir)
    get_app_config_file = staticmethod(get_app_config_file)
    getAppConfigFile = staticmethod(get_app_config_file)
    get_app_data_dir = staticmethod(get_app_data_dir)
    getAppDataDir = staticmethod(get_app_data_dir)
    get_app_log_dir = staticmethod(get_app_log_dir)
    getAppLogDir = staticmethod(get_app_log_dir)
    get_app_runtime_dir = staticmethod(get_app_runtime_dir)
    getAppRuntimeDir = staticmethod(get_app_runtime_dir)
    get_app_state_file = staticmethod(get_app_state_file)
    getAppStateFile = staticmethod(get_app_state_file)
    resolve_user_path = staticmethod(resolve_user_path)
    resolveUserPath = staticmethod(resolve_user_path)
    open_external = staticmethod(open_external)
    openExternal = staticmethod(open_external)
    open_external_target = staticmethod(open_external_target)
    openExternalTarget = staticmethod(open_external_target)
    show_item_in_folder = staticmethod(show_item_in_folder)
    showItemInFolder = staticmethod(show_item_in_folder)
    write_file_atomic = staticmethod(write_file_atomic)
    writeFileAtomic = staticmethod(write_file_atomic)
    force_exit = staticmethod(force_exit)
    forceExit = staticmethod(force_exit)
    build_notify_command = staticmethod(build_notify_command)
    buildNotifyCommand = staticmethod(build_notify_command)
    build_open_in_terminal_command = staticmethod(build_open_in_terminal_command)
    buildOpenInTerminalCommand = staticmethod(build_open_in_terminal_command)
    build_open_path_command = staticmethod(build_open_path_command)
    buildOpenPathCommand = staticmethod(build_open_path_command)
    build_reveal_in_folder_command = staticmethod(build_reveal_in_folder_command)
    buildRevealInFolderCommand = staticmethod(build_reveal_in_folder_command)
    move_single_to_xdg_trash = staticmethod(move_single_to_xdg_trash)
    moveSingleToXdgTrash = staticmethod(move_single_to_xdg_trash)
    parse_mac_accent_color = staticmethod(parse_mac_accent_color)
    parseMacAccentColor = staticmethod(parse_mac_accent_color)
    parse_windows_dwm_accent = staticmethod(parse_windows_dwm_accent)
    parseWindowsDwmAccent = staticmethod(parse_windows_dwm_accent)
    parse_linux_color_scheme = staticmethod(parse_linux_color_scheme)
    parseLinuxColorScheme = staticmethod(parse_linux_color_scheme)


simplegui = _SimpleGuiNamespace()

__all__ = [
    "AUTOFORM_PRESETS",
    "BrowserHostServer",
    "CRON_PRESETS",
    "DEFAULT_FAVORITE_SIMPLEGUI_THEMES",
    "DIALOG_CLIENT_HTML",
    "DialogResult",
    "FX_FALLBACK_THEMES",
    "HostedHub",
    "HostedSession",
    "MAX_HOST_MESSAGE",
    "NODE_GRAPH_PRESETS",
    "PACK_AI_DEV_SIZES",
    "PACK_GRID_VIZ_SIZES",
    "PathWatcher",
    "SIMPLEGUI_THEMES",
    "SimpleControlRef",
    "SimpleDialogs",
    "SimpleWindow",
    "SingleInstanceLock",
    "SleepInhibitor",
    "UI_CLIENT_HTML",
    "UI_DEFAULT_SIZES",
    "UNIT_PRESETS",
    "UndoRedoController",
    "VLANG_THEME_NAMES",
    "attach_health_pill",
    "attach_shortcut_help_modal",
    "attach_undo_redo",
    "auto_short_theme_name",
    "build_auto_form",
    "build_notify_command",
    "build_open_in_terminal_command",
    "build_open_path_command",
    "build_reveal_in_folder_command",
    "build_semantic_palette",
    "clear_clipboard",
    "clipboard",
    "compile_query_predicate",
    "compile_query_sql",
    "convert_unit_value",
    "copy_to_clipboard",
    "createWindow",
    "create_hosted_hub",
    "create_window",
    "delete_secret",
    "describe_cron",
    "desktop_dir",
    "detect_theme_hardware",
    "documents_dir",
    "downloads_dir",
    "encode_qr_matrix",
    "encode_qr_svg",
    "filemanager",
    "force_exit",
    "fx_css_vars",
    "fx_root_attrs",
    "get_app_cache_dir",
    "get_app_config_dir",
    "get_app_config_file",
    "get_app_data_dir",
    "get_app_log_dir",
    "get_app_runtime_dir",
    "get_app_state_dir",
    "get_app_state_file",
    "get_displays",
    "get_env_info",
    "get_fallback_theme_key",
    "get_next_cron_runs",
    "get_primary_display",
    "get_saved_theme",
    "get_secret",
    "get_semantic_colors",
    "get_short_theme_name",
    "get_syntax_palette",
    "get_system_appearance",
    "get_system_places",
    "get_theme",
    "get_theme_fx",
    "get_theme_keys",
    "get_theme_names",
    "get_themes",
    "get_ui_client_html",
    "get_ui_default_sizes",
    "home_dir",
    "hosted_page",
    "is_bright_accent_color",
    "is_bright_color",
    "is_fx_theme",
    "is_keychain_available",
    "is_screenshot_mode",
    "list_short_themes",
    "list_themes",
    "load_state_from_file",
    "move_single_to_xdg_trash",
    "move_to_trash",
    "newSimpleWindow",
    "newWindow",
    "new_simple_window",
    "new_window",
    "notify",
    "open_external",
    "open_external_target",
    "open_in_editor",
    "open_in_terminal",
    "open_path",
    "open_url",
    "parse_linux_color_scheme",
    "parse_mac_accent_color",
    "parse_windows_dwm_accent",
    "pick_file",
    "pick_files",
    "pick_folder",
    "prevent_sleep",
    "psq",
    "rad",
    "read_clipboard_image",
    "read_clipboard_text",
    "redact_system_info",
    "register_theme",
    "render_ui_component",
    "request_single_instance_lock",
    "resolve_theme_for_hardware",
    "resolve_user_path",
    "reveal_in_folder",
    "run_native_file_dialog",
    "save_file_dialog",
    "save_state_to_file",
    "save_theme",
    "secrets",
    "semantic_css_vars",
    "send_notification",
    "set_dock_badge",
    "set_secret",
    "should_persist_control",
    "show_item_in_folder",
    "simplecli",
    "simplegui",
    "srgb_to_display_p3",
    "temp_dir",
    "trash_item",
    "watch_path",
    "watch_system_appearance",
    "write_clipboard_image",
    "write_file_atomic",
]

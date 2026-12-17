"""Active application and browser-tab context detection for automatic preset switching."""
from dataclasses import dataclass
import sys

BROWSER_BUNDLES = frozenset({
    'com.google.chrome',
    'com.google.chrome.beta',
    'com.google.chrome.canary',
    'com.google.chrome.dev',
    'com.apple.safari',
    'com.apple.safaritechnologypreview',
    'org.mozilla.firefox',
    'org.mozilla.firefoxdeveloperedition',
    'org.mozilla.nightly',
    'com.microsoft.edgemac',
    'com.microsoft.edgemac.beta',
    'com.microsoft.edgemac.dev',
    'com.brave.browser',
    'com.brave.browser.beta',
    'com.brave.browser.nightly',
    'company.thebrowser.browser',  # Arc
    'com.operasoftware.opera',
    'com.operasoftware.operagx',
    'com.vivaldi.vivaldi',
    'com.coccoc.coccoc',
    'com.coccoc.browser',
    'app.zen-browser.zen',
    'org.mozilla.zen',
    'com.kagi.kagimacos',  # Orion
    'org.chromium.chromium',
    'ai.perplexity.comet',
    'com.sigmaos.sigmaos.macos',
})

BROWSER_NAME_TOKENS = (
    'google chrome', 'chrome', 'safari', 'firefox', 'microsoft edge', 'msedge',
    'brave', 'arc', 'opera', 'vivaldi', 'coccoc', 'cốc cốc', 'chromium', 'zen', 'orion', 'comet',
)

WEBAPP_BUNDLE_PREFIXES = (
    'com.google.chrome.app.',
    'com.apple.safari.webapp.',
    'com.microsoft.edgemac.app.',
    'com.brave.browser.app.',
)

READING_BUNDLES = frozenset({
    'com.apple.preview',
    'com.apple.ibooksx',
    'com.apple.iwork.pages',
    'com.microsoft.word',
    'com.adobe.reader',
    'com.adobe.acrobat.pro',
    'com.readdle.pdfexpert-mac',
    'net.sourceforge.skim-app.skim',
    'com.amazon.kindle',
    'com.amazon.lassen',
    'md.obsidian',
    'notion.id',
    'com.goodnotes.goodnotes',
    'com.foxitsoftware.foxitpdfreader',
})

READING_NAME_TOKENS = (
    'preview', 'xem trước', 'acrobat', 'adobe reader', 'foxit', 'pdf expert',
    'sumatrapdf', 'winword', 'microsoft word', 'pages', 'books', 'kindle',
    'obsidian', 'notion', 'calibre', 'zotero', 'skim',
)

TIKTOK_BUNDLES = frozenset({
    'com.zhiliaoapp.musically',
    'com.ss.iphone.ugc.aweme',
    'com.tiktok.desktop',
})
SELF_BUNDLES = frozenset({'local.eye-hci.iris-studio'})
SYSTEM_WINDOW_OWNERS = frozenset({
    'windowmanager', 'window server', 'dock', 'control center', 'controlcenter',
    'notification center', 'notificationcenter', 'spotlight', 'systemuiserver',
    'wallpaper', 'loginwindow', 'screencaptureui', 'universalcontrol',
})
SYSTEM_BUNDLES = frozenset({
    'com.apple.windowmanager', 'com.apple.dock', 'com.apple.controlcenter',
    'com.apple.notificationcenterui', 'com.apple.spotlight', 'com.apple.systemuiserver',
    'com.apple.wallpaper.agent', 'com.apple.loginwindow',
})


@dataclass(frozen=True)
class ActiveContext:
    preset: str | None  # 'youtube', 'tiktok', 'browser', 'reading', 'default', or None (Iris Studio itself)
    app: str = ''
    title: str = ''
    ax_trusted: bool = True


def _is_browser(app_lower, bundle_lower):
    if bundle_lower in BROWSER_BUNDLES:
        return True
    return any(token == app_lower or token in app_lower for token in BROWSER_NAME_TOKENS)


def _is_webapp(bundle_lower):
    return any(bundle_lower.startswith(prefix) for prefix in WEBAPP_BUNDLE_PREFIXES)


def _is_reading_app(app_lower, bundle_lower):
    if bundle_lower in READING_BUNDLES:
        return True
    return any(token == app_lower or token in app_lower for token in READING_NAME_TOKENS)


def classify_context(app_name='', bundle_id='', window_title='', document=''):
    """Map frontmost app + window metadata to a preset id (or None for Iris Studio itself)."""
    app_lower = (app_name or '').strip().lower()
    bundle_lower = (bundle_id or '').strip().lower()
    title_lower = (window_title or '').strip().lower()
    doc_lower = (document or '').strip().lower()

    if (bundle_lower in SELF_BUNDLES
            or 'iris studio' in app_lower
            or 'eye hci · iris studio' in title_lower
            or 'iris studio · eye hci' in title_lower):
        return None

    is_browser = _is_browser(app_lower, bundle_lower)
    is_webapp = _is_webapp(bundle_lower)

    if bundle_lower in TIKTOK_BUNDLES or app_lower == 'tiktok':
        return 'tiktok'

    if (is_browser or is_webapp or app_lower in ('youtube', 'youtube music')):
        if ('tiktok.com' in doc_lower or 'tiktok' in title_lower
                or 'youtube.com/shorts' in doc_lower
                or 'instagram.com/reel' in doc_lower
                or 'facebook.com/reel' in doc_lower
                or '#shorts' in title_lower
                or 'shorts - youtube' in title_lower
                or 'shorts – youtube' in title_lower):
            return 'tiktok'
        if ('youtube.com' in doc_lower or 'youtu.be' in doc_lower
                or 'youtube' in title_lower or app_lower in ('youtube', 'youtube music')):
            return 'youtube'

    if _is_reading_app(app_lower, bundle_lower):
        return 'reading'

    if is_browser:
        if (doc_lower.endswith('.pdf') or '.pdf' in title_lower
                or 'docs.google.com/document' in doc_lower
                or 'google docs' in title_lower or 'google tài liệu' in title_lower):
            return 'reading'
        return 'browser'

    return 'default'


class _MacAXReader:
    """Lazy ctypes bridge to macOS ApplicationServices AXUIElement (zero extra dependencies)."""

    def __init__(self):
        import ctypes

        self.ctypes = ctypes
        self.as_lib = ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
        self.cf_lib = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')

        self.as_lib.AXIsProcessTrusted.restype = ctypes.c_bool
        self.as_lib.AXUIElementCreateSystemWide.restype = ctypes.c_void_p
        self.as_lib.AXUIElementCreateApplication.argtypes = [ctypes.c_int32]
        self.as_lib.AXUIElementCreateApplication.restype = ctypes.c_void_p
        self.as_lib.AXUIElementGetPid.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int32)]
        self.as_lib.AXUIElementGetPid.restype = ctypes.c_int32
        self.as_lib.AXUIElementCopyAttributeValue.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
        ]
        self.as_lib.AXUIElementCopyAttributeValue.restype = ctypes.c_int32

        self.cf_lib.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        self.cf_lib.CFStringCreateWithCString.restype = ctypes.c_void_p
        self.cf_lib.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        self.cf_lib.CFStringGetCString.restype = ctypes.c_bool
        self.cf_lib.CFStringGetTypeID.restype = ctypes.c_ulong
        self.cf_lib.CFURLGetTypeID.restype = ctypes.c_ulong
        self.cf_lib.CFURLGetString.argtypes = [ctypes.c_void_p]
        self.cf_lib.CFURLGetString.restype = ctypes.c_void_p
        self.cf_lib.CFArrayGetTypeID.restype = ctypes.c_ulong
        self.cf_lib.CFArrayGetCount.argtypes = [ctypes.c_void_p]
        self.cf_lib.CFArrayGetCount.restype = ctypes.c_long
        self.cf_lib.CFArrayGetValueAtIndex.argtypes = [ctypes.c_void_p, ctypes.c_long]
        self.cf_lib.CFArrayGetValueAtIndex.restype = ctypes.c_void_p
        self.cf_lib.CFGetTypeID.argtypes = [ctypes.c_void_p]
        self.cf_lib.CFGetTypeID.restype = ctypes.c_ulong
        self.cf_lib.CFRelease.argtypes = [ctypes.c_void_p]

        self._utf8 = 0x08000100
        self._str_type_id = self.cf_lib.CFStringGetTypeID()
        self._url_type_id = self.cf_lib.CFURLGetTypeID()
        self._arr_type_id = self.cf_lib.CFArrayGetTypeID()
        self._system_wide = self.as_lib.AXUIElementCreateSystemWide()
        self._attr_focused_app = self._cfstr('AXFocusedApplication')
        self._attr_focused_ui = self._cfstr('AXFocusedUIElement')
        self._attr_focused = self._cfstr('AXFocusedWindow')
        self._attr_main = self._cfstr('AXMainWindow')
        self._attr_windows = self._cfstr('AXWindows')
        self._attr_title = self._cfstr('AXTitle')
        self._attr_doc = self._cfstr('AXDocument')
        self._attr_url = self._cfstr('AXURL')

    def _cfstr(self, text):
        return self.cf_lib.CFStringCreateWithCString(None, text.encode('utf-8'), self._utf8)

    def _read_cfstr(self, ref):
        if not ref:
            return ''
        type_id = self.cf_lib.CFGetTypeID(ref)
        if type_id == self._url_type_id:
            ref = self.cf_lib.CFURLGetString(ref)
            if not ref:
                return ''
        elif type_id != self._str_type_id:
            return ''
        buf = self.ctypes.create_string_buffer(4096)
        if self.cf_lib.CFStringGetCString(ref, buf, len(buf), self._utf8):
            return buf.value.decode('utf-8', errors='replace')
        return ''

    def _copy_attr(self, elem, attr):
        out = self.ctypes.c_void_p()
        err = self.as_lib.AXUIElementCopyAttributeValue(elem, attr, self.ctypes.byref(out))
        return out.value if err == 0 and out.value else None

    def is_trusted(self):
        return bool(self.as_lib.AXIsProcessTrusted())

    def focused_pid(self):
        """Return the live focused application's PID via WindowServer (no NSRunLoop cache)."""
        if not self._system_wide:
            return None
        app_ref = self._copy_attr(self._system_wide, self._attr_focused_app)
        if not app_ref:
            return None
        try:
            pid = self.ctypes.c_int32(0)
            if self.as_lib.AXUIElementGetPid(app_ref, self.ctypes.byref(pid)) == 0 and pid.value > 0:
                return int(pid.value)
            return None
        finally:
            self.cf_lib.CFRelease(app_ref)

    def _read_window_attrs(self, win):
        title_ref = self._copy_attr(win, self._attr_title)
        doc_ref = self._copy_attr(win, self._attr_doc) or self._copy_attr(win, self._attr_url)
        try:
            title = self._read_cfstr(title_ref)
        finally:
            if title_ref:
                self.cf_lib.CFRelease(title_ref)
        try:
            doc = self._read_cfstr(doc_ref)
        finally:
            if doc_ref:
                self.cf_lib.CFRelease(doc_ref)
        return title, doc

    def window_info(self, pid):
        ax_app = self.as_lib.AXUIElementCreateApplication(int(pid))
        if not ax_app:
            return '', ''
        try:
            title, doc = '', ''
            for attr in (self._attr_focused, self._attr_main):
                win = self._copy_attr(ax_app, attr)
                if win:
                    try:
                        t, d = self._read_window_attrs(win)
                        title = title or t
                        doc = doc or d
                        if title or doc:
                            break
                    finally:
                        self.cf_lib.CFRelease(win)
            # Fallback to the frontmost entry in AXWindows when the app is behind a floating window.
            if not title and not doc:
                arr = self._copy_attr(ax_app, self._attr_windows)
                if arr:
                    try:
                        if self.cf_lib.CFGetTypeID(arr) == self._arr_type_id and self.cf_lib.CFArrayGetCount(arr) > 0:
                            first = self.cf_lib.CFArrayGetValueAtIndex(arr, 0)
                            if first:
                                title, doc = self._read_window_attrs(first)
                    finally:
                        self.cf_lib.CFRelease(arr)
            # Also try AXFocusedUIElement -> AXURL if document URL is still empty (helps Chromium/WebArea).
            if not doc:
                focused_ui = self._copy_attr(ax_app, self._attr_focused_ui)
                if focused_ui:
                    try:
                        url_ref = self._copy_attr(focused_ui, self._attr_url)
                        if url_ref:
                            try:
                                doc = self._read_cfstr(url_ref)
                            finally:
                                self.cf_lib.CFRelease(url_ref)
                    finally:
                        self.cf_lib.CFRelease(focused_ui)
            return title, doc
        finally:
            self.cf_lib.CFRelease(ax_app)


def is_accessibility_trusted():
    """Return True if macOS Accessibility API is granted (always True on other OSes)."""
    if sys.platform != 'darwin':
        return True
    try:
        return _get_mac_ax().is_trusted()
    except Exception:
        return False


_MAC_AX = None


def _get_mac_ax():
    global _MAC_AX
    if _MAC_AX is None:
        _MAC_AX = _MacAXReader()
    return _MAC_AX


def _pid_app_identity(pid, fallback_name=''):
    import AppKit

    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
    if app is None:
        return fallback_name, ''
    return str(app.localizedName() or fallback_name or ''), str(app.bundleIdentifier() or '')


def _is_self_app(app_name, bundle_id):
    return (bundle_id.strip().lower() in SELF_BUNDLES
            or 'iris studio' in (app_name or '').strip().lower())


def _cg_front_app(skip_self=True):
    """Query live on-screen layer-0 windows from WindowServer (immune to NSRunLoop caching)."""
    import Quartz

    wins = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID,
    ) or ()
    for win in wins:
        if win.get('kCGWindowLayer', 0) != 0:
            continue
        bounds = win.get('kCGWindowBounds') or {}
        if bounds.get('Width', 0) < 50 or bounds.get('Height', 0) < 50:
            continue
        owner = str(win.get('kCGWindowOwnerName') or '')
        pid = int(win.get('kCGWindowOwnerPID') or 0)
        if not pid or owner.strip().lower() in SYSTEM_WINDOW_OWNERS:
            continue
        app_name, bundle_id = _pid_app_identity(pid, owner)
        if bundle_id.strip().lower() in SYSTEM_BUNDLES:
            continue
        if skip_self and _is_self_app(app_name, bundle_id):
            continue
        cg_title = str(win.get('kCGWindowName') or '')
        return pid, app_name, bundle_id, cg_title
    return 0, '', '', ''


def _cg_window_title(pid):
    try:
        import Quartz

        wins = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGNullWindowID,
        ) or ()
        for win in wins:
            if win.get('kCGWindowOwnerPID') == pid and win.get('kCGWindowLayer', 0) == 0:
                name = win.get('kCGWindowName')
                if name:
                    return str(name)
    except Exception:
        pass
    return ''


def _detect_macos():
    pid = 0
    app_name = ''
    bundle_id = ''
    title = ''
    document = ''
    ax_trusted = True
    ax = None
    try:
        ax = _get_mac_ax()
        ax_trusted = ax.is_trusted()
        if ax_trusted:
            focused = ax.focused_pid()
            if focused:
                name, bid = _pid_app_identity(focused)
                if not _is_self_app(name, bid):
                    pid, app_name, bundle_id = focused, name, bid
    except Exception:
        ax_trusted = False

    cg_title = ''
    if not pid:
        pid, app_name, bundle_id, cg_title = _cg_front_app(skip_self=True)
    if not pid:
        return ActiveContext('default', ax_trusted=ax_trusted)

    if ax is not None and ax_trusted:
        try:
            title, document = ax.window_info(pid)
        except Exception:
            pass
    if not title:
        title = cg_title or _cg_window_title(pid)
    preset = classify_context(app_name, bundle_id, title, document)
    return ActiveContext(preset=preset, app=app_name, title=title, ax_trusted=ax_trusted)


def _detect_windows():
    import ctypes
    from pathlib import Path

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ActiveContext('default', ax_trusted=True)
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    title = buf.value

    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    app_name = ''
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if handle:
        try:
            exe_buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.c_ulong(len(exe_buf))
            if kernel32.QueryFullProcessImageNameW(handle, 0, exe_buf, ctypes.byref(size)):
                app_name = Path(exe_buf.value).stem
        finally:
            kernel32.CloseHandle(handle)
    preset = classify_context(app_name, '', title, '')
    return ActiveContext(preset=preset, app=app_name, title=title, ax_trusted=True)


def detect_context():
    """Inspect the active OS window and return its ActiveContext."""
    try:
        if sys.platform == 'darwin':
            return _detect_macos()
        if sys.platform == 'win32':
            return _detect_windows()
    except Exception:
        pass
    return ActiveContext('default', ax_trusted=True)

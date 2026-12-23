"""Foreground-only Win32 integration. No background hook or process-memory access."""
import ctypes as ct
from ctypes import wintypes as w
from pathlib import PureWindowsPath
import sys
import os

CLIENTS = {"pathofexile.exe", "pathofexile_x64.exe", "pathofexilesteam.exe",
           "pathofexile_x64steam.exe", "pathofexile2.exe", "pathofexile2steam.exe",
           "pathofexile_x64egs.exe", "pathofexileegs.exe"}
MOD = {"ctrl": 17, "alt": 18, "shift": 16, "win": 91}
KEY = {"esc": 27, "space": 32, "tab": 9, "enter": 13, "backspace": 8,
       "delete": 46, "insert": 45, "home": 36, "end": 35, "page up": 33,
       "page down": 34, "up": 38, "down": 40, "left": 37, "right": 39,
       "caps lock": 20, "num lock": 144, "scroll lock": 145,
       "print screen": 44, "pause": 19, "menu": 93}
KEY.update({f"f{i}": 111+i for i in range(1,25)})
KEY.update({c:ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})

if sys.platform == "win32":
    u, k = ct.windll.user32, ct.windll.kernel32
    u.GetForegroundWindow.restype = w.HWND
    u.GetWindowTextW.argtypes = (w.HWND, w.LPWSTR, ct.c_int)
    u.GetWindowThreadProcessId.argtypes = (w.HWND, ct.POINTER(w.DWORD))
    u.GetWindowRect.argtypes = (w.HWND, ct.POINTER(w.RECT))
    u.GetClipboardOwner.restype = w.HWND
    k.OpenProcess.restype = w.HANDLE
    k.QueryFullProcessImageNameW.argtypes = (w.HANDLE, w.DWORD, w.LPWSTR, ct.POINTER(w.DWORD))
    k.CloseHandle.argtypes = (w.HANDLE,)


def pid(hwnd):
    value = w.DWORD()
    if hwnd:
        u.GetWindowThreadProcessId(hwnd, ct.byref(value))
    return value.value


def own_window():
    return sys.platform == "win32" and pid(u.GetForegroundWindow()) == os.getpid()


def foreground():
    if sys.platform != "win32":
        return None
    hwnd = u.GetForegroundWindow()
    name = ct.create_unicode_buffer(256)
    if not hwnd or not u.GetWindowTextW(hwnd, name, 256):
        return None
    if name.value.strip().casefold() != "path of exile 2":
        return None
    handle = k.OpenProcess(0x1000, False, pid(hwnd))  # QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        path = ct.create_unicode_buffer(32768)
        size = w.DWORD(len(path))
        if k.QueryFullProcessImageNameW(handle, 0, path, ct.byref(size)):
            if PureWindowsPath(path.value).name.casefold() in CLIENTS:
                return hwnd
    finally:
        k.CloseHandle(handle)
    return None


class BlankFrameError(RuntimeError):
    """The capture succeeded but contained no usable pixels."""


def grab(visible=False):
    from PIL import ImageGrab
    hwnd = foreground()
    rect = w.RECT()
    if not hwnd or not u.GetWindowRect(hwnd, ct.byref(rect)):
        raise RuntimeError("Focus Path of Exile 2 first.")
    # Never retry a capture automatically. The separate visible-scan
    # shortcut is limited to a game covering the entire primary monitor.
    if visible:
        bounds = (rect.left, rect.top, rect.right, rect.bottom)
        primary = (0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1))
        if bounds != primary or foreground() != hwnd:
            raise RuntimeError("Visible scan requires PoE2 in Windowed Fullscreen on the primary display.")
        frame = ImageGrab.grab(bbox=bounds, all_screens=False, include_layered_windows=False)
    else:
        frame = ImageGrab.grab(window=hwnd)
    if foreground() != hwnd:
        raise RuntimeError("Focus changed during scan.")
    if frame.size != (rect.right-rect.left, rect.bottom-rect.top):
        raise RuntimeError("Use Windowed Fullscreen at native resolution.")
    if all(high - low <= 2 for low, high in frame.getextrema()):
        source = "Visible scan" if visible else "Game window capture"
        raise BlankFrameError(
            f"{source} returned a blank image.\n"
            "Use Windowed Fullscreen and wait for the inventory to appear.")
    return frame, (rect.left, rect.top)


def down(vk):
    return bool(u.GetAsyncKeyState(vk) & 0x8000)


def copy_item(root, done):
    """One manual copy. Only read text after the game owns a changed clipboard."""
    hwnd = foreground()
    if not hwnd:
        return done("")
    before = u.GetClipboardSequenceNumber()
    held = down(17)
    if not held:
        u.keybd_event(17, 0, 0, 0)
    try:
        if foreground() == hwnd:
            u.keybd_event(67, 0, 0, 0)
            u.keybd_event(67, 0, 2, 0)
    finally:
        if not held:
            u.keybd_event(17, 0, 2, 0)

    def read_once():
        text = ""
        if (foreground() == hwnd and before != u.GetClipboardSequenceNumber()
                and pid(u.GetClipboardOwner()) == pid(hwnd)):
            try:
                text = root.clipboard_get()
            except Exception:
                pass
        done(text if len(text) <= 65536 else "")
    root.after(170, read_once)


class Controls:
    def __init__(self, app):
        self.app = app
        self.window = None
        self.bind()

    def bind(self):
        self.bindings = []
        self.pressed = None
        for action, combo in self.app.hotkeys.items():
            if not combo:
                continue
            *mods, key = combo.split("+")
            if key in KEY:
                self.bindings.append((frozenset(mods), KEY[key], action))

    def tick(self):
        app = self.app
        try:
            hwnd = foreground()
            if not hwnd:
                if app._settings_win is None and not own_window() and (
                        self.window or app.root.winfo_viewable() or app._auto_hide_armed_at is not None):
                    app.hide()
                self.pressed = None
                self.window = None
                return
            self.window = hwnd
            mods = {m for m,key in MOD.items() if down(key)}
            if down(92):
                mods.add("win")
            keys = {key for _,key,_ in self.bindings if down(key)}
            last, self.pressed = self.pressed, keys
            if last is None or app._capture_key is not None:
                return
            if app.cfg["hide_on_click"] and app._auto_hide_armed_at is not None:
                if down(1) or down(2):
                    app.game_click()
                    return
            for expected,key,action in self.bindings:
                if key in keys-last and expected == mods and foreground() == hwnd:
                    app._action_handlers()[action]()
                    break
        finally:
            app.root.after(20, self.tick)

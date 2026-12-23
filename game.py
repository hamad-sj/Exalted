"""Foreground-only Win32 integration. No background hook or process-memory access."""
import ctypes as ct
from ctypes import wintypes as w
from pathlib import PureWindowsPath
import sys
import os
import time


class _KeyboardInput(ct.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", ct.c_size_t)]


class _MouseInput(ct.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD),
                ("flags", w.DWORD), ("time", w.DWORD), ("extra", ct.c_size_t)]


class _InputData(ct.Union):
    # INPUT's largest union member is MOUSEINPUT, even for keyboard input.
    _fields_ = [("keyboard", _KeyboardInput), ("mouse", _MouseInput)]


class _Input(ct.Structure):
    _fields_ = [("kind", w.DWORD), ("data", _InputData)]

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
    u.GetClipboardSequenceNumber.restype = w.DWORD
    u.OpenClipboard.argtypes = (w.HWND,)
    u.GetClipboardData.argtypes = (w.UINT,)
    u.GetClipboardData.restype = w.HANDLE
    k.GlobalSize.argtypes = (w.HANDLE,)
    k.GlobalSize.restype = ct.c_size_t
    k.GlobalLock.argtypes = (w.HANDLE,)
    k.GlobalLock.restype = ct.c_void_p
    k.GlobalUnlock.argtypes = (w.HANDLE,)
    u.SendInput.argtypes = (w.UINT, ct.POINTER(_Input), ct.c_int)
    u.SendInput.restype = w.UINT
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


def _send_copy(hwnd):
    """Submit a single Ctrl+C chord without releasing a user's held Ctrl."""
    keys = [(67, 0), (67, 2)]  # C down, C up
    if not down(MOD["ctrl"]):
        keys = [(17, 0), *keys, (17, 2)]
    events = (_Input * len(keys))()
    for event, (vk, flags) in zip(events, keys):
        event.kind = 1  # INPUT_KEYBOARD
        event.data.keyboard = _KeyboardInput(vk, u.MapVirtualKeyW(vk, 0), flags, 0, 0)
    if foreground() != hwnd:
        return False
    sent = u.SendInput(len(events), events, ct.sizeof(_Input))
    if 0 < sent < len(events):
        # Only release keys we pressed if Windows inserted part of the chord.
        pressed = {e.data.keyboard.vk for e in events[:sent]}
        releases = [e for e in events[sent:]
                    if e.data.keyboard.flags and e.data.keyboard.vk in pressed]
        if releases:
            u.SendInput(len(releases), (_Input * len(releases))(*releases), ct.sizeof(_Input))
    return sent == len(events)


def _clipboard_text():
    """Bound the Unicode read while the caller holds the clipboard open."""
    handle = u.GetClipboardData(13)  # CF_UNICODETEXT
    size = k.GlobalSize(handle) if handle else 0
    if size < 2:
        return ""
    ptr = k.GlobalLock(handle)
    if not ptr:
        return ""
    try:
        raw = ct.string_at(ptr, min(size // 2, 65537) * 2)
        text, end, _ = raw.decode("utf-16-le", errors="replace").partition("\0")
        return text if end else ""
    finally:
        k.GlobalUnlock(handle)


def _read_copy(sequence, hwnd, game_pid):
    """Check provenance under the same lock used for the read."""
    if not u.OpenClipboard(None):
        return "", "busy"
    try:
        if u.GetClipboardSequenceNumber() != sequence:
            return "", "changed"
        if foreground() != hwnd or pid(hwnd) != game_pid:
            return "", "focus"
        owner = u.GetClipboardOwner()
        if not owner:
            return "", "unowned"
        if pid(owner) != game_pid:
            return "", "foreign"
        text = _clipboard_text()
        if u.GetClipboardSequenceNumber() != sequence or foreground() != hwnd:
            return "", "changed"
        return (text, "") if text else ("", "text")
    finally:
        u.CloseClipboard()


def paste_unowned_item(sequence):
    """Only the explicit Paste button may request this particular unowned copy."""
    if not sequence or not (own_window() or foreground()) or not u.OpenClipboard(None):
        return ""
    try:
        if u.GetClipboardSequenceNumber() != sequence or u.GetClipboardOwner():
            return ""
        text = _clipboard_text()
        return text if u.GetClipboardSequenceNumber() == sequence else ""
    finally:
        u.CloseClipboard()


def copy_item(root, done):
    """Send once, then poll metadata without blocking Tk or repeating input."""
    hwnd = foreground()
    game_pid = pid(hwnd) if hwnd else 0
    if not game_pid:
        return done("", "focus")
    before = u.GetClipboardSequenceNumber()
    if not before:
        return done("", "unavailable")
    if not _send_copy(hwnd):
        return done("", "blocked")
    deadline = time.monotonic() + .8

    def poll():
        if foreground() != hwnd:
            return done("", "focus")
        sequence = u.GetClipboardSequenceNumber()
        reason = "unchanged"
        if sequence and sequence != before:
            if not u.GetClipboardOwner():
                reason = "unowned"
            else:
                text, reason = _read_copy(sequence, hwnd, game_pid)
                if text:
                    return done(text)
                if reason not in ("busy", "unowned"):
                    return done("", reason)
        if time.monotonic() >= deadline:
            if reason == "unowned":
                return done("", reason, sequence)
            return done("", reason)
        root.after(25, poll)

    root.after(25, poll)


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

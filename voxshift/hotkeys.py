"""Глобальные горячие клавиши Windows (работают, даже когда окно свёрнуто и вы в игре/Discord)."""
import ctypes
import threading
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
VK_LEFT, VK_RIGHT = 0x25, 0x27

CA = MOD_CONTROL | MOD_ALT

# id -> (модификаторы, клавиша, подпись)
HOTKEYS = {
    1: (CA, ord("V"), "Ctrl+Alt+V", "Включить / выключить эффект"),
    2: (CA, ord("N"), "Ctrl+Alt+N", "Выключить / включить микрофон"),
    3: (CA, VK_RIGHT, "Ctrl+Alt+→", "Следующий пресет"),
    4: (CA, VK_LEFT, "Ctrl+Alt+←", "Предыдущий пресет"),
    5: (CA, ord("S"), "Ctrl+Alt+S", "Остановить все звуки"),
}
for n in range(1, 10):
    HOTKEYS[100 + n] = (CA, ord(str(n)), f"Ctrl+Alt+{n}", f"Звук №{n} из саундборда")


class HotkeyThread(threading.Thread):
    def __init__(self, callback):
        super().__init__(daemon=True)
        self.callback = callback
        self.tid = None
        self.failed = []

    def run(self):
        self.tid = kernel32.GetCurrentThreadId()
        for hid, (mods, vk, label, _) in HOTKEYS.items():
            if not user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk):
                self.failed.append(label)
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.callback(int(msg.wParam))
        for hid in HOTKEYS:
            user32.UnregisterHotKey(None, hid)

    def stop(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)

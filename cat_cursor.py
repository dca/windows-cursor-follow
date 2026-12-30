"""黑貓游標跟隨（Windows）。執行：py cat_cursor.py [--size 1.0]

離開：Ctrl + Shift + F12
"""
import argparse
import ctypes
import sys
import time

import cat_draw
from cat_logic import RUN, Cat, Inputs

KEY_COLOR = "#010203"  # 這個顏色會變成透明，圖案不可使用

VK_LBUTTON, VK_RBUTTON, VK_SHIFT, VK_CONTROL, VK_F12 = 0x01, 0x02, 0x10, 0x11, 0x7B
# 視為「打字」的按鍵：Backspace、Enter、空白、0-9、A-Z、數字鍵盤、標點符號
TYPING_KEYS = [0x08, 0x0D, 0x20, *range(0x30, 0x3A), *range(0x41, 0x5B),
               *range(0x60, 0x70), *range(0xBA, 0xC1), *range(0xDB, 0xE0), 0xE2]

GWL_EXSTYLE = -20
# LAYERED（透明）| TRANSPARENT（滑鼠穿透）| TOOLWINDOW（不進工作列）| NOACTIVATE（不搶焦點）
EX_STYLES = 0x00080000 | 0x00000020 | 0x00000080 | 0x08000000


class Win32:
    def __init__(self):
        from ctypes import wintypes
        try:  # 必須在建立視窗前設定，座標才會與 GetCursorPos 一致
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        except (OSError, AttributeError):
            ctypes.WinDLL("user32").SetProcessDPIAware()
        u = self.u = ctypes.WinDLL("user32")
        self.point = wintypes.POINT()
        u.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        u.GetAsyncKeyState.argtypes = [ctypes.c_int]
        u.GetAsyncKeyState.restype = ctypes.c_short
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        u.GetWindowLongW.restype = ctypes.c_long
        u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        u.SetWindowLongW.restype = ctypes.c_long

    def bounds(self):
        """所有螢幕合起來的虛擬桌面範圍，左上角可能是負值。"""
        x, y, w, h = (self.u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        return x, y, x + w, y + h

    def cursor(self):
        """鎖定畫面或 UAC 期間會讀取失敗，此時沿用上次的位置。"""
        self.u.GetCursorPos(ctypes.byref(self.point))
        return self.point.x, self.point.y

    def down(self, vk):
        # 最高位：目前按著；最低位：上次查詢後曾按下（避免漏掉很快的點擊）
        return bool(self.u.GetAsyncKeyState(vk) & 0x8001)

    def held(self, vk):
        return bool(self.u.GetAsyncKeyState(vk) & 0x8000)

    def inputs(self):
        # 用 list 而非產生器，確保每個鍵的「曾按下」旗標每格都被清掉
        clicking = any([self.down(k) for k in (VK_LBUTTON, VK_RBUTTON)])
        typing = any([self.down(k) for k in TYPING_KEYS])
        return Inputs(self.cursor(), clicking, typing)

    def quit_pressed(self):
        return all(self.held(k) for k in (VK_CONTROL, VK_SHIFT, VK_F12))

    def make_overlay(self, hwnd):
        """Tk 可能在更新屬性時重設樣式，所以每格確認，缺了才補。"""
        style = self.u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if style & EX_STYLES != EX_STYLES:
            self.u.SetWindowLongW(hwnd, GWL_EXSTYLE, style | EX_STYLES)


class App:
    def __init__(self, size):
        import tkinter as tk
        self.win = Win32()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("Cat Cursor")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True, "-transparentcolor", KEY_COLOR)

        scale = size * self.root.winfo_fpixels("1i") / 96
        self.w, self.h = round(cat_draw.BASE_W * scale), round(cat_draw.BASE_H * scale)
        self.canvas = tk.Canvas(self.root, width=self.w, height=self.h,
                                bg=KEY_COLOR, highlightthickness=0)
        self.canvas.pack()

        x, y = self.win.cursor()
        self.cat = Cat(x - 110 * scale, y, self.win.bounds(), scale)
        self.win.inputs()  # 清掉啟動前累積的按鍵旗標
        self.alpha = None
        self.last = time.perf_counter()
        self.render()
        self.root.deiconify()
        self.root.update_idletasks()
        self.tick()

    def tick(self):
        if self.win.quit_pressed():
            self.root.destroy()
            return
        now = time.perf_counter()
        dt, self.last = min(now - self.last, 0.1), now
        self.cat.bounds = self.win.bounds()  # 螢幕配置可能中途改變
        self.cat.update(dt, self.win.inputs())
        self.render()
        self.root.after(16 if self.cat.state == RUN else 33, self.tick)

    def render(self):
        cat_draw.draw(self.canvas, self.cat)
        x, y = round(self.cat.x - self.w / 2), round(self.cat.y - self.h / 2)
        self.root.geometry(f"{self.w}x{self.h}+{x}+{y}")
        alpha = round(self.cat.alpha, 2)
        if alpha != self.alpha:
            self.alpha = alpha
            self.root.attributes("-alpha", alpha)
        self.win.make_overlay(int(self.root.wm_frame(), 16))


def parse_size(text):
    value = float(text)
    if not 0.3 <= value <= 4:
        raise argparse.ArgumentTypeError("size 必須介於 0.3 到 4")
    return value


def main():
    parser = argparse.ArgumentParser(description="黑貓游標跟隨（Windows）")
    parser.add_argument("--size", type=parse_size, default=1.0, help="大小倍率，預設 1.0")
    args = parser.parse_args()
    if sys.platform != "win32":
        sys.exit("此程式只能在 Windows 上執行。")
    App(args.size).root.mainloop()


if __name__ == "__main__":
    main()

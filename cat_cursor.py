"""貓咪游標跟隨（Windows）。執行：py cat_cursor.py [--size 160]

離開：Ctrl + Shift + F12
"""
import argparse
import ctypes
import sys
import time
import traceback
from ctypes import wintypes

import settings
from cat_logic import BASE_SIZE, RUN, STOP, Cat, Inputs

TITLE = "Cat Cursor"

VK_LBUTTON, VK_RBUTTON, VK_SHIFT, VK_CONTROL, VK_F12 = 0x01, 0x02, 0x10, 0x11, 0x7B
# 視為「打字」的按鍵：Backspace、Enter、空白、0-9、A-Z、數字鍵盤、標點符號
TYPING_KEYS = [0x08, 0x0D, 0x20, *range(0x30, 0x3A), *range(0x41, 0x5B),
               *range(0x60, 0x70), *range(0xBA, 0xC1), *range(0xDB, 0xE0), 0xE2]

WS_POPUP = 0x80000000
# LAYERED（逐像素透明）| TRANSPARENT（滑鼠穿透）| TOPMOST（置頂）
# | TOOLWINDOW（不進工作列）| NOACTIVATE（不搶焦點）
EX_STYLES = 0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000
SW_SHOWNOACTIVATE = 4
ULW_ALPHA = 2
AC_SRC_ALPHA = 1
PM_REMOVE = 1
WM_QUIT = 0x0012


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
                ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


def load_api():
    """載入 DLL 並宣告型別；64 位元下沒宣告的 handle 會被截斷。"""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    c_int, ptr, void_p = ctypes.c_int, ctypes.POINTER, ctypes.c_void_p
    w = wintypes
    for dll, name, restype, argtypes in (
        (kernel32, "GetModuleHandleW", w.HMODULE, [w.LPCWSTR]),
        (user32, "GetCursorPos", w.BOOL, [ptr(w.POINT)]),
        (user32, "GetAsyncKeyState", ctypes.c_short, [c_int]),
        (user32, "GetSystemMetrics", c_int, [c_int]),
        (user32, "GetDpiForSystem", w.UINT, []),
        (user32, "CreateWindowExW", w.HWND,
         [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, c_int, c_int, c_int, c_int,
          w.HWND, w.HMENU, w.HINSTANCE, void_p]),
        (user32, "ShowWindow", w.BOOL, [w.HWND, c_int]),
        (user32, "IsWindow", w.BOOL, [w.HWND]),
        (user32, "DestroyWindow", w.BOOL, [w.HWND]),
        (user32, "PeekMessageW", w.BOOL, [ptr(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]),
        (user32, "DispatchMessageW", w.LPARAM, [ptr(w.MSG)]),
        (user32, "UpdateLayeredWindow", w.BOOL,
         [w.HWND, w.HDC, ptr(w.POINT), ptr(w.SIZE), w.HDC, ptr(w.POINT),
          w.DWORD, ptr(BLENDFUNCTION), w.DWORD]),
        (gdi32, "CreateCompatibleDC", w.HDC, [w.HDC]),
        (gdi32, "CreateDIBSection", w.HBITMAP,
         [w.HDC, ptr(BITMAPINFOHEADER), w.UINT, ptr(void_p), w.HANDLE, w.DWORD]),
        (gdi32, "SelectObject", w.HGDIOBJ, [w.HDC, w.HGDIOBJ]),
        (gdi32, "DeleteObject", w.BOOL, [w.HGDIOBJ]),
        (gdi32, "DeleteDC", w.BOOL, [w.HDC]),
        (gdi32, "GdiFlush", w.BOOL, []),
    ):
        func = getattr(dll, name)
        func.restype, func.argtypes = restype, argtypes
    return user32, gdi32, kernel32


def check(result):
    if not result:
        raise ctypes.WinError(ctypes.get_last_error())
    return result


class Desktop:
    """讀取游標、按鍵與螢幕資訊。"""

    def __init__(self, user32):
        self.u = user32
        self.point = wintypes.POINT()

    def scale(self):
        return self.u.GetDpiForSystem() / 96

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


class Overlay:
    """逐像素 alpha 的置頂視窗，滑鼠會直接穿透。"""

    def __init__(self, user32, gdi32, kernel32, size):
        self.u, self.g, self.size = user32, gdi32, size
        self.shown = None
        self.dc = check(gdi32.CreateCompatibleDC(None))
        # 高度為負值表示由上往下排列，與 Pillow 相同
        header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), size, -size, 1, 32)
        self.bits = ctypes.c_void_p()
        self.bitmap = check(gdi32.CreateDIBSection(
            self.dc, ctypes.byref(header), 0, ctypes.byref(self.bits), None, 0))
        self.old_bitmap = gdi32.SelectObject(self.dc, self.bitmap)
        # 借用系統內建的 STATIC 類別，就不必自己註冊視窗程序
        self.hwnd = check(user32.CreateWindowExW(
            EX_STYLES, "STATIC", TITLE, WS_POPUP, 0, 0, size, size,
            None, None, kernel32.GetModuleHandleW(None), None))

    def show(self, image, x, y, alpha):
        """image 為 size×size 的 RGBa 圖；alpha 為整體不透明度 0–255。"""
        first = self.shown is None
        if not first and self.shown[0] is image and self.shown[1:] == (x, y, alpha):
            return
        if first or self.shown[0] is not image:
            data = image.tobytes("raw", "BGRa")
            self.g.GdiFlush()
            ctypes.memmove(self.bits, data, len(data))
        ok = self.u.UpdateLayeredWindow(
            self.hwnd, None, ctypes.byref(wintypes.POINT(x, y)),
            ctypes.byref(wintypes.SIZE(self.size, self.size)), self.dc,
            ctypes.byref(wintypes.POINT(0, 0)), 0,
            ctypes.byref(BLENDFUNCTION(0, 0, alpha, AC_SRC_ALPHA)), ULW_ALPHA)
        if first:  # 之後的失敗（例如切換顯示模式）下一格會再試
            check(ok)
            self.u.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        if ok:
            self.shown = (image, x, y, alpha)

    def pump(self):
        """處理視窗訊息；視窗被關閉時回傳 False。"""
        msg = wintypes.MSG()
        while self.u.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
            if msg.message == WM_QUIT:
                return False
            self.u.DispatchMessageW(ctypes.byref(msg))
        return bool(self.u.IsWindow(self.hwnd))

    def close(self):
        self.u.DestroyWindow(self.hwnd)
        self.g.SelectObject(self.dc, self.old_bitmap)
        self.g.DeleteObject(self.bitmap)
        self.g.DeleteDC(self.dc)


def run(size):
    from cat_sprites import Sprites

    # 必須在建立視窗前設定，座標與大小才會是實際像素
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    user32, gdi32, kernel32 = load_api()
    desktop = Desktop(user32)
    sprites = Sprites(size * desktop.scale())
    scale = sprites.size / BASE_SIZE
    paw = sprites.actions["paw"]
    x, y = desktop.cursor()
    cat = Cat(x - STOP * scale, y, desktop.bounds(), scale,
              paw_peak=paw.start_of(len(paw.images) // 2), paw_seconds=paw.seconds)
    overlay = Overlay(user32, gdi32, kernel32, sprites.size)
    try:
        desktop.inputs()  # 清掉啟動前累積的按鍵旗標
        last = time.perf_counter()
        while overlay.pump() and not desktop.quit_pressed():
            now = time.perf_counter()
            dt, last = min(now - last, 0.1), now
            cat.bounds = desktop.bounds()  # 螢幕配置可能中途改變
            cat.update(dt, desktop.inputs())
            fx, fy = cat.feet
            overlay.show(sprites.for_cat(cat), round(fx) - sprites.anchor[0],
                         round(fy) - sprites.anchor[1], round(cat.alpha * 255))
            time.sleep(0.015 if cat.state == RUN else 0.03)
    finally:
        overlay.close()


def parse_size(text):
    value = int(text)
    if not 48 <= value <= 512:
        raise argparse.ArgumentTypeError("size 必須介於 48 到 512")
    return value


def main():
    parser = argparse.ArgumentParser(description="貓咪游標跟隨（Windows）")
    parser.add_argument("--size", type=parse_size, default=settings.CAT_SIZE,
                        help="顯示大小（像素），預設取自 settings.py")
    args = parser.parse_args()
    if sys.platform != "win32":
        sys.exit("此程式只能在 Windows 上執行。")
    try:
        run(args.size)
    except Exception:
        if sys.stderr is not None:
            raise
        # 用 pythonw 啟動時沒有主控台，改用對話框顯示錯誤
        ctypes.WinDLL("user32").MessageBoxW(None, traceback.format_exc(), TITLE, 0x10)


if __name__ == "__main__":
    main()

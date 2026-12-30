//! 視窗、輸入與主迴圈。
use std::{
    io, mem, ptr, thread,
    time::{Duration, Instant},
};

use cat_cursor::{
    config,
    logic::{Bounds, Cat, Inputs, State, BASE_SIZE, STOP},
    sprites::{Image, Sprites},
};
use windows_sys::{
    core::w,
    Win32::{
        Foundation::{HWND, POINT, SIZE},
        Graphics::Gdi::*,
        System::LibraryLoader::GetModuleHandleW,
        UI::{HiDpi::*, Input::KeyboardAndMouse::*, WindowsAndMessaging::*},
    },
};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

pub fn main() {
    // 沒有主控台，錯誤一律用對話框顯示
    std::panic::set_hook(Box::new(|info| message_box(&info.to_string(), MB_ICONERROR)));
    if let Err(error) = run() {
        message_box(&error.to_string(), MB_ICONERROR);
    }
}

fn message_box(text: &str, icon: MESSAGEBOX_STYLE) {
    let text: Vec<u16> = text.encode_utf16().chain([0]).collect();
    unsafe { MessageBoxW(ptr::null_mut(), text.as_ptr(), w!("Cat Cursor"), MB_OK | icon) };
}

/// 設定檔不存在就用預設值；寫錯則提醒後仍以預設值執行。
fn configured_size() -> u32 {
    let path = std::env::current_exe().unwrap_or_default().with_file_name(config::FILE_NAME);
    let parsed = match std::fs::read_to_string(&path) {
        Ok(text) => config::parse_size(&text),
        Err(e) if e.kind() == io::ErrorKind::NotFound => return config::DEFAULT_SIZE,
        Err(e) => Err(format!("無法讀取（請以 UTF-8 編碼存檔）：{e}")),
    };
    parsed.unwrap_or_else(|e| {
        let text = format!("設定檔 {} 有問題，這次先用預設大小。\n\n{e}", config::FILE_NAME);
        message_box(&text, MB_ICONWARNING);
        config::DEFAULT_SIZE
    })
}

fn run() -> Result<()> {
    // 必須在建立任何視窗前設定，座標與大小才會是實際像素
    unsafe { SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE) };
    let dpi_scale = unsafe { GetDpiForSystem() } as f64 / 96.0;
    let sprites = Sprites::load(configured_size() as f64 * dpi_scale)?;
    let scale = sprites.side as f64 / BASE_SIZE;

    let mut input = Input { cursor: POINT { x: 0, y: 0 } };
    let (x, y) = input.read().cursor; // 同時清掉啟動前累積的按鍵旗標
    let mut cat = Cat::new(x - STOP * scale, y, desktop_bounds(), scale, sprites.paw_timing());
    let mut overlay = Overlay::new(sprites.side)?;
    let mut drawn = None;
    let mut last = Instant::now();
    while overlay.pump() && !quit_pressed() {
        let now = Instant::now();
        let dt = (now - last).as_secs_f64().min(0.1);
        last = now;
        cat.bounds = desktop_bounds(); // 螢幕配置可能中途改變
        cat.update(dt, input.read());

        let pose = sprites.pose(&cat);
        if drawn != Some(pose) {
            overlay.draw(&sprites.render(pose));
            drawn = Some(pose);
        }
        let (fx, fy) = cat.feet();
        overlay.present(
            fx.round() as i32 - sprites.anchor.0 as i32,
            fy.round() as i32 - sprites.anchor.1 as i32,
            (cat.alpha * 255.0).round() as u8,
        )?;
        thread::sleep(Duration::from_millis(if cat.state == State::Run { 15 } else { 30 }));
    }
    Ok(())
}

/// 所有螢幕合起來的虛擬桌面範圍，左上角可能是負值。
fn desktop_bounds() -> Bounds {
    let metric = |index| unsafe { GetSystemMetrics(index) } as f64;
    let (left, top) = (metric(SM_XVIRTUALSCREEN), metric(SM_YVIRTUALSCREEN));
    Bounds {
        left,
        top,
        right: left + metric(SM_CXVIRTUALSCREEN),
        bottom: top + metric(SM_CYVIRTUALSCREEN),
    }
}

/// 目前是否按著
fn held(vk: u16) -> bool {
    unsafe { GetAsyncKeyState(vk as i32) < 0 }
}

/// 目前按著，或上次查詢後曾按下（避免漏掉很快的點擊）
fn pressed(vk: u16) -> bool {
    unsafe { GetAsyncKeyState(vk as i32) as u16 & 0x8001 != 0 }
}

/// 不可短路，確保每個鍵的「曾按下」旗標每次都被清掉
fn any_pressed(keys: impl IntoIterator<Item = u16>) -> bool {
    keys.into_iter().fold(false, |any, vk| pressed(vk) | any)
}

fn quit_pressed() -> bool {
    [VK_CONTROL, VK_SHIFT, VK_F12].into_iter().all(held)
}

struct Input {
    cursor: POINT,
}

impl Input {
    fn read(&mut self) -> Inputs {
        // 鎖定畫面或 UAC 期間會讀取失敗，此時沿用上次的位置
        unsafe { GetCursorPos(&mut self.cursor) };
        // 視為「打字」：退格、Enter、空白、0-9、A-Z、數字鍵盤、標點符號
        let typing_keys = [VK_BACK, VK_RETURN, VK_SPACE, VK_OEM_102]
            .into_iter()
            .chain(VK_0..=VK_9)
            .chain(VK_A..=VK_Z)
            .chain(VK_NUMPAD0..=VK_DIVIDE)
            .chain(VK_OEM_1..=VK_OEM_3)
            .chain(VK_OEM_4..=VK_OEM_8);
        Inputs {
            cursor: (self.cursor.x as f64, self.cursor.y as f64),
            clicking: any_pressed([VK_LBUTTON, VK_RBUTTON]),
            typing: any_pressed(typing_keys),
        }
    }
}

/// 逐像素透明的置頂視窗，滑鼠會直接穿透。資源在程式結束時由系統回收。
struct Overlay {
    hwnd: HWND,
    dc: HDC,
    bits: *mut u8,
    side: usize,
    changed: bool,
    presented: Option<(i32, i32, u8)>,
}

impl Overlay {
    fn new(side: usize) -> Result<Self> {
        let px = side as i32;
        unsafe {
            let dc = CreateCompatibleDC(ptr::null_mut());
            if dc.is_null() {
                return Err(io::Error::last_os_error().into());
            }
            let mut info: BITMAPINFO = mem::zeroed();
            info.bmiHeader = BITMAPINFOHEADER {
                biSize: mem::size_of::<BITMAPINFOHEADER>() as u32,
                biWidth: px,
                biHeight: -px, // 負值表示由上往下排列
                biPlanes: 1,
                biBitCount: 32,
                biCompression: BI_RGB,
                ..mem::zeroed()
            };
            let mut bits = ptr::null_mut();
            let bitmap =
                CreateDIBSection(dc, &info, DIB_RGB_COLORS, &mut bits, ptr::null_mut(), 0);
            if bitmap.is_null() || bits.is_null() {
                return Err(io::Error::last_os_error().into());
            }
            SelectObject(dc, bitmap);
            // LAYERED 逐像素透明、TRANSPARENT 滑鼠穿透、TOOLWINDOW 不進工作列、NOACTIVATE 不搶焦點。
            // 借用系統內建的 STATIC 類別，就不必自己註冊視窗程序。
            let hwnd = CreateWindowExW(
                WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
                w!("STATIC"),
                w!("Cat Cursor"),
                WS_POPUP,
                0,
                0,
                px,
                px,
                ptr::null_mut(),
                ptr::null_mut(),
                GetModuleHandleW(ptr::null()),
                ptr::null(),
            );
            if hwnd.is_null() {
                return Err(io::Error::last_os_error().into());
            }
            Ok(Overlay { hwnd, dc, bits: bits.cast(), side, changed: false, presented: None })
        }
    }

    fn draw(&mut self, image: &Image) {
        assert_eq!(image.data.len(), self.side * self.side * 4);
        unsafe {
            GdiFlush();
            // SAFETY: bits 指向 side×side 的 32 位元點陣圖，長度已在上面確認
            ptr::copy_nonoverlapping(image.data.as_ptr(), self.bits, image.data.len());
        }
        self.changed = true;
    }

    /// 更新畫面；alpha 為整體不透明度。
    fn present(&mut self, x: i32, y: i32, alpha: u8) -> Result<()> {
        if !self.changed && self.presented == Some((x, y, alpha)) {
            return Ok(());
        }
        let size = SIZE { cx: self.side as i32, cy: self.side as i32 };
        let blend = BLENDFUNCTION {
            BlendOp: AC_SRC_OVER as u8,
            BlendFlags: 0,
            SourceConstantAlpha: alpha,
            AlphaFormat: AC_SRC_ALPHA as u8,
        };
        let ok = unsafe {
            UpdateLayeredWindow(
                self.hwnd,
                ptr::null_mut(),
                &POINT { x, y },
                &size,
                self.dc,
                &POINT { x: 0, y: 0 },
                0,
                &blend,
                ULW_ALPHA,
            )
        } != 0;
        if ok {
            if self.presented.is_none() {
                unsafe { ShowWindow(self.hwnd, SW_SHOWNOACTIVATE) };
            }
            self.presented = Some((x, y, alpha));
            self.changed = false;
        } else if self.presented.is_none() {
            // 只有第一次失敗才算錯誤；之後（例如切換顯示模式時）下一格會再試
            return Err(io::Error::last_os_error().into());
        }
        Ok(())
    }

    /// 處理視窗訊息；視窗被關閉時回傳 false。
    fn pump(&self) -> bool {
        unsafe {
            let mut msg: MSG = mem::zeroed();
            while PeekMessageW(&mut msg, ptr::null_mut(), 0, 0, PM_REMOVE) != 0 {
                if msg.message == WM_QUIT {
                    return false;
                }
                DispatchMessageW(&msg);
            }
            IsWindow(self.hwnd) != 0
        }
    }
}

//! 貓咪游標跟隨（Windows）。離開：Ctrl + Shift + F12
#![windows_subsystem = "windows"]

#[cfg(windows)]
mod win;

fn main() {
    #[cfg(windows)]
    win::main();
    #[cfg(not(windows))]
    eprintln!("此程式只能在 Windows 上執行。");
}

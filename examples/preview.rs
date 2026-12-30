//! 離線合成圖：把所有影格疊在不同背景上，檢查毛邊、鏡射與縮放。
//! 用法：cargo run --example preview -- docs/poses.png
use std::{fs::File, io::BufWriter};

use cat_cursor::sprites::{Pose, Sprites};

const BACKGROUNDS: [[u8; 3]; 4] =
    [[0x17, 0x66, 0xb6], [0x10, 0x10, 0x14], [0xff, 0xff, 0xff], [0x3f, 0x8f, 0x55]];
const COLUMNS: usize = 8;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::args().nth(1).ok_or("請指定輸出的 PNG 路徑")?;
    let sprites = Sprites::load(160.0)?;
    let side = sprites.side;
    let rows = [
        ("sit", false, 160),
        ("paw", false, 160),
        ("play", false, 160),
        ("sleep", false, 160),
        ("run", false, 160),
        ("run", true, 160),
        ("paw", true, 160),
        ("play", false, 96),
    ];
    let width = COLUMNS * side;
    let mut out = vec![0u8; width * rows.len() * side * 3];
    for (r, (action, faces_left, px)) in rows.into_iter().enumerate() {
        for c in 0..COLUMNS {
            let image = (c < sprites.frame_count(action))
                .then(|| sprites.render(Pose { action, index: c, px, faces_left }));
            let bg = BACKGROUNDS[c / 2];
            for i in 0..side * side {
                let [b, g, r_, a] = image
                    .as_ref()
                    .map_or([0; 4], |im| im.data[i * 4..i * 4 + 4].try_into().unwrap());
                let at = ((r * side + i / side) * width + c * side + i % side) * 3;
                for (k, color) in [r_, g, b].into_iter().enumerate() {
                    // 與 Windows 相同的預乘 alpha 混合
                    let under = (bg[k] as u32 * (255 - a as u32) + 127) / 255;
                    out[at + k] = (color as u32 + under).min(255) as u8;
                }
            }
        }
    }
    let file = BufWriter::new(File::create(path)?);
    let mut encoder = png::Encoder::new(file, width as u32, (rows.len() * side) as u32);
    encoder.set_color(png::ColorType::Rgb);
    encoder.write_header()?.write_image_data(&out)?;
    Ok(())
}

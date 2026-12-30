//! 內嵌的影格：解碼、縮放、鏡射成可直接交給 Windows 顯示的圖。
//!
//! 全程使用預乘 alpha 的 BGRA：縮放時透明像素的顏色不會滲進毛邊，
//! 而這也正是 UpdateLayeredWindow 要求的格式。
use std::collections::HashMap;

use serde::Deserialize;

use crate::logic::{Cat, PawTiming};

static MANIFEST: &str = include_str!("../assets/cat/manifest.json");
static FRAMES: &[(&str, &[u8])] = include!(concat!(env!("OUT_DIR"), "/frames.rs"));

type Error = Box<dyn std::error::Error>;

#[derive(Deserialize)]
struct Manifest {
    canvas: Canvas,
    baseline: f64,
    center_x: f64,
    actions: HashMap<String, ActionSpec>,
}

#[derive(Deserialize)]
struct Canvas {
    width: usize,
    height: usize,
}

#[derive(Deserialize)]
struct ActionSpec {
    frames: Vec<String>,
    fps: f64,
    #[serde(rename = "loop")]
    looping: bool,
    /// 優先於 fps
    durations_ms: Option<Vec<f64>>,
    /// 各格的水平校正（原圖像素，正值往右），讓腳在換格時留在原地
    offsets_x: Option<Vec<f64>>,
}

/// 正方形的預乘 BGRA 圖
#[derive(Clone, PartialEq)]
pub struct Image {
    pub side: usize,
    pub data: Vec<u8>,
}

struct Frame {
    image: Image,
    offset_x: f64,
    /// 這一格結束的時間（秒）
    end: f64,
}

struct Action {
    frames: Vec<Frame>,
    looping: bool,
}

impl Action {
    fn load(spec: &ActionSpec, side: usize) -> Result<Self, Error> {
        let count = spec.frames.len();
        let durations = spec.durations_ms.clone().unwrap_or_else(|| vec![1000.0 / spec.fps; count]);
        let offsets = spec.offsets_x.clone().unwrap_or_else(|| vec![0.0; count]);
        if count == 0 || durations.len() != count || offsets.len() != count {
            return Err("manifest 的 durations_ms 或 offsets_x 數量與影格不符".into());
        }
        let mut total_ms = 0.0;
        let mut frames = Vec::with_capacity(count);
        for ((name, ms), offset_x) in spec.frames.iter().zip(durations).zip(offsets) {
            total_ms += ms;
            frames.push(Frame { image: decode(name, side)?, offset_x, end: total_ms / 1000.0 });
        }
        Ok(Action { frames, looping: spec.looping })
    }

    fn seconds(&self) -> f64 {
        self.frames.last().unwrap().end
    }

    fn index_at(&self, t: f64) -> usize {
        let t = if self.looping { t % self.seconds() } else { t };
        self.frames.iter().position(|f| t < f.end).unwrap_or(self.frames.len() - 1)
    }
}

/// 決定畫面內容的所有條件；沒變就不必重畫。
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Pose {
    pub action: &'static str,
    pub index: usize,
    /// 縮放後的畫布邊長
    pub px: usize,
    pub faces_left: bool,
}

pub struct Sprites {
    /// 輸出圖的邊長，固定為偶數，讓鏡射軸剛好在正中央
    pub side: usize,
    /// 腳底中央在輸出圖中的位置，所有動作、大小、朝向都相同
    pub anchor: (usize, usize),
    source: f64,
    baseline: f64,
    center_x: f64,
    actions: HashMap<String, Action>,
}

impl Sprites {
    pub fn load(size: f64) -> Result<Self, Error> {
        let manifest: Manifest = serde_json::from_str(MANIFEST)?;
        let source = manifest.canvas.width;
        if manifest.canvas.height != source {
            return Err("影格畫布必須是正方形".into());
        }
        let mut actions = HashMap::new();
        for (name, spec) in &manifest.actions {
            actions.insert(name.clone(), Action::load(spec, source)?);
        }
        let side = ((size / 2.0).round() as usize).max(1) * 2;
        let anchor_y = (manifest.baseline * side as f64 / source as f64).round() as usize;
        Ok(Sprites {
            side,
            anchor: (side / 2, anchor_y),
            source: source as f64,
            baseline: manifest.baseline,
            center_x: manifest.center_x,
            actions,
        })
    }

    pub fn frame_count(&self, action: &str) -> usize {
        self.actions[action].frames.len()
    }

    /// 中間那格是掌伸得最遠的時候。
    pub fn paw_timing(&self) -> PawTiming {
        let paw = &self.actions["paw"];
        let peak = paw.frames.len() / 2;
        PawTiming {
            peak: if peak == 0 { 0.0 } else { paw.frames[peak - 1].end },
            total: paw.seconds(),
        }
    }

    pub fn pose(&self, cat: &Cat) -> Pose {
        let action = cat.state.action();
        Pose {
            action,
            index: self.actions[action].index_at(cat.anim_time),
            px: ((self.side as f64 * cat.size).round() as usize).clamp(1, self.side),
            faces_left: cat.faces_left,
        }
    }

    /// 把一格縮成邊長 px，腳底對齊 anchor。
    pub fn render(&self, pose: Pose) -> Image {
        let frame = &self.actions[pose.action].frames[pose.index];
        let small = resize(&frame.image, pose.px);
        let k = pose.px as f64 / self.source;
        let left = self.anchor.0 as f64 - (self.center_x - frame.offset_x) * k;
        let top = self.anchor.1 as f64 - self.baseline * k;
        let mut out = Image { side: self.side, data: vec![0; self.side * self.side * 4] };
        paste(&mut out, &small, left.round_ties_even() as isize, top.round_ties_even() as isize);
        if pose.faces_left {
            mirror(&mut out);
        }
        out
    }
}

fn decode(name: &str, side: usize) -> Result<Image, Error> {
    let (_, bytes) = FRAMES
        .iter()
        .find(|(n, _)| *n == name)
        .ok_or_else(|| format!("找不到影格 {name}"))?;
    let mut reader = png::Decoder::new(*bytes).read_info()?;
    let mut data = vec![0; reader.output_buffer_size()];
    let info = reader.next_frame(&mut data)?;
    if (info.color_type, info.bit_depth) != (png::ColorType::Rgba, png::BitDepth::Eight)
        || (info.width as usize, info.height as usize) != (side, side)
    {
        return Err(format!("影格 {name} 必須是 {side}x{side} 的 8 位元 RGBA PNG").into());
    }
    for p in data.chunks_exact_mut(4) {
        let a = p[3] as u32;
        let premultiply = |c: u8| ((c as u32 * a + 127) / 255) as u8;
        (p[0], p[1], p[2]) = (premultiply(p[2]), premultiply(p[1]), premultiply(p[0]));
    }
    Ok(Image { side, data })
}

/// 一個輸出像素要取用的來源範圍起點與權重（總和為 1）。
fn weights(from: usize, to: usize) -> Vec<(usize, Vec<f32>)> {
    // Hamming 濾波：縮小時平均所有來源像素，且沒有負權重，不會產生亮邊
    fn hamming(x: f64) -> f64 {
        if x == 0.0 {
            1.0
        } else if x.abs() >= 1.0 {
            0.0
        } else {
            let x = x * std::f64::consts::PI;
            x.sin() / x * (0.54 + 0.46 * x.cos())
        }
    }
    let ratio = from as f64 / to as f64;
    let support = ratio.max(1.0);
    (0..to)
        .map(|i| {
            let center = (i as f64 + 0.5) * ratio;
            let start = (center - support + 0.5).max(0.0) as usize;
            let end = ((center + support + 0.5) as usize).min(from);
            let raw: Vec<f64> =
                (start..end).map(|s| hamming((s as f64 + 0.5 - center) / support)).collect();
            let sum: f64 = raw.iter().sum();
            (start, raw.iter().map(|w| (w / sum) as f32).collect())
        })
        .collect()
}

fn resize(src: &Image, side: usize) -> Image {
    if side == src.side {
        return src.clone();
    }
    let weights = weights(src.side, side);
    // 先水平再垂直，中間結果保留小數
    let mut rows = vec![[0f32; 4]; side * src.side];
    for (y, line) in src.data.chunks_exact(src.side * 4).enumerate() {
        for (x, (start, ws)) in weights.iter().enumerate() {
            let out = &mut rows[y * side + x];
            for (p, w) in line[start * 4..].chunks_exact(4).zip(ws) {
                for c in 0..4 {
                    out[c] += p[c] as f32 * w;
                }
            }
        }
    }
    let mut data = Vec::with_capacity(side * side * 4);
    for (start, ws) in &weights {
        for x in 0..side {
            let mut sum = [0f32; 4];
            for (i, w) in ws.iter().enumerate() {
                let p = rows[(start + i) * side + x];
                for c in 0..4 {
                    sum[c] += p[c] * w;
                }
            }
            data.extend(sum.map(|v| v.round() as u8));
        }
    }
    Image { side, data }
}

/// 覆寫貼上，超出範圍的部分裁掉。
fn paste(dst: &mut Image, src: &Image, left: isize, top: isize) {
    let (d, s) = (dst.side as isize, src.side as isize);
    let (x0, x1) = (left.max(0), (left + s).min(d));
    if x0 >= x1 {
        return;
    }
    let len = (x1 - x0) as usize * 4;
    for y in top.max(0)..(top + s).min(d) {
        let to = ((y * d + x0) * 4) as usize;
        let from = (((y - top) * s + x0 - left) * 4) as usize;
        dst.data[to..to + len].copy_from_slice(&src.data[from..from + len]);
    }
}

fn mirror(image: &mut Image) {
    for row in image.data.chunks_exact_mut(image.side * 4) {
        let (pixels, _) = row.as_chunks_mut::<4>();
        pixels.reverse();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::logic::State;

    fn sprites() -> Sprites {
        Sprites::load(160.0).unwrap()
    }

    fn poses(s: &Sprites) -> Vec<Pose> {
        let mut all = Vec::new();
        for action in ["sit", "run", "paw", "play", "sleep"] {
            for index in 0..s.frame_count(action) {
                for px in [160, 96] {
                    all.push(Pose { action, index, px, faces_left: false });
                }
            }
        }
        all
    }

    fn alpha(image: &Image, x: usize, y: usize) -> u8 {
        image.data[(y * image.side + x) * 4 + 3]
    }

    #[test]
    fn every_state_has_frames() {
        let s = sprites();
        assert!(State::ALL.iter().all(|state| s.frame_count(state.action()) > 0));
        assert_eq!(poses(&s).len(), FRAMES.len() * 2); // 內嵌的影格都有用到
    }

    #[test]
    fn timing_follows_manifest() {
        let s = sprites();
        let at = |action: &str, times: &[f64]| -> Vec<usize> {
            times.iter().map(|&t| s.actions[action].index_at(t)).collect()
        };
        assert_eq!(at("sit", &[0.0, 1.79, 1.85, 1.95, 2.1, 2.13]), [0, 0, 1, 2, 3, 0]);
        assert_eq!(at("run", &[0.0, 0.15, 0.75, 0.85]), [0, 1, 7, 0]);
        assert_eq!(at("paw", &[0.0, s.paw_timing().peak, 0.7, 99.0]), [0, 2, 4, 4]);
    }

    #[test]
    fn feet_on_same_row_and_nothing_clipped() {
        let s = sprites();
        for pose in poses(&s) {
            let im = s.render(pose);
            let bottom = (0..160).rev().find(|&y| (0..160).any(|x| alpha(&im, x, y) > 127));
            assert!((bottom.unwrap() + 1).abs_diff(s.anchor.1) <= 1, "{pose:?}");
            for i in 0..160 {
                // 忽略看不見的殘點
                let edge = [(i, 0), (i, 159), (0, i), (159, i)];
                assert!(edge.iter().all(|&(x, y)| alpha(&im, x, y) <= 8), "{pose:?}");
            }
        }
    }

    #[test]
    fn mirror_is_exact() {
        let s = sprites();
        for pose in poses(&s) {
            let right = s.render(pose);
            let left = s.render(Pose { faces_left: true, ..pose });
            for (a, b) in right.data.chunks_exact(640).zip(left.data.chunks_exact(640)) {
                assert!(a.chunks_exact(4).eq(b.chunks_exact(4).rev()), "{pose:?}");
            }
        }
    }

    #[test]
    fn premultiplied_with_smooth_edges() {
        let s = sprites();
        for pose in poses(&s) {
            let im = s.render(pose);
            let mut soft = 0;
            for p in im.data.chunks_exact(4) {
                // 顏色超過 alpha 會在 Windows 上變成亮點
                assert!(p[..3].iter().all(|&c| c <= p[3]), "{pose:?}");
                soft += (16..240).contains(&p[3]) as u32;
            }
            assert!(soft > 100, "{pose:?}");
        }
    }

    #[test]
    fn enlarging_works() {
        let s = Sprites::load(768.0).unwrap();
        let im = s.render(Pose { action: "sit", index: 0, px: 768, faces_left: false });
        assert_eq!(im.data.len(), 768 * 768 * 4);
        assert!(im.data.chunks_exact(4).all(|p| p[..3].iter().all(|&c| c <= p[3])));
    }
}

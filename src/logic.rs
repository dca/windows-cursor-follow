//! 貓咪的行為：純計算，不碰視窗與作業系統。
//!
//! 座標單位為螢幕像素，y 軸向下；(x, y) 是貓的身體中心。

// 以下長度都以顯示大小 160 為準，實際會乘上 scale。
pub const BASE_SIZE: f64 = 160.0;
/// 身體中心到腳底的高度
const FOOT: f64 = 58.0;
// 太近就退開、太遠就追，停在 STOP 附近，避免蓋住點擊目標。
const NEAR: f64 = 75.0;
pub const STOP: f64 = 110.0;
const FAR: f64 = 160.0;
// 像素／秒
const MIN_SPEED: f64 = 160.0;
const MAX_SPEED: f64 = 1400.0;

/// 低於此位移視為滑鼠雜訊
const MOVE_THRESHOLD: f64 = 3.0;

const WAKE_SECONDS: f64 = 0.5;
const TYPING_SECONDS: f64 = 1.5;
const PLAY_AFTER: f64 = 8.0;
const SLEEP_AFTER: f64 = 18.0;

const TYPING_SIZE: f64 = 0.6;
const TYPING_ALPHA: f64 = 0.45;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Sit,
    Run,
    Paw,
    Play,
    Sleep,
    Wake,
}

impl State {
    pub const ALL: [State; 6] =
        [State::Sit, State::Run, State::Paw, State::Play, State::Sleep, State::Wake];

    /// 播放的影格動作；剛醒來沒有專用影格，用坐姿停頓一下。
    pub fn action(self) -> &'static str {
        match self {
            State::Sit | State::Wake => "sit",
            State::Run => "run",
            State::Paw => "paw",
            State::Play => "play",
            State::Sleep => "sleep",
        }
    }
}

/// 單一影格的輸入。typing 只表示「有沒有按鍵」，不含按了什麼。
#[derive(Clone, Copy, Debug)]
pub struct Inputs {
    pub cursor: (f64, f64),
    pub clicking: bool,
    pub typing: bool,
}

#[derive(Clone, Copy, Debug)]
pub struct Bounds {
    pub left: f64,
    pub top: f64,
    pub right: f64,
    pub bottom: f64,
}

/// 伸掌動作的時間點（秒）
#[derive(Clone, Copy, Debug)]
pub struct PawTiming {
    /// 掌伸到最遠那格的開始時間
    pub peak: f64,
    pub total: f64,
}

pub struct Cat {
    pub x: f64,
    pub y: f64,
    pub bounds: Bounds,
    pub state: State,
    pub faces_left: bool,
    /// 目前動作已播放的秒數
    pub anim_time: f64,
    /// 打字時的縮小倍率
    pub size: f64,
    pub alpha: f64,
    scale: f64,
    paw: PawTiming,
    /// 伸掌已播放的秒數；None 表示沒在伸掌
    paw_time: Option<f64>,
    wake_left: f64,
    typing_left: f64,
    /// 距離上次輸入的秒數
    idle: f64,
    moving: bool,
    anchor: Option<(f64, f64)>,
}

impl Cat {
    pub fn new(x: f64, y: f64, bounds: Bounds, scale: f64, paw: PawTiming) -> Self {
        Cat {
            x,
            y,
            bounds,
            state: State::Sit,
            faces_left: false,
            anim_time: 0.0,
            size: 1.0,
            alpha: 1.0,
            scale,
            paw,
            paw_time: None,
            wake_left: 0.0,
            typing_left: 0.0,
            idle: 0.0,
            moving: false,
            anchor: None,
        }
    }

    /// 腳底中央的螢幕座標；不受動作與打字縮小影響。
    pub fn feet(&self) -> (f64, f64) {
        (self.x, self.y + FOOT * self.scale)
    }

    pub fn update(&mut self, dt: f64, input: Inputs) {
        (self.x, self.y) = self.clamp(self.x, self.y);
        self.paw_time = self.paw_time.map(|t| t + dt).filter(|&t| t < self.paw.total);
        self.wake_left = (self.wake_left - dt).max(0.0);
        self.typing_left = (self.typing_left - dt).max(0.0);

        let anchor = *self.anchor.get_or_insert(input.cursor);
        let moved = distance(input.cursor, anchor) > MOVE_THRESHOLD;
        if moved {
            self.anchor = Some(input.cursor);
        }

        if moved || input.clicking || input.typing {
            if self.state == State::Sleep {
                self.wake_left = WAKE_SECONDS;
            }
            self.idle = 0.0;
        } else {
            self.idle += dt;
        }
        if input.clicking {
            // 按住或連點時停在伸掌那格；掌已在收回就再伸出去
            self.paw_time = Some(self.paw_time.map_or(0.0, |t| t.min(self.paw.peak)));
            self.wake_left = 0.0; // 點擊要立刻有反應
        }
        if input.typing {
            self.typing_left = TYPING_SECONDS;
        }

        self.fade(dt);
        let previous = self.state.action();
        self.state = self.next_state(dt, input.cursor);
        self.anim_time = match self.paw_time {
            Some(t) => t,
            None if self.state.action() == previous => self.anim_time + dt,
            None => 0.0,
        };
    }

    fn fade(&mut self, dt: f64) {
        let (size, alpha) =
            if self.typing_left > 0.0 { (TYPING_SIZE, TYPING_ALPHA) } else { (1.0, 1.0) };
        let k = 1.0 - (-dt * 8.0).exp();
        self.size += (size - self.size) * k;
        self.alpha += (alpha - self.alpha) * k;
    }

    fn next_state(&mut self, dt: f64, cursor: (f64, f64)) -> State {
        if self.paw_time.is_some() {
            self.moving = false;
            self.face(cursor.0 - self.x);
            State::Paw
        } else if self.wake_left > 0.0 {
            State::Wake
        } else if self.follow(dt, cursor) {
            State::Run
        } else if self.idle >= SLEEP_AFTER {
            State::Sleep
        } else if self.idle >= PLAY_AFTER {
            State::Play
        } else {
            State::Sit
        }
    }

    /// 讓整隻貓留在畫面內。
    fn clamp(&self, x: f64, y: f64) -> (f64, f64) {
        let (b, margin) = (self.bounds, FOOT * self.scale);
        (
            x.max(b.left + margin).min(b.right - margin),
            y.max(b.top + margin).min(b.bottom - margin),
        )
    }

    fn face(&mut self, dx: f64) {
        if dx.abs() > 2.0 {
            self.faces_left = dx < 0.0;
        }
    }

    /// 朝「游標外 STOP 距離」的點移動；回傳這一格是否真的有移動。
    fn follow(&mut self, dt: f64, cursor: (f64, f64)) -> bool {
        let (dx, dy) = (self.x - cursor.0, self.y - cursor.1);
        let dist = dx.hypot(dy);
        if dist > FAR * self.scale || dist < NEAR * self.scale {
            self.moving = true;
        }
        if !self.moving {
            return false;
        }

        let (ux, uy) = if dist > 0.0 {
            (dx / dist, dy / dist)
        } else {
            (if self.faces_left { 1.0 } else { -1.0 }, 0.0)
        };
        let stop = STOP * self.scale;
        let (tx, ty) = (cursor.0 + ux * stop - self.x, cursor.1 + uy * stop - self.y);
        let gap = tx.hypot(ty);
        if gap < 1.0 {
            self.moving = false;
            return false;
        }
        let speed = (gap * 4.0).clamp(MIN_SPEED, MAX_SPEED) * self.scale;
        let step = gap.min(speed * dt);
        let next = self.clamp(self.x + tx / gap * step, self.y + ty / gap * step);
        let progress = distance(next, (self.x, self.y));
        (self.x, self.y) = next;
        if progress < step * 0.05 {
            // 被螢幕邊緣擋住，別原地空跑
            self.moving = false;
            return false;
        }
        self.face(tx);
        true
    }
}

fn distance(a: (f64, f64), b: (f64, f64)) -> f64 {
    (a.0 - b.0).hypot(a.1 - b.1)
}

#[cfg(test)]
mod tests {
    use super::*;

    const BOUNDS: Bounds = Bounds { left: -1920.0, top: 0.0, right: 1920.0, bottom: 1080.0 };
    const PAW: PawTiming = PawTiming { peak: 2.0 / 7.0, total: 5.0 / 7.0 };
    const DT: f64 = 1.0 / 60.0;
    /// 離 (500, 500) 的貓不遠不近的游標位置
    const NEARBY: (f64, f64) = (620.0, 500.0);

    fn cat(x: f64, y: f64) -> Cat {
        Cat::new(x, y, BOUNDS, 1.0, PAW)
    }

    fn still(cursor: (f64, f64)) -> Inputs {
        Inputs { cursor, clicking: false, typing: false }
    }

    fn click(cursor: (f64, f64)) -> Inputs {
        Inputs { clicking: true, ..still(cursor) }
    }

    fn typing(cursor: (f64, f64)) -> Inputs {
        Inputs { typing: true, ..still(cursor) }
    }

    fn run(cat: &mut Cat, seconds: f64, input: Inputs) -> Vec<State> {
        (0..(seconds / DT).round() as usize)
            .map(|_| {
                cat.update(DT, input);
                cat.state
            })
            .collect()
    }

    fn assert_near(a: f64, b: f64, delta: f64) {
        assert!((a - b).abs() <= delta, "{a} 與 {b} 相差超過 {delta}");
    }

    #[test]
    fn follows_and_keeps_distance() {
        for scale in [1.0, 2.0] {
            let mut cat = Cat::new(300.0, 500.0, BOUNDS, scale, PAW);
            let states = run(&mut cat, 5.0, still((1500.0, 500.0)));
            assert_eq!(states[0], State::Run);
            assert_eq!(cat.state, State::Sit);
            assert_near(distance((cat.x, cat.y), (1500.0, 500.0)), STOP * scale, 2.0);
        }
    }

    #[test]
    fn faces_direction_and_reaches_negative_monitor() {
        let mut cat = cat(500.0, 500.0);
        run(&mut cat, 5.0, still((-1500.0, 500.0)));
        assert!(cat.faces_left);
        assert!(cat.x < -1300.0);
    }

    #[test]
    fn backs_off_when_cursor_is_on_cat() {
        let mut cat = cat(500.0, 500.0);
        run(&mut cat, 3.0, still((500.0, 500.0)));
        assert!(distance((cat.x, cat.y), (500.0, 500.0)) > NEAR);
    }

    #[test]
    fn does_not_move_inside_comfort_zone() {
        let mut cat = cat(500.0, 500.0);
        assert!(run(&mut cat, 1.0, still(NEARBY)).iter().all(|&s| s == State::Sit));
        assert_eq!((cat.x, cat.y), (500.0, 500.0));
    }

    #[test]
    fn cornered_cat_stays_on_screen_and_stops_running() {
        let mut cat = cat(1920.0, 1080.0);
        run(&mut cat, 3.0, still((1900.0, 1060.0)));
        assert_eq!(cat.state, State::Sit);
        assert!(cat.x <= 1920.0 && cat.feet().1 <= 1080.0);
    }

    #[test]
    fn starts_on_screen_even_if_spawned_outside() {
        let mut cat = cat(-2030.0, 500.0);
        cat.update(DT, still((-1920.0, 500.0)));
        assert!(cat.x >= -1920.0);
    }

    #[test]
    fn click_paws_toward_cursor_then_ends() {
        let mut cat = cat(500.0, 500.0);
        cat.update(DT, click((400.0, 500.0)));
        assert_eq!(cat.state, State::Paw);
        assert!(cat.faces_left);
        run(&mut cat, 1.0, still((400.0, 500.0)));
        assert_eq!(cat.state, State::Sit);
    }

    #[test]
    fn holding_button_keeps_paw_extended_then_finishes() {
        let mut cat = cat(500.0, 500.0);
        run(&mut cat, 2.0, click(NEARBY));
        assert_eq!((cat.state, cat.anim_time), (State::Paw, PAW.peak));
        run(&mut cat, 0.3, still(NEARBY));
        assert!(cat.anim_time > PAW.peak);
        cat.update(DT, click(NEARBY)); // 收回途中再點，重新伸出
        assert_eq!(cat.anim_time, PAW.peak);
        run(&mut cat, 1.0, still(NEARBY));
        assert_eq!(cat.state, State::Sit);
    }

    #[test]
    fn animation_restarts_when_action_changes() {
        let mut cat = cat(500.0, 500.0);
        run(&mut cat, 2.0, still(NEARBY));
        assert!(cat.anim_time > 1.9);
        cat.update(DT, still((1500.0, 500.0)));
        assert_eq!((cat.state, cat.anim_time), (State::Run, 0.0));
    }

    #[test]
    fn feet_stay_put_across_actions_and_typing() {
        let mut cat = cat(500.0, 500.0);
        let feet = cat.feet();
        run(&mut cat, 1.0, click(NEARBY));
        run(&mut cat, 2.0, typing(NEARBY));
        run(&mut cat, SLEEP_AFTER + 1.0, still(NEARBY));
        assert_eq!(cat.state, State::Sleep);
        assert_eq!(cat.feet(), feet);
    }

    #[test]
    fn typing_shrinks_and_fades_then_recovers() {
        let mut cat = cat(500.0, 500.0);
        run(&mut cat, 2.0, typing(NEARBY));
        assert_near(cat.size, TYPING_SIZE, 0.01);
        assert_near(cat.alpha, TYPING_ALPHA, 0.01);
        run(&mut cat, 4.0, still(NEARBY));
        assert_near(cat.size, 1.0, 0.01);
        assert_near(cat.alpha, 1.0, 0.01);
    }

    #[test]
    fn idle_plays_sleeps_and_wakes() {
        let mut cat = cat(500.0, 500.0);
        run(&mut cat, PLAY_AFTER + 0.5, still(NEARBY));
        assert_eq!(cat.state, State::Play);
        run(&mut cat, SLEEP_AFTER, still(NEARBY));
        assert_eq!(cat.state, State::Sleep);
        run(&mut cat, 1.0, still((621.0, 500.0))); // 1px 雜訊不吵醒
        assert_eq!(cat.state, State::Sleep);
        let states = run(&mut cat, 1.0, still((640.0, 500.0)));
        assert_eq!(states[0], State::Wake);
        assert_eq!(cat.state, State::Sit);
    }

    #[test]
    fn click_while_sleeping_reacts_immediately() {
        let mut cat = cat(500.0, 500.0);
        run(&mut cat, SLEEP_AFTER + 1.0, still(NEARBY));
        cat.update(DT, click(NEARBY));
        assert_eq!(cat.state, State::Paw);
    }
}

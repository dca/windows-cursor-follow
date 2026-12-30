"""貓咪的行為邏輯：純計算，不碰視窗與作業系統，因此可在任何平台測試。

座標單位為螢幕像素，y 軸向下；(x, y) 是貓的身體中心。
"""
import math
from dataclasses import dataclass

SIT, RUN, PAW, PLAY, SLEEP, WAKE = "sit", "run", "paw", "play", "sleep", "wake"

# 各狀態播放的影格動作；剛醒來沒有專用影格，用坐姿停頓一下。
ACTIONS = {SIT: "sit", RUN: "run", PAW: "paw", PLAY: "play", SLEEP: "sleep", WAKE: "sit"}

# 以下長度都以顯示大小 160 為準，實際會乘上 scale。
BASE_SIZE = 160
FOOT = 58.0  # 身體中心到腳底的高度

# 距離：太近就退開、太遠就追，停在 STOP 附近，避免蓋住點擊目標。
NEAR, STOP, FAR = 75.0, 110.0, 160.0
MIN_SPEED, MAX_SPEED = 160.0, 1400.0  # 像素／秒
MOVE_THRESHOLD = 3.0  # 低於此位移視為滑鼠雜訊

WAKE_SECONDS = 0.5
TYPING_SECONDS = 1.5
PLAY_AFTER = 8.0
SLEEP_AFTER = 18.0

TYPING_SIZE, TYPING_ALPHA = 0.6, 0.45


@dataclass
class Inputs:
    """單一影格的輸入。typing 只表示「有沒有按鍵」，不含按了什麼。"""
    cursor: tuple
    clicking: bool = False
    typing: bool = False


class Cat:
    def __init__(self, x, y, bounds, scale=1.0, paw_peak=2 / 7, paw_seconds=5 / 7):
        """paw_peak：掌伸到最遠那格的開始秒數；paw_seconds：伸掌動作全長。"""
        self.x, self.y = float(x), float(y)
        self.bounds = bounds  # (left, top, right, bottom)
        self.scale = scale
        self.state = SIT
        self.facing = 1  # 1 朝右、-1 朝左
        self.anim_time = 0.0  # 目前動作已播放的秒數
        self.idle = 0.0  # 距離上次輸入的秒數
        self.size = 1.0
        self.alpha = 1.0
        self.paw_peak, self.paw_seconds = paw_peak, paw_seconds
        self._paw_time = None  # 伸掌已播放的秒數；None 表示沒在伸掌
        self._wake_left = self._typing_left = 0.0
        self._moving = False
        self._anchor = None

    @property
    def action(self):
        return ACTIONS[self.state]

    @property
    def feet(self):
        """腳底中央的螢幕座標；不受動作與打字縮小影響。"""
        return self.x, self.y + FOOT * self.scale

    def update(self, dt, inp):
        self.x, self.y = self._clamp(self.x, self.y)
        if self._paw_time is not None:
            self._paw_time += dt
            if self._paw_time >= self.paw_seconds:
                self._paw_time = None
        self._wake_left = max(0.0, self._wake_left - dt)
        self._typing_left = max(0.0, self._typing_left - dt)

        if self._anchor is None:
            self._anchor = inp.cursor
        moved = math.dist(inp.cursor, self._anchor) > MOVE_THRESHOLD
        if moved:
            self._anchor = inp.cursor

        if moved or inp.clicking or inp.typing:
            if self.state == SLEEP:
                self._wake_left = WAKE_SECONDS
            self.idle = 0.0
        else:
            self.idle += dt
        if inp.clicking:
            # 按住或連點時停在伸掌那格；掌已在收回就再伸出去
            self._paw_time = 0.0 if self._paw_time is None else min(self._paw_time, self.paw_peak)
            self._wake_left = 0.0  # 點擊要立刻有反應
        if inp.typing:
            self._typing_left = TYPING_SECONDS

        self._fade(dt)
        previous = self.action
        self.state = self._next_state(dt, inp.cursor)
        if self.state == PAW:
            self.anim_time = self._paw_time
        else:
            self.anim_time = self.anim_time + dt if self.action == previous else 0.0

    def _fade(self, dt):
        typing = self._typing_left > 0
        k = 1 - math.exp(-dt * 8)
        self.size += ((TYPING_SIZE if typing else 1.0) - self.size) * k
        self.alpha += ((TYPING_ALPHA if typing else 1.0) - self.alpha) * k

    def _next_state(self, dt, cursor):
        if self._paw_time is not None:
            self._moving = False
            self._face(cursor[0] - self.x)
            return PAW
        if self._wake_left > 0:
            return WAKE
        if self._follow(dt, cursor):
            return RUN
        if self.idle >= SLEEP_AFTER:
            return SLEEP
        if self.idle >= PLAY_AFTER:
            return PLAY
        return SIT

    def _clamp(self, x, y):
        """讓整隻貓留在畫面內。"""
        left, top, right, bottom = self.bounds
        margin = FOOT * self.scale
        return (min(right - margin, max(left + margin, x)),
                min(bottom - margin, max(top + margin, y)))

    def _face(self, dx):
        if abs(dx) > 2:
            self.facing = 1 if dx > 0 else -1

    def _follow(self, dt, cursor):
        """朝「游標外 STOP 距離」的點移動；回傳這一格是否真的有移動。"""
        near, stop, far = (d * self.scale for d in (NEAR, STOP, FAR))
        dx, dy = self.x - cursor[0], self.y - cursor[1]
        dist = math.hypot(dx, dy)
        if dist > far or dist < near:
            self._moving = True
        if not self._moving:
            return False

        ux, uy = (dx / dist, dy / dist) if dist > 0 else (-self.facing, 0.0)
        tx, ty = cursor[0] + ux * stop - self.x, cursor[1] + uy * stop - self.y
        gap = math.hypot(tx, ty)
        if gap < 1:
            self._moving = False
            return False
        speed = min(MAX_SPEED, max(MIN_SPEED, gap * 4)) * self.scale
        step = min(gap, speed * dt)
        nx, ny = self._clamp(self.x + tx / gap * step, self.y + ty / gap * step)
        progress = math.hypot(nx - self.x, ny - self.y)
        self.x, self.y = nx, ny
        if progress < step * 0.05:  # 被螢幕邊緣擋住，別原地空跑
            self._moving = False
            return False
        self._face(tx)
        return True

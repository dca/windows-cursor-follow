"""貓咪的行為邏輯：純計算，不碰視窗與作業系統，因此可在任何平台測試。

座標單位為螢幕像素，y 軸向下；(x, y) 是貓的身體中心。
"""
import math
from dataclasses import dataclass

SIT, RUN, PAW, PLAY, SLEEP, WAKE = "sit", "run", "paw", "play", "sleep", "wake"

# 距離（會乘上 scale）：太近就退開、太遠就追，停在 STOP 附近，避免蓋住點擊目標。
NEAR, STOP, FAR = 75.0, 110.0, 160.0
MIN_SPEED, MAX_SPEED = 160.0, 1400.0  # 像素／秒
MOVE_THRESHOLD = 3.0  # 低於此位移視為滑鼠雜訊

PAW_SECONDS = 0.45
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
    def __init__(self, x, y, bounds, scale=1.0):
        self.x, self.y = float(x), float(y)
        self.bounds = bounds  # (left, top, right, bottom)
        self.scale = scale
        self.state = SIT
        self.facing = 1  # 1 朝右、-1 朝左
        self.clock = 0.0  # 動畫時間
        self.idle = 0.0  # 距離上次輸入的秒數
        self.size = 1.0
        self.alpha = 1.0
        self.paw_dir = (1.0, 0.0)  # 伸掌方向（螢幕座標單位向量）
        self._paw_left = self._wake_left = self._typing_left = 0.0
        self._moving = False
        self._anchor = None

    def update(self, dt, inp):
        self.clock += dt
        self._paw_left = max(0.0, self._paw_left - dt)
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
            self._paw_left = PAW_SECONDS
            self._wake_left = 0.0  # 點擊要立刻有反應
        if inp.typing:
            self._typing_left = TYPING_SECONDS

        self._fade(dt)
        self.state = self._next_state(dt, inp.cursor)

    def _fade(self, dt):
        typing = self._typing_left > 0
        k = 1 - math.exp(-dt * 8)
        self.size += ((TYPING_SIZE if typing else 1.0) - self.size) * k
        self.alpha += ((TYPING_ALPHA if typing else 1.0) - self.alpha) * k

    def _next_state(self, dt, cursor):
        if self._paw_left > 0:
            self._moving = False
            self._aim(cursor)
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

    def _aim(self, cursor):
        dx, dy = cursor[0] - self.x, cursor[1] - self.y
        dist = math.hypot(dx, dy)
        if dist > 0:
            self.paw_dir = (dx / dist, dy / dist)
        self._face(dx)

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
        left, top, right, bottom = self.bounds
        nx = min(right, max(left, self.x + tx / gap * step))
        ny = min(bottom, max(top, self.y + ty / gap * step))
        progress = math.hypot(nx - self.x, ny - self.y)
        self.x, self.y = nx, ny
        if progress < step * 0.05:  # 被螢幕邊緣擋住，別原地空跑
            self._moving = False
            return False
        self._face(tx)
        return True

"""用 tkinter Canvas 的向量圖形畫黑貓（綠眼睛、橘領巾），不需要圖檔。"""
import math

import cat_logic as L

BASE_W, BASE_H = 260, 200  # 視窗的基準大小；貓的身體中心在正中央

FUR, SHADE, EAR = "#1d1d21", "#34343b", "#7a4a48"
EYE, PUPIL, SCARF, WHITE = "#b9c93c", "#0b0b0d", "#f26a1b", "#f4f4f4"
BALL, BALL_DARK = "#ee5a70", "#b93a50"


class Pen:
    """把以貓為中心、朝右為正的座標轉成 Canvas 座標。"""

    def __init__(self, canvas, cx, cy, k, facing):
        self.c, self.cx, self.cy, self.k, self.f = canvas, cx, cy, k, facing

    def pts(self, points):
        return [v for x, y in points
                for v in (self.cx + self.f * x * self.k, self.cy + y * self.k)]

    def poly(self, points, fill, smooth=True):
        self.c.create_polygon(self.pts(points), fill=fill, outline="", smooth=smooth)

    def line(self, points, fill, width):
        self.c.create_line(self.pts(points), fill=fill, smooth=True,
                           width=max(1, width * self.k), capstyle="round", joinstyle="round")

    def oval(self, x, y, rx, ry, fill):
        self.c.create_oval(self.pts([(x - rx, y - ry), (x + rx, y + ry)]), fill=fill, outline="")


def draw(canvas, cat):
    canvas.delete("all")
    k = cat.scale * cat.size
    pen = Pen(canvas, BASE_W * cat.scale / 2, BASE_H * cat.scale / 2, k, cat.facing)
    t = cat.clock
    if cat.state == L.RUN:
        _run(pen, t)
    elif cat.state in (L.SLEEP, L.WAKE):
        _loaf(pen, t, awake=cat.state == L.WAKE)
    elif cat.state == L.PLAY:
        _play(pen, t)
    else:
        paw = None
        if cat.state == L.PAW:
            paw = (cat.paw_dir[0] * cat.facing, cat.paw_dir[1])
        _sit(pen, t, paw)


def _head(p, x, y, closed=False):
    for side in (-1, 1):
        p.poly([(x + side * 16, y - 3), (x + side * 15, y - 25), (x + side * 2, y - 13)],
               FUR, smooth=False)
        p.poly([(x + side * 13, y - 9), (x + side * 13, y - 20), (x + side * 6, y - 13)],
               EAR, smooth=False)
    p.oval(x, y, 18, 15, FUR)
    for ex in (x - 5, x + 9):
        if closed:
            p.line([(ex - 4, y), (ex, y + 3), (ex + 4, y)], WHITE, 1.5)
        else:
            p.oval(ex, y - 1, 4.2, 4.6, EYE)
            p.oval(ex + 0.8, y - 1, 1.6, 3.6, PUPIL)
    p.oval(x + 2.5, y + 5, 1.8, 1.3, EAR)
    for dy in (0, 4):
        p.line([(x + 11, y + 5 + dy / 2), (x + 23, y + 3 + dy)], WHITE, 0.7)
        p.line([(x - 7, y + 5 + dy / 2), (x - 19, y + 3 + dy)], WHITE, 0.7)


def _scarf(p, x, y):
    p.line([(x - 13, y - 2), (x, y + 4), (x + 13, y - 2)], SCARF, 7)
    p.poly([(x - 6, y + 2), (x + 10, y + 2), (x + 4, y + 16)], SCARF, smooth=False)


def _run(p, t):
    phase = t * 16
    bob = math.sin(phase * 2) * 1.5
    p.line([(-32, -4 + bob), (-50, -10), (-54, -28 + 4 * math.sin(phase))], FUR, 7)
    for hip, offset, color in ((-24, math.pi, SHADE), (22, 0, SHADE),
                               (-28, 0, FUR), (17, math.pi, FUR)):
        swing = math.sin(phase + offset)
        lift = max(0.0, math.cos(phase + offset)) * 7
        p.line([(hip, 6 + bob), (hip + swing * 7, 20), (hip + swing * 16, 36 - lift)], color, 9)
    p.oval(-3, bob, 36, 16, FUR)
    _scarf(p, 29, -5 + bob)
    _head(p, 36, -19 + bob)


def _sit(p, t, paw):
    wag = math.sin(t * 2.5) * 6
    p.line([(-18, 30), (-42, 32), (-46, 12 + wag)], FUR, 7)
    p.oval(-6, 18, 25, 20, FUR)
    p.poly([(-26, 26), (-20, -8), (4, -22), (20, -8), (20, 34), (-10, 38)], FUR)
    p.line([(6, 12), (8, 35)], SHADE, 9)
    shoulder = (13, 4)
    if paw is None:
        p.line([shoulder, (16, 35)], FUR, 9)
    _scarf(p, 7, -9)
    _head(p, 9, -26)
    if paw is not None:  # 前掌畫在最上層，伸向游標
        x, y = shoulder
        tip = (x + paw[0] * 50, y + paw[1] * 50)
        p.line([shoulder, (x + paw[0] * 25, y + paw[1] * 25 + 4), tip], SHADE, 10)
        p.oval(tip[0], tip[1], 7, 7, SHADE)
        p.oval(tip[0], tip[1], 3, 3, EAR)


def _loaf(p, t, awake):
    breath = 0 if awake else math.sin(t * 2) * 1.5
    p.oval(-6, 18 - breath / 2, 38, 19 + breath / 2, FUR)
    p.line([(-38, 24), (-34, 37), (-4, 36)], SHADE, 7)
    p.line([(18, 34), (36, 35)], SHADE, 9)
    _scarf(p, 23, 17)
    _head(p, 27, 8, closed=not awake)
    if awake:
        for dx, dy in ((0, -10), (9, -7), (13, 0)):
            p.line([(48 + dx / 2, -10 + dy / 2), (48 + dx, -10 + dy)], WHITE, 2)
        return
    for i in range(3):
        rise = (t * 0.5 + i / 3) % 1
        x, y, r = 44 + rise * 20, -14 - rise * 34, 2 + rise * 4
        # Z 不隨朝向翻轉，否則會變成反字
        s = p.f
        p.c.create_line(p.pts([(x - s * r, y - r), (x + s * r, y - r),
                               (x - s * r, y + r), (x + s * r, y + r)]),
                        fill=WHITE, width=max(1, 1.8 * p.k))


def _play(p, t):
    swing = abs(math.sin(t * 2.2))  # 0 時球在掌邊，1 時滾到最遠
    _sit(p, t, (0.85, 0.5) if swing < 0.35 else None)
    x, y = 68 + swing * 36, 28
    p.oval(x, y, 10, 10, BALL)
    a = swing * 5
    for off in (0, 1.6):
        dx, dy = math.cos(a + off) * 8, math.sin(a + off) * 8
        p.line([(x - dx, y - dy), (x + dy * 0.3, y - dx * 0.3), (x + dx, y + dy)], BALL_DARK, 1.3)

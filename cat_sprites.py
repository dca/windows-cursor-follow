"""載入貓的影格，縮放、鏡射成可直接交給 Windows 顯示的圖。

全程使用預乘 alpha（Pillow 的 "RGBa" 模式）：縮放時透明像素的顏色不會滲進毛邊，
而這也正是 UpdateLayeredWindow 要求的格式。
"""
import json
from bisect import bisect_right
from functools import lru_cache
from itertools import accumulate
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parent / "assets" / "cat"


class Action:
    def __init__(self, folder, spec):
        self.images = []
        for name in spec["frames"]:
            with Image.open(folder / name) as im:
                self.images.append(im.convert("RGBA").convert("RGBa"))
        count = len(self.images)
        ms = spec.get("durations_ms") or [1000 / spec["fps"]] * count
        # 選填：各格的水平校正（原圖像素，正值往右），讓腳在換格時留在原地
        self.offsets = spec.get("offsets_x") or [0] * count
        if len(ms) != count or len(self.offsets) != count:
            raise ValueError(f"manifest 的 durations_ms／offsets_x 數量與影格不符：{spec['frames'][0]}")
        self.ends = [t / 1000 for t in accumulate(ms)]
        self.loop = spec["loop"]

    @property
    def seconds(self):
        return self.ends[-1]

    def start_of(self, index):
        return self.ends[index - 1] if index else 0.0

    def index_at(self, t):
        if self.loop:
            t %= self.seconds
        return min(bisect_right(self.ends, t), len(self.images) - 1)


class Sprites:
    def __init__(self, size, folder=ASSETS):
        """size：顯示畫布的邊長（像素），會調成偶數，讓鏡射軸剛好在正中央。"""
        folder = Path(folder)
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        self.source = manifest["canvas"]["width"]
        self.center_x = manifest["center_x"]
        self.baseline = manifest["baseline"]
        self.actions = {k: Action(folder, v) for k, v in manifest["actions"].items()}
        self.size = max(2, round(size / 2) * 2)
        # 腳底中央在輸出圖中的位置，所有動作、大小、朝向都相同
        self.anchor = (self.size // 2, round(self.baseline * self.size / self.source))
        self.render = lru_cache(maxsize=128)(self._render)

    def _render(self, action, index, px, facing):
        """把一格縮成邊長 px，腳底對齊 anchor，回傳 size×size 的 RGBa 圖。"""
        act = self.actions[action]
        # HAMMING 縮小時會平均所有來源像素，且沒有負權重，不會產生亮邊
        im = act.images[index].resize((px, px), Image.Resampling.HAMMING)
        k = px / self.source
        out = Image.new("RGBa", (self.size, self.size))
        out.paste(im, (round(self.anchor[0] - (self.center_x - act.offsets[index]) * k),
                       round(self.anchor[1] - self.baseline * k)))
        if facing < 0:
            out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        return out

    def for_cat(self, cat):
        """cat 目前該顯示的圖；圖沒變時會回傳同一個物件。"""
        index = self.actions[cat.action].index_at(cat.anim_time)
        px = min(self.size, max(1, round(self.size * cat.size)))
        return self.render(cat.action, index, px, cat.facing)

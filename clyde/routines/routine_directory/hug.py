import random
from datetime import datetime
from typing import ClassVar

from home_assistant_lib import RGB, LightOnPayload

from ...utils import hex_to_rgb
from ..types import LightRoutine


class Hug(LightRoutine):
    NAME: ClassVar[str] = "hug"
    tick_interval: ClassVar[float] = 0.25
    # Warm-only: amber, honey, peach, apricot, rose gold, soft terracotta. No blue or white.
    PALETTE: ClassVar[tuple[RGB, ...]] = tuple(hex_to_rgb(h) for h in (
        "#FF8C3C",
        "#FFA040",
        "#FF9E5E",
        "#FFB07A",
        "#E8866A",
        "#F07850",
    ))
    # Half a breath (one inhale or one exhale), about 6 breaths per minute.
    HALF_BREATH_RANGE: ClassVar[tuple[float, float]] = (4.5, 5.5)
    INHALE_BRIGHTNESS_RANGE: ClassVar[tuple[int, int]] = (105, 120)
    EXHALE_BRIGHTNESS_RANGE: ClassVar[tuple[int, int]] = (62, 72)

    def __init__(self) -> None:
        self.rng = random.Random()
        self.last_color: dict[str, RGB] = {}
        self.inhaling = True
        self.next_breath = 0.0
        self.elapsed = 0.0

    async def step(self, now: datetime, lights: list[str]) -> dict[str, LightOnPayload]:
        frame: dict[str, LightOnPayload] = {}
        if self.elapsed < self.next_breath:
            self.elapsed += self.tick_interval
            return frame

        # One shared breath for the whole room so it feels like a single embrace.
        duration = self.rng.uniform(*self.HALF_BREATH_RANGE)
        low, high = self.INHALE_BRIGHTNESS_RANGE if self.inhaling else self.EXHALE_BRIGHTNESS_RANGE
        brightness = self.rng.randint(low, high)

        for key in lights:
            prior = self.last_color.get(key)
            choices = tuple(c for c in self.PALETTE if c != prior) or self.PALETTE
            color = self.rng.choice(choices)
            self.last_color[key] = color
            frame[key] = LightOnPayload(rgb_color=color, brightness=brightness, transition=duration)

        self.inhaling = not self.inhaling
        self.next_breath = self.elapsed + duration
        self.elapsed += self.tick_interval
        return frame

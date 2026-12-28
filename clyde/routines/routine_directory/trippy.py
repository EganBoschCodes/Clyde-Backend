import random
from datetime import datetime
from typing import ClassVar

from home_assistant_lib import LightOnPayload

from ...utils import hue_to_rgb
from ..types import LightRoutine


BPM = 128
BEAT_S = 60 / BPM
BAR_BEATS = 4
PHRASE_BEATS = 16
DROP_BEATS = 4
WARP_BEATS = 32
SHUFFLE_BEATS = 64
HUE_STEP = 0.04
PEAK_BRIGHTNESS = 255
GLOW_BRIGHTNESS = 150
MELT_TRANSITION_S = BEAT_S * 0.9
COMPLEMENT = 0.5


def beat_payload(hue: float, brightness: int, transition: float) -> LightOnPayload:
    return LightOnPayload(rgb_color=hue_to_rgb(hue), brightness=brightness, transition=transition)


class Trippy(LightRoutine):
    NAME: ClassVar[str] = "trippy"
    tick_interval: ClassVar[float] = BEAT_S

    def __init__(self) -> None:
        self.rng = random.Random()
        self.order: list[str] = []
        self.beat = 0
        self.hue = self.rng.random()
        self.direction = 1.0

    async def step(self, now: datetime, lights: list[str]) -> dict[str, LightOnPayload]:
        # Stable rainbow slot per light; newly added lights join the end of the spiral
        self.order = [k for k in self.order if k in lights] + [k for k in lights if k not in self.order]

        # Every so often the spiral reverses, and less often the lights swap slots
        if self.beat > 0 and self.beat % WARP_BEATS == 0:
            self.direction = -self.direction
        if self.beat > 0 and self.beat % SHUFFLE_BEATS == 0:
            self.rng.shuffle(self.order)

        dropping = self.beat % PHRASE_BEATS >= PHRASE_BEATS - DROP_BEATS
        downbeat = self.beat % BAR_BEATS == 0
        count = len(self.order)
        frame: dict[str, LightOnPayload] = {}
        for i, key in enumerate(self.order):
            hue = self.hue + i / count

            # Drop: neighbors snap between complementary colors on every beat
            if dropping:
                flip = COMPLEMENT if (i + self.beat) % 2 else 0.0
                frame[key] = beat_payload(hue + flip, PEAK_BRIGHTNESS, 0.0)
                continue

            # Groove: punch on the downbeat, melt through the rest of the bar
            if downbeat:
                frame[key] = beat_payload(hue, PEAK_BRIGHTNESS, 0.0)
                continue
            frame[key] = beat_payload(hue, GLOW_BRIGHTNESS, MELT_TRANSITION_S)

        self.hue = (self.hue + self.direction * HUE_STEP) % 1.0
        self.beat += 1
        return frame

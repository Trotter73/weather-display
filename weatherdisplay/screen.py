import random
import time

import numpy as np

SIZE = 16
FPS = 30


class Interrupted(Exception):
    """Raised part way through showing something when it should stop, because a setting was changed or it is time to switch off."""


def transition(old, new, kind, p, noise):
    """The frame part way (p, from 0 to 1) between two frames."""
    if kind == "fade":
        return old * (1 - p) + new * p
    if kind == "wipe":
        edge = p * (SIZE + 3)
        mask = np.clip((edge - np.arange(SIZE)) / 3, 0, 1)[None, :, None]
        return old * (1 - mask) + new * mask
    return np.where(noise[..., None] < p, new, old)  # dissolve


class Screen:
    """The Unicorn HAT HD, showing whole frames: 16x16x3 arrays, [row][column][r, g, b]."""

    def __init__(self, hat, settings):
        self.hat, self.settings = hat, settings
        self.last = np.zeros((SIZE, SIZE, 3))
        self.version = settings.version
        self.ignore_hours = False  # so that previews work while the display is off
        self._next_check = 0
        self._level = settings.level()

    def _check(self):
        if self.settings.version != self.version:
            raise Interrupted
        now = time.monotonic()
        if now >= self._next_check:
            self._next_check = now + 1
            self._level = self.settings.level()
            if not self.ignore_hours and not self.settings.is_active():
                raise Interrupted

    def restart(self):
        """Carry on after an interruption, using the latest settings."""
        self.settings.changed.clear()
        self.version = self.settings.version
        self._next_check = 0

    def show(self, frame):
        self._check()
        self.last = np.clip(frame, 0, 255)
        self.hat.rotation(180)
        self.hat.brightness(self._level)
        self.hat.get_pixels()[:] = self.last.astype(int)
        self.hat.show()

    def off(self):
        self.last = np.zeros((SIZE, SIZE, 3))
        self.hat.off()

    def wait(self, seconds):
        end = time.monotonic() + seconds
        while True:
            self._check()
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, 0.1))

    def enter(self, frame):
        """Show a frame, using a transition from whatever is on the display if they are turned on."""
        kind = self.settings.transitions
        if kind != "none":
            if kind == "random":
                kind = random.choice(("fade", "wipe", "dissolve"))
            old, noise = self.last, np.random.random((SIZE, SIZE))
            steps = 12
            for i in range(1, steps):
                self.show(transition(old, frame, kind, i / steps, noise))
                time.sleep(0.02)
        self.show(frame)

    def play(self, scene, seconds):
        """Run an animated scene, and leave the last frame of it showing."""
        self.enter(scene(0))
        start = time.monotonic()
        while True:
            t = time.monotonic() - start
            if t >= seconds:
                return
            self.show(scene(t))
            time.sleep(max(0, 1 / FPS - (time.monotonic() - start - t)))

    def leave(self):
        """Clear the display, using a transition if they are turned on."""
        if self.settings.transitions != "none":
            self.enter(np.zeros((SIZE, SIZE, 3)))
        self.off()

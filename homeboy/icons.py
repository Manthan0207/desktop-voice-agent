"""Draws Homeboy's face for the tray icon: one short animation for each mood.

    sleeping   eyes closed, breathing slowly, a "z" floats up
    listening  eyes open, blinking, sound waves on both sides
    thinking   eyes look around, three dots take turns
    talking    the mouth moves
    muted      a red face with crossed-out eyes, not moving

Everything is drawn in code, so there are no image files. The tray shows it only
16 to 32 pixels wide, so the shapes are big and simple.

Run this file on its own to save all the frames in one picture and look at them:
    uv run python -m homeboy.icons
"""
import math

from PIL import Image, ImageDraw

SIZE = 64   # finished frame, in pixels (Windows shrinks it to fit the taskbar)
SMOOTH = 4  # draw this many times bigger, then shrink: that makes the edges smooth

WHITE = (255, 255, 255)
DARK = (24, 28, 48)
ORANGE = (255, 140, 40)

# For each mood: the face colour, how many frames, and how many are shown a second.
# Sleeping is slow on purpose: it runs all day, so it should cost almost nothing.
MOODS = {
    "sleeping":  ((108, 118, 200), 6, 2),
    "listening": ((22, 178, 116), 12, 6),
    "thinking":  ((240, 160, 32), 8, 5),
    "talking":   ((20, 150, 230), 6, 8),
    "muted":     ((214, 64, 72), 1, 1),
}


class Pen:
    """Draws on a big picture, using the coordinates of the small one (0 to 64)."""

    def __init__(self) -> None:
        self.image = Image.new("RGBA", (SIZE * SMOOTH, SIZE * SMOOTH))
        self.draw = ImageDraw.Draw(self.image)

    def oval(self, x, y, width, height, color) -> None:
        """A filled oval, with its middle at x, y."""
        self.draw.ellipse(self._box(x, y, width, height), fill=color)

    def curve(self, x, y, width, height, start, end, color, thick) -> None:
        """Part of an oval's outline, from one angle to another (0 = right, 90 = down)."""
        self.draw.arc(self._box(x, y, width, height), start, end, fill=color, width=round(thick * SMOOTH))

    def line(self, points, color, thick) -> None:
        big = [(x * SMOOTH, y * SMOOTH) for x, y in points]
        self.draw.line(big, fill=color, width=round(thick * SMOOTH), joint="curve")

    def finished(self) -> Image.Image:
        return self.image.resize((SIZE, SIZE), Image.LANCZOS)

    def _box(self, x, y, width, height) -> list:
        return [(x - width / 2) * SMOOTH, (y - height / 2) * SMOOTH,
                (x + width / 2) * SMOOTH, (y + height / 2) * SMOOTH]


def draw(mood: str, frame: int) -> Image.Image:
    """One frame of a mood's animation."""
    color, frames, _ = MOODS[mood]
    pen = Pen()
    turn = frame / frames  # how far through the animation we are, 0 to 1
    DRAWINGS[mood](pen, color, frame, turn)
    return pen.finished()


def draw_sleeping(pen, color, frame, turn) -> None:
    breath = 1.5 * math.sin(turn * 2 * math.pi)  # the face grows and shrinks a little
    pen.oval(26, 39, 49 + breath, 47 + breath, color)
    for x in (16, 36):
        pen.curve(x, 37, 13, 10, 0, 180, WHITE, 4)  # closed eyes
    pen.oval(26, 51, 7, 5 + breath, WHITE)          # a small open mouth, breathing

    # A "z" that starts small near the head and gets bigger as it floats up.
    # Orange, because it shows on both a dark and a light taskbar (white doesn't).
    size = 9 + 13 * turn
    x, y = 45 + 7 * turn, 23 - 9 * turn
    z = [(x - size / 2, y - size / 2), (x + size / 2, y - size / 2),
         (x - size / 2, y + size / 2), (x + size / 2, y + size / 2)]
    pen.line(z, ORANGE, 6)


def draw_listening(pen, color, frame, turn) -> None:
    pen.oval(32, 32, 44, 46, color)
    if frame == 9:  # a quick blink
        for x in (24, 40):
            pen.line([(x - 5, 30), (x + 5, 30)], WHITE, 4)
    else:
        for x in (24, 40):
            pen.oval(x, 29, 10, 13, WHITE)
            pen.oval(x, 30, 5, 7, DARK)
    pen.curve(32, 40, 18, 12, 10, 170, WHITE, 4)  # a smile

    # Sound waves on both sides, pulsing outwards.
    wide = 54 + 6 * (frame % 4) / 3
    pen.curve(32, 32, wide, 52, -32, 32, color, 4)
    pen.curve(32, 32, wide, 52, 148, 212, color, 4)


def draw_thinking(pen, color, frame, turn) -> None:
    pen.oval(32, 32, 58, 58, color)
    look = 3 * math.sin(turn * 2 * math.pi)  # the eyes wander left and right
    for x in (22, 42):
        pen.oval(x, 26, 13, 15, WHITE)
        pen.oval(x + look, 24, 6, 8, DARK)
    for dot in range(3):  # three dots, one bigger at a time
        size = 9 if frame // 2 % 4 == dot else 5
        pen.oval(20 + 12 * dot, 46, size, size, WHITE)


def draw_talking(pen, color, frame, turn) -> None:
    bounce = 1.5 * math.sin(turn * 2 * math.pi)
    pen.oval(32, 32 + bounce, 58, 57, color)
    for x in (22, 42):
        pen.oval(x, 25 + bounce, 10, 13, WHITE)
        pen.oval(x, 26 + bounce, 5, 7, DARK)
    # Uneven sizes look like talking. Even ones look like chewing.
    height = (4, 15, 8, 18, 6, 12)[frame]
    pen.oval(32, 45 + bounce, 22, height, DARK)


def draw_muted(pen, color, frame, turn) -> None:
    pen.oval(32, 32, 58, 58, color)
    for x in (21, 43):  # crossed-out eyes
        pen.line([(x - 5, 20), (x + 5, 31)], WHITE, 4.5)
        pen.line([(x + 5, 20), (x - 5, 31)], WHITE, 4.5)
    pen.line([(20, 45), (44, 45)], WHITE, 5)  # a closed mouth


DRAWINGS = {
    "sleeping": draw_sleeping,
    "listening": draw_listening,
    "thinking": draw_thinking,
    "talking": draw_talking,
    "muted": draw_muted,
}


def animation(mood: str) -> list[Image.Image]:
    """All the frames of a mood, in order."""
    return [draw(mood, frame) for frame in range(MOODS[mood][1])]


# Run this file on its own to see every frame: big, and at real tray size on a
# dark and a light taskbar.
if __name__ == "__main__":
    sheet = Image.new("RGB", (12 * 70, len(MOODS) * 130), (32, 32, 32))
    for row, mood in enumerate(MOODS):
        top = row * 130
        sheet.paste((238, 238, 238), (0, top + 100, sheet.width, top + 130))
        for column, picture in enumerate(animation(mood)):
            left = column * 70
            small = picture.resize((24, 24), Image.LANCZOS)
            sheet.paste(picture, (left + 3, top + 3), picture)
            sheet.paste(small, (left + 23, top + 73), small)
            sheet.paste(small, (left + 23, top + 103), small)
    sheet.save("homeboy-icons.png")
    print("Saved homeboy-icons.png")

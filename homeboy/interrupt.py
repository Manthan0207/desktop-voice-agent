"""Has the user interrupted Homeboy while it was talking?

Pressing any key in Homeboy's terminal window counts as an interruption.
This is the backup way. Normally you just talk over Homeboy, and the
speaker notices that by itself (see speaker.py and barge_in.py).
"""
import msvcrt  # Windows-only module for reading key presses in the terminal


def clear_interrupts() -> None:
    """Forget keys pressed earlier, so an old key press doesn't count."""
    while msvcrt.kbhit():
        msvcrt.getwch()


def user_interrupted() -> bool:
    """True if a key was pressed since the last check."""
    if not msvcrt.kbhit():
        return False
    clear_interrupts()
    return True

"""Has the user interrupted Homeboy while it was talking?

For now: pressing any key in Homeboy's terminal window counts as an interruption.
Later (step 4) this will be replaced by noticing that you started talking,
and the rest of Homeboy won't need to change.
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

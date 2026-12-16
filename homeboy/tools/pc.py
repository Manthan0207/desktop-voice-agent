"""Control and ask about the PC: media keys, volume, battery, time and date."""
import ctypes
from datetime import datetime

from pycaw.pycaw import AudioUtilities

from homeboy import config
from homeboy.tools.base import Result, act

# Windows key codes for the media keys on your keyboard.
MEDIA_KEYS = {
    "play_pause": 0xB3,
    "next": 0xB0,
    "previous": 0xB1,
    "stop": 0xB2,
}
KEY_UP = 0x0002  # flag meaning "the key was released"


def _press_key(key_code: int) -> None:
    """Press and release a key, as if you did it on the keyboard."""
    ctypes.windll.user32.keybd_event(key_code, 0, 0, 0)
    ctypes.windll.user32.keybd_event(key_code, 0, KEY_UP, 0)


def media(button: str) -> Result:
    """Press a media key: "play_pause", "next", "previous" or "stop".

    Windows sends it to whatever is playing (Spotify, YouTube in the browser, ...).
    """
    act(f"press media key {button}", lambda: _press_key(MEDIA_KEYS[button]))
    replies = {"play_pause": "Done.", "next": "Next one.", "previous": "Going back.", "stop": "Stopped."}
    return Result(say=replies[button])


# ----- Volume -----

def _volume_control():
    """The Windows volume control for your speakers."""
    return AudioUtilities.GetSpeakers().EndpointVolume


def get_volume() -> int:
    """The current volume, 0 to 100."""
    return round(_volume_control().GetMasterVolumeLevelScalar() * 100)


def _set_volume(percent: int) -> None:
    control = _volume_control()
    control.SetMasterVolumeLevelScalar(percent / 100, None)
    control.SetMute(0, None)  # changing the volume also unmutes, like the volume keys do


def set_volume(percent: int) -> Result:
    """Set the volume to an exact percent."""
    percent = max(0, min(100, percent))
    act(f"set volume to {percent}", lambda: _set_volume(percent))
    return Result(say=f"Volume {percent}.")


def change_volume(direction: str) -> Result:
    """Turn the volume "up" or "down" by VOLUME_STEP."""
    step = config.VOLUME_STEP if direction == "up" else -config.VOLUME_STEP
    return set_volume(get_volume() + step)


def mute(on: bool) -> Result:
    """Mute (on=True) or unmute (on=False) the speakers."""
    act("mute" if on else "unmute", lambda: _volume_control().SetMute(1 if on else 0, None))
    return Result(say="Muted." if on else "Sound's back on.")


# ----- Battery, time and date -----

class _PowerStatus(ctypes.Structure):
    # The layout Windows uses for GetSystemPowerStatus.
    _fields_ = [
        ("ac_line_status", ctypes.c_ubyte),     # 1 = plugged in
        ("battery_flag", ctypes.c_ubyte),       # 128 = no battery
        ("battery_percent", ctypes.c_ubyte),    # 255 = unknown
        ("system_status_flag", ctypes.c_ubyte),
        ("battery_seconds_left", ctypes.c_ulong),
        ("battery_full_seconds", ctypes.c_ulong),
    ]


def battery() -> Result:
    """How much battery is left, and whether it's charging."""
    status = _PowerStatus()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))
    if status.battery_flag == 128 or status.battery_percent == 255:
        return Result(say="I can't find a battery on this PC.")

    reply = f"Battery is at {status.battery_percent} percent"
    if status.ac_line_status == 1:
        return Result(say=reply + ", and it's charging.")
    return Result(say=reply + ".")


def _clock_time(moment: datetime) -> str:
    """Like "9:05 PM" (no leading zero)."""
    return moment.strftime("%I:%M %p").lstrip("0")


def time_now() -> Result:
    return Result(say=f"It's {_clock_time(datetime.now())}.")


def date_today() -> Result:
    today = datetime.now()
    return Result(say=f"Today is {today.strftime('%A')}, {today.day} {today.strftime('%B %Y')}.")

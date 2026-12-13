"""Offline wake word detection with Picovoice Porcupine. UNUSED FOR NOW.

Picovoice ended its free tier, so with an empty PICOVOICE_ACCESS_KEY Homeboy
skips this and uses Google instead. We plan to replace this with openWakeWord,
which is free.

How it works: Porcupine listens to the microphone on your PC in small chunks
(frames) and tells us when it hears the wake word. Nothing is sent online.
"""
import struct

import pvporcupine
import pyaudio

from homeboy import config


class WakeWordDetector:
    def __init__(self) -> None:
        if not config.PICOVOICE_ACCESS_KEY:
            raise RuntimeError("PICOVOICE_ACCESS_KEY is not set in .env")

        if config.WAKE_MODEL_PATH.exists():
            # Our own "homeboy" model, trained on the Picovoice website.
            self.porcupine = pvporcupine.create(
                access_key=config.PICOVOICE_ACCESS_KEY,
                keyword_paths=[str(config.WAKE_MODEL_PATH)],
                sensitivities=[config.WAKE_SENSITIVITY],
            )
            self.name = config.WAKE_WORD
        else:
            # No model file yet: use a word that comes built in.
            print(f"[wake] {config.WAKE_MODEL_PATH} not found, using '{config.FALLBACK_KEYWORD}'.")
            self.porcupine = pvporcupine.create(
                access_key=config.PICOVOICE_ACCESS_KEY,
                keywords=[config.FALLBACK_KEYWORD],
                sensitivities=[config.WAKE_SENSITIVITY],
            )
            self.name = config.FALLBACK_KEYWORD

        self.audio = pyaudio.PyAudio()

    def wait(self) -> None:
        """Wait until the wake word is heard. Frees the microphone afterwards."""
        frame_size = self.porcupine.frame_length
        mic = self.audio.open(
            rate=self.porcupine.sample_rate,
            channels=1,
            format=pyaudio.paInt16,
            input=True,
            frames_per_buffer=frame_size,
        )
        try:
            while True:
                raw = mic.read(frame_size, exception_on_overflow=False)
                samples = struct.unpack_from(f"{frame_size}h", raw)  # bytes -> numbers
                if self.porcupine.process(samples) >= 0:  # 0 or more = a wake word was heard
                    return
        finally:
            mic.stop_stream()
            mic.close()

    def close(self) -> None:
        self.porcupine.delete()
        self.audio.terminate()


# Run this file on its own to test the wake word.
if __name__ == "__main__":
    detector = WakeWordDetector()
    print(f"Say '{detector.name}'... (Ctrl+C to quit)")
    try:
        while True:
            detector.wait()
            print("Wake word detected!")
    except KeyboardInterrupt:
        pass
    finally:
        detector.close()

"""Audio helpers. The browser streams raw 16 kHz mono PCM16 (little-endian), so no
ffmpeg/decoding step is needed server-side - only validation and conversion."""
import numpy as np

SAMPLE_RATE = 16_000
BYTES_PER_SAMPLE = 2


class AudioValidationError(ValueError):
    pass


def pcm16_to_float32(data: bytes) -> np.ndarray:
    if not data:
        raise AudioValidationError("Empty audio frame")
    if len(data) % BYTES_PER_SAMPLE:
        raise AudioValidationError("Audio frame length must be a multiple of 2 bytes (PCM16)")
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0


def rms(x: np.ndarray) -> float:
    if x.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(x))))


def has_speech(x: np.ndarray, threshold: float) -> bool:
    """True if any 100 ms window is louder than `threshold` (cheap energy VAD)."""
    win = SAMPLE_RATE // 10
    for i in range(0, max(len(x) - win, 0) + 1, win):
        if rms(x[i : i + win]) >= threshold:
            return True
    return False


def trailing_silence_seconds(x: np.ndarray, threshold: float) -> float:
    """Length (s) of the quiet tail at the end of `x`."""
    win = SAMPLE_RATE // 10
    silent = 0
    end = len(x)
    while end - win >= 0:
        if rms(x[end - win : end]) >= threshold:
            break
        silent += win
        end -= win
    return silent / SAMPLE_RATE


def speech_seconds(x: np.ndarray, threshold: float) -> float:
    """Approximate voiced duration: number of 100 ms windows above the energy threshold."""
    win = SAMPLE_RATE // 10
    n = sum(1 for i in range(0, max(len(x) - win, 0) + 1, win) if rms(x[i : i + win]) >= threshold)
    return n * 0.1

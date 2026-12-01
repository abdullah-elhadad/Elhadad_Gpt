"""Speech-to-text service powered by Faster-Whisper."""
import os
from functools import lru_cache

@lru_cache(maxsize=1)
def _get_model():
    from faster_whisper import WhisperModel
    model_name = os.getenv("WHISPER_MODEL", "small")
    device = os.getenv("WHISPER_DEVICE", "cpu")
    compute_type = os.getenv("WHISPER_COMPUTE_TYPE", "int8" if device == "cpu" else "float16")
    return WhisperModel(model_name, device=device, compute_type=compute_type)


def transcribe_audio(audio_path: str) -> str:
    model = _get_model()
    segments, _info = model.transcribe(audio_path, beam_size=5, vad_filter=True)
    return " ".join(segment.text.strip() for segment in segments).strip()

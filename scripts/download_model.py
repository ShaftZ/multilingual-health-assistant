from pathlib import Path

from huggingface_hub import snapshot_download

TARGET = Path(__file__).resolve().parent.parent / "models" / "whisper-small"

snapshot_download("Systran/faster-whisper-small", local_dir=TARGET)
print(f"model stored in {TARGET}")

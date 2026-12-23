import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

TARGET = Path(__file__).resolve().parent.parent / "models" / "piper"
VOICES = {
    "de": ("de/de_DE/thorsten/medium", "de_DE-thorsten-medium", "CC0"),
    "tr": ("tr/tr_TR/dfki/medium", "tr_TR-dfki-medium", "CC BY-NC-SA 4.0, ticari kullanım yasak"),
}


def main() -> None:
    wanted = sys.argv[1:]
    if not wanted or any(item not in VOICES for item in wanted):
        for code, (_, name, licence) in VOICES.items():
            print(f"{code}: {name} ({licence})")
        raise SystemExit("kullanım: python scripts/download_voices.py de [tr]")
    TARGET.mkdir(parents=True, exist_ok=True)
    for code in wanted:
        folder, name, licence = VOICES[code]
        for suffix in (".onnx", ".onnx.json"):
            path = hf_hub_download("rhasspy/piper-voices", f"{folder}/{name}{suffix}")
            (TARGET / f"{name}{suffix}").write_bytes(Path(path).read_bytes())
        print(f"{name} indirildi ({licence})")


if __name__ == "__main__":
    main()

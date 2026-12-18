import argparse
import hashlib
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen


MODELS = {
    "face_landmarker": "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    "hand_landmarker": "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1",
}
MAX_MODEL_BYTES = 16_000_000


def restore_models(directory: Path, check_only=False):
    if not check_only:
        directory.mkdir(parents=True, exist_ok=True)
    for name, expected in MODELS.items():
        path = directory / f"{name}.task"
        if path.is_file() and path.stat().st_size <= MAX_MODEL_BYTES and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
            print(f"Verified {path.name}")
            continue
        if check_only:
            raise ValueError(f"Missing or invalid model: {path}. Run python -m scripts.setup_models to restore it.")
        url = f"https://storage.googleapis.com/mediapipe-models/{name}/{name}/float16/1/{name}.task"
        print(f"Restoring {path.name} from the official MediaPipe model archive", flush=True)
        with urlopen(url, timeout=30) as response:
            data = response.read(MAX_MODEL_BYTES + 1)
        if len(data) > MAX_MODEL_BYTES or hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Checksum verification failed for {path.name}. No file was installed.")
        temporary = None
        try:
            with NamedTemporaryFile(dir=directory, prefix=f".{name}-", delete=False) as target:
                temporary = Path(target.name)
                target.write(data)
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        print(f"Verified {path.name}")


def main():
    parser = argparse.ArgumentParser(description="Restore and verify the local MotionLab models.")
    parser.add_argument("--check", action="store_true", help="Verify existing models without downloading")
    args = parser.parse_args()
    try:
        restore_models(Path(__file__).resolve().parents[1] / "public" / "models", args.check)
    except (OSError, ValueError) as error:
        print(f"MotionLab model setup failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
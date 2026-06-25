import os
import urllib.request

MODELS_DIR = "models"


def download_file(url: str, dest: str) -> None:
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    if os.path.isfile(dest):
        print(f"[SKIP] Already exists: {dest}")
        return
    print(f"[DL] Downloading: {os.path.basename(dest)} ...")

    def _progress(block_num: int, block_size: int, total_size: int) -> None:
        downloaded = block_num * block_size
        pct = min(downloaded / max(total_size, 1) * 100, 100)
        print(
            f"\r  {pct:.1f}%  ({downloaded / 1e6:.0f} / {total_size / 1e6:.0f} MB)",
            end="",
        )

    try:
        urllib.request.urlretrieve(url, dest, _progress)
        print(f"\n[OK] Saved: {dest}")
    except Exception as e:
        print(f"\n[ERROR] Failed to download {dest}: {e}")


def get_models():
    # MediaPipe FaceLandmarker (used by Tier-2 pose synthesis)
    download_file(
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
        os.path.join(MODELS_DIR, "face_landmarker.task"),
    )


if __name__ == "__main__":
    get_models()
    print("\nAll models downloaded successfully.")

import os
import urllib.request
import zipfile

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
        print(f"\r  {pct:.1f}%  ({downloaded / 1e6:.0f} / {total_size / 1e6:.0f} MB)", end="")
    try:
        urllib.request.urlretrieve(url, dest, _progress)
        print(f"\n[OK] Saved: {dest}")
    except Exception as e:
        print(f"\n[ERROR] Failed to download {dest}: {e}")

def get_models():
    # 1. Inswapper
    download_file(
        "https://huggingface.co/deepinsight/inswapper/resolve/main/inswapper_128.onnx",
        os.path.join(MODELS_DIR, "inswapper_128.onnx")
    )
    
    # 2. Buffalo M
    buffalo_zip = os.path.join(MODELS_DIR, "buffalo_m.zip")
    buffalo_target = os.path.join(MODELS_DIR, "buffalo_m")
    if not os.path.isdir(buffalo_target):
        download_file(
            "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_m.zip",
            buffalo_zip
        )
        if os.path.isfile(buffalo_zip):
            print(f"Extracting {buffalo_zip} to {buffalo_target}...")
            with zipfile.ZipFile(buffalo_zip, 'r') as zip_ref:
                zip_ref.extractall(buffalo_target)
            os.remove(buffalo_zip)
    else:
        print(f"[SKIP] Already exists: {buffalo_target}")

    # 3. MediaPipe FaceLandmarker
    download_file(
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
        os.path.join(MODELS_DIR, "face_landmarker.task")
    )

if __name__ == "__main__":
    get_models()
    print("\nAll models downloaded successfully.")

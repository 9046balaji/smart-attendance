import importlib.util
import os
import shutil
import urllib.request

MODELS_DIR = "models"
os.makedirs(MODELS_DIR, exist_ok=True)

# 1. HuggingFace Models (Requires: pip install huggingface_hub)
HF_MODELS = [
    {"repo_id": "OwlMaster/AllFilesRope", "filename": "scrfd_2.5g_bnkps.onnx", "dest": "scrfd_2.5g_bnkps.onnx"},
    {"repo_id": "deepghs/insightface", "filename": "buffalo_s/w600k_mbf.onnx", "dest": "w600k_mbf.onnx"},
    {"repo_id": "ezioruan/inswapper_128.onnx", "filename": "inswapper_128.onnx", "dest": "inswapper_128.onnx"},
    {"repo_id": "garciafido/minifasnet-v2-anti-spoofing-onnx", "filename": "minifasnet_v2.onnx", "dest": "minifasnet_v2.onnx"},
    # Optional upgraded models
    {"repo_id": "RuteNL/SCRFD-face-detection-ONNX", "filename": "10g_bnkps.onnx", "dest": "scrfd_10g_bnkps.onnx"},
    {"repo_id": "LPDoctor/insightface", "filename": "1k3d68.onnx", "dest": "1k3d68.onnx"},
    {"repo_id": "minchul/cvlface_adaface_ir18_webface4m", "filename": "pretrained_model/model.pt", "dest": "adaface_ir_18.pt"},
]

# 2. Direct URL Models (No special packages required)
DIRECT_URLS = {
    "face_landmarker.task": "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
    "codeformer.pth": "https://github.com/sczhou/CodeFormer/releases/download/v0.1.0/codeformer.pth"
}

def _progress(block_num: int, block_size: int, total_size: int) -> None:
    downloaded = block_num * block_size
    if total_size > 0:
        pct = min(downloaded / total_size * 100, 100)
        print(f"\r  {pct:.1f}%  ({downloaded / 1e6:.1f} / {total_size / 1e6:.1f} MB)", end="")
    else:
        print(f"\r  {downloaded / 1e6:.1f} MB downloaded", end="")

def download_file(url: str, dest: str) -> None:
    if os.path.isfile(dest):
        print(f"[SKIP] Already exists: {dest}")
        return
    print(f"[DL] Downloading: {os.path.basename(dest)} ...")
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response, open(dest, 'wb') as out_file:
            total_size = int(response.info().get('Content-Length', -1))
            block_size = 1024 * 8
            downloaded = 0
            while True:
                buffer = response.read(block_size)
                if not buffer:
                    break
                out_file.write(buffer)
                downloaded += len(buffer)
                _progress(downloaded // block_size, block_size, total_size)
        print(f"\n[OK] Saved: {dest}\n")
    except Exception as e:
        print(f"\n[ERROR] Failed to download {dest}: {e}\n")


def get_models():
    print("Downloading models...")
    
    # 1. Download via direct URLs
    for filename, url in DIRECT_URLS.items():
        dest = os.path.join(MODELS_DIR, filename)
        download_file(url, dest)

    # 2. Download via HuggingFace Hub
    hf_available = importlib.util.find_spec("huggingface_hub") is not None
    if not hf_available:
        print("\n[WARN] `huggingface_hub` is not installed. Skipping HuggingFace models.")
        print("Run `pip install huggingface_hub` to download the remaining models.")
        return

    from huggingface_hub import hf_hub_download
    for model in HF_MODELS:
        dest_path = os.path.join(MODELS_DIR, model["dest"])
        if os.path.isfile(dest_path):
            print(f"[SKIP] Already exists: {dest_path}")
            continue
            
        print(f"[DL] Downloading {model['dest']} from HF ({model['repo_id']})...")
        try:
            downloaded_path = hf_hub_download(
                repo_id=model['repo_id'], 
                filename=model['filename'],
                local_dir_use_symlinks=False
            )
            shutil.copy2(downloaded_path, dest_path)
            print(f"[OK] Saved to: {dest_path}\n")
        except Exception as e:
            print(f"[ERROR] Failed to download {model['filename']}: {e}\n")


if __name__ == "__main__":
    get_models()
    print("\nModel verification and download script complete.")

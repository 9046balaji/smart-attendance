import importlib.util
import os
import shutil
import urllib.request

MODELS_DIR = "models"
os.makedirs(MODELS_DIR, exist_ok=True)

# 1. HuggingFace Models (Requires: pip install huggingface_hub)
#
# Every entry here must have a consumer. Weights that nothing loads still cost
# download time, image size and build context, and — for a biometric system —
# still have to be explained to anyone auditing the project. Retired entries are
# listed in RETIRED_MODELS below with the reason, rather than silently deleted.
# Every entry is pinned to an exact commit. Without `revision`, huggingface_hub
# resolves to whatever the branch tip happens to be at download time, so the
# weights a fresh checkout gets are chosen by the repo owner on the day, not by
# us — and these are third-party repos we do not control. For a biometric
# system that is a supply-chain hole: swapped weights change who the recogniser
# matches, and nothing in the build would notice.
#
# To move a pin deliberately, fetch the new sha and update it here:
#   curl -s https://huggingface.co/api/models/<repo_id> | jq -r .sha
HF_MODELS = [
    # Detector. eap_config.yaml uses scrfd_10g_bnkps; the 2.5g variant is the
    # lighter fallback referenced by config_loader defaults and test fixtures.
    {"repo_id": "RuteNL/SCRFD-face-detection-ONNX", "filename": "10g_bnkps.onnx", "dest": "scrfd_10g_bnkps.onnx",
     "revision": "3d9a1b3bc9f8a50635817929118fb9184f5bc30b"},
    {"repo_id": "OwlMaster/AllFilesRope", "filename": "scrfd_2.5g_bnkps.onnx", "dest": "scrfd_2.5g_bnkps.onnx",
     "revision": "d783e61585b3d83a85c91ca8a3b299e8ade94d72"},

    # Recognizers. w600k_r50 is the active enrollment recognizer (see
    # models.recognizer); w600k_mbf is the lighter edge-oriented alternative.
    # w600k_r50 was previously missing from this list entirely, so a fresh
    # checkout ran download_models.py and still could not enrol — the very
    # model eap_config.yaml points at was never fetched.
    {"repo_id": "deepghs/insightface", "filename": "buffalo_l/w600k_r50.onnx", "dest": "w600k_r50.onnx",
     "revision": "4e1f33d3fe0e50a0945f3a53ab94ae8977ae7ddb"},
    {"repo_id": "deepghs/insightface", "filename": "buffalo_s/w600k_mbf.onnx", "dest": "w600k_mbf.onnx",
     "revision": "4e1f33d3fe0e50a0945f3a53ab94ae8977ae7ddb"},

    # Liveness / anti-spoofing gate in FacePreprocessor.
    {"repo_id": "garciafido/minifasnet-v2-anti-spoofing-onnx", "filename": "minifasnet_v2.onnx", "dest": "minifasnet_v2.onnx",
     "revision": "d29c87568ca9b5662da803b10f217c4db20b142b"},

    # AdaFace backbone for the CVLFace secondary validator and the main
    # system's recognition ensemble (src/recognition/ensemble.py).
    {"repo_id": "minchul/cvlface_adaface_ir18_webface4m", "filename": "pretrained_model/model.pt", "dest": "adaface_ir_18.pt",
     "revision": "0dd53f188fa27968b0a1326970ebf4aeb37ce2ca"},
]

# Weights deliberately no longer fetched. Kept documented so the decision is not
# quietly re-litigated by someone re-adding them.
#
#   inswapper_128.onnx (529 MB) — face-swapping / deepfake generator. Nothing in
#       this repository imports it, and shipping a deepfake model inside a
#       biometric attendance system is not defensible to an auditor.
#
#   1k3d68.onnx (137 MB) — InsightFace 3D landmark model. No consumer; the
#       pipeline uses SCRFD's 5-point landmarks and MediaPipe FaceLandmarker.
#
# Existing local copies were moved to models/bin/ rather than deleted.
#
# NOT retired, despite appearing unused from inside this directory:
#   glintr100.onnx (249 MB) is the ArcFace backbone for the main system's edge
#       ensemble — see config/edge_config.yaml (arcface.model_path and
#       vlm_reviewer.arcface_model_path). Deleting it breaks that path.
RETIRED_MODELS = {
    "inswapper_128.onnx": "face-swapping model with no consumer; inappropriate for a biometric system",
    "1k3d68.onnx": "3D landmark model with no consumer",
}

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
    # urlopen honours file:// and, with a custom opener, arbitrary schemes. The
    # URLs here are constants today, but this function takes a `url` argument
    # and nothing stopped a future caller passing a local path that would then
    # be "downloaded" straight out of the filesystem.
    if not url.startswith("https://"):
        print(f"[ERROR] Refusing non-HTTPS model URL: {url}\n")
        return
    print(f"[DL] Downloading: {os.path.basename(dest)} ...")
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response, open(dest, 'wb') as out_file:  # noqa: S310  # nosec B310 - scheme checked above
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
            revision = model.get('revision')
            if not revision:
                # Refusing is the point. Silently falling back to the branch tip
                # would defeat the pinning above the moment someone adds an
                # entry and forgets the sha.
                print(f"[ERROR] {model['dest']}: no pinned revision; refusing to download\n")
                continue
            downloaded_path = hf_hub_download(
                repo_id=model['repo_id'],
                filename=model['filename'],
                revision=revision,
                local_dir_use_symlinks=False
            )
            shutil.copy2(downloaded_path, dest_path)
            print(f"[OK] Saved to: {dest_path}\n")
        except Exception as e:
            print(f"[ERROR] Failed to download {model['filename']}: {e}\n")


if __name__ == "__main__":
    get_models()
    print("\nModel verification and download script complete.")

import subprocess
import os

repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Get status
res = subprocess.run(["git", "status", "-s"], cwd=repo_root, capture_output=True, text=True)
lines = [l.strip() for l in res.stdout.splitlines() if l.strip()]

commit_messages = {
    "docker-compose.yml": "build: update docker-compose service configuration and port mappings",
    "services/app/api/routers/auth/compliance_routes.py": "feat(api): update DPDP compliance routes and audit endpoints",
    "services/app/main.py": "feat(services): update FastAPI application lifespan and route registration",
    "smartclass_enrollment_augmentation/docker/Dockerfile.enrollment": "build(docker): update enrollment pipeline Dockerfile dependencies",
    "smartclass_enrollment_augmentation/pipeline/orchestrator.py": "feat(eap): sync pipeline orchestrator with subcenter aggregation and GPU support",
    "smartclass_enrollment_augmentation/pipeline/pipeline_profiler.py": "feat(eap): update pipeline profiler telemetry for GPU batches",
    "smartclass_enrollment_augmentation/pipeline/restoration.py": "feat(eap): enhance face restoration and super-resolution pipeline",
    "src/recognition/recognizer.py": "feat(vision): support 512-dim ArcFace ResNet-50 embeddings in InsightFaceRecognizer",
    "src/vision/detector.py": "feat(vision): refactor SCRFD detector for multi-scale and GPU execution providers",
    "smartclass_enrollment_augmentation/test_photos_testing_real.py": "test: add real classroom photo evaluation script with strict thresholding",
    "smartclass_enrollment_augmentation/test_variants_and_faiss.py": "test: add variant generation and FAISS bundle verification test",
    "tests/test_realworld_edge_cases.py": "test: add unit tests for real-world edge cases and lighting conditions"
}

for line in lines:
    parts = line.split(maxsplit=1)
    if len(parts) != 2:
        continue
    status, fpath = parts
    fpath = fpath.strip()
    
    # Generate commit message
    msg = commit_messages.get(fpath)
    if not msg:
        fname = os.path.basename(fpath)
        msg = f"chore({os.path.dirname(fpath) or 'root'}): update {fname}"
    
    subprocess.run(["git", "add", fpath], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-m", msg], cwd=repo_root, check=True)
    print(f"[COMMITTED] {fpath} -> {msg}")

print("\n[SUCCESS] All individual files committed successfully!")

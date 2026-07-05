# /opt/smartclass/src/ensemble_recognizer.py
"""
ensemble_recognizer.py - Dual Model Ensemble System
SmartClass Attendance v2.0 - Edge Node

Wraps AdaFace (PyTorch) + MobileFaceNet (ONNX) into a single abstraction.
Handles Test-Time Augmentation (TTA), Retinex Lighting Enhancement,
and Dual FAISS Indices to maximize recognition hits on shadow/occluded faces.
"""

import csv
import logging
import os
import sys
from pathlib import Path

import cv2
import faiss
import numpy as np
import torch
from PIL import Image
from torchvision.transforms import Compose, Normalize, ToTensor

from src.vision.enhancement import enhance_face
from src.vision.faiss_search import BatchSearchResult, SearchCandidate
from src.recognition.recognizer import MobileFaceNetRecognizer, ArcFaceRecognizer

logger = logging.getLogger(__name__)

def validate_embedding(tensor: np.ndarray) -> bool:
    if tensor is None:
        return False
    if len(tensor.shape) == 1 and tensor.shape[0] in [128, 256, 512, 1024]:
        return True
    if len(tensor.shape) == 2 and tensor.shape[1] in [128, 256, 512, 1024]:
        return True
    return False


# Standard 112x112 ArcFace reference keypoints
REF_KPS = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)


class MatchResult:
    def __init__(
        self,
        matched: bool,
        student_id: str = "",
        student_name: str = "",
        cosine_similarity: float = 0.0,
        error_margin: float = 0.0,
    ):
        self.matched = matched
        self.student_id = student_id
        self.student_name = student_name
        self.cosine_similarity = cosine_similarity
        self.error_margin = error_margin


class EnsembleFaceSystem:
    def __init__(
        self,
        adaface_dir: str,
        mfn_model_path: str,
        ort_session_opts: dict,
        variants_dir: str,
        student_csv: str = "",
        arcface_model_path: str = "",
    ):
        self.adaface = self._load_adaface(adaface_dir)
        self.mfn = MobileFaceNetRecognizer(mfn_model_path, ort_session_opts)
        
        # Phase 2: ArcFace (ResNet) as 3rd backbone for 2-of-3 majority vote
        if os.path.exists(arcface_model_path):
            self.arcface = ArcFaceRecognizer(arcface_model_path, ort_session_opts)
        else:
            self.arcface = None
            
        self._ada_transform = Compose([ToTensor(), Normalize([0.5] * 3, [0.5] * 3)])

        self.student_meta = {}
        self.student_csv = student_csv
        if os.path.exists(student_csv):
            with open(student_csv, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    sid = row.get("student_id", "")
                    if sid:
                        self.student_meta[sid] = row.get(
                            "name", row.get("student_name", sid)
                        )

        self.indices, self.student_ids = self._build_dual_faiss(variants_dir)

    def reload_index(self):
        """Standard reload interface for edge node."""
        # MI-5 fix: validate variants_dir before rebuilding to prevent accidentally
        # clearing the active index when the path is empty or non-existent.
        variants_dir = getattr(self, "variants_dir", None)
        if not variants_dir:
            logger.warning("reload_index: variants_dir not set — skipping rebuild")
            return
        if not os.path.isdir(variants_dir):
            logger.error(
                "reload_index: variants_dir '%s' does not exist — skipping rebuild",
                variants_dir,
            )
            return
        npy_files = [
            f
            for f in os.listdir(variants_dir)
            if os.path.isdir(os.path.join(variants_dir, f))
        ]
        if not npy_files:
            logger.warning(
                "reload_index: variants_dir '%s' is empty — skipping rebuild to avoid clearing index",
                variants_dir,
            )
            return
        self.indices, self.student_ids = self._build_dual_faiss(variants_dir)
        if os.path.exists(self.student_csv):
            with open(self.student_csv, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    sid = row.get("student_id", "")
                    if sid:
                        self.student_meta[sid] = row.get(
                            "name", row.get("student_name", sid)
                        )
        logger.info("Ensemble FAISS reloaded from %s.", variants_dir)

    def _load_adaface(self, model_dir: str):
        if not os.path.exists(model_dir):
            logger.warning(f"AdaFace dir {model_dir} not found. Running ONLY MFN.")
            return None

        model_dir = os.path.abspath(str(model_dir))
        model_yaml = os.path.join(model_dir, "pretrained_model", "model.yaml")
        model_pt = os.path.join(model_dir, "pretrained_model", "model.pt")

        # Use importlib to load from explicit path — no CWD mutation
        import importlib.util

        try:
            # Load the models module from the adaface directory
            models_init_path = os.path.join(model_dir, "models", "__init__.py")
            if not os.path.exists(models_init_path):
                logger.error(f"AdaFace models module not found at {models_init_path}")
                return None

            spec = importlib.util.spec_from_file_location(
                "adaface_models", models_init_path
            )
            adaface_models = importlib.util.module_from_spec(spec)

            # Add the model directory to sys.path so submodules can be found
            if model_dir not in sys.path:
                sys.path.insert(0, model_dir)

            # Execute the module
            spec.loader.exec_module(adaface_models)

            # Now import and use get_model
            from omegaconf import OmegaConf

            cfg = OmegaConf.load(model_yaml)
            model = adaface_models.get_model(cfg)
            model.load_state_dict_from_path(model_pt)
            model.eval()
            if torch.cuda.is_available():
                model = model.cuda()
            logger.info("AdaFace loaded: %.1fM params", model.num_parameters() / 1e6)
            return model
        except Exception as e:
            logger.error(f"Failed to load AdaFace: {e}")
            return None
        finally:
            # Clean up sys.path - remove the model_dir if we added it
            try:
                while model_dir in sys.path:
                    sys.path.remove(model_dir)
            except ValueError:
                pass  # Already removed or not present

    def _embed_ada(self, crop_bgr: np.ndarray, kps=None, normalize: bool = True) -> np.ndarray:
        if self.adaface is None:
            return None
        if kps is None:
            kps = REF_KPS
        rgb = crop_bgr[:, :, ::-1].astype(np.uint8)
        if rgb.shape[:2] != (112, 112):
            rgb = cv2.resize(rgb, (112, 112))
        t = self._ada_transform(Image.fromarray(rgb)).unsqueeze(0)
        kp_t = torch.tensor(kps, dtype=torch.float32).unsqueeze(0)
        if torch.cuda.is_available():
            t, kp_t = t.cuda(), kp_t.cuda()
        with torch.no_grad():
            out = self.adaface(t, kp_t)
        e = out.cpu().numpy().flatten().astype(np.float32)
        if not normalize:
            return e
        return e / max(np.linalg.norm(e), 1e-6)

    def _build_dual_faiss(self, variants_dir: str, max_variants=50):
        variants_root = Path(variants_dir)
        ada_embs, mfn_embs, arcface_embs = [], [], []
        ada_sids, mfn_sids, arcface_sids = [], [], []
        self.variants_dir = variants_dir

        if not variants_root.exists():
            logger.warning(f"Variants dir {variants_dir} not found. FAISS empty.")
            return {}, []

        for sdir in sorted(d for d in variants_root.iterdir() if d.is_dir()):
            sid = sdir.name.split("_", 1)[0]
            acc = sdir / "accepted"
            if not acc.exists():
                continue
            imgs = sorted(
                p
                for p in acc.iterdir()
                if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
            )[:max_variants]
            if not imgs:
                continue
            for ip in imgs:
                img = cv2.imread(str(ip))
                if img is None:
                    continue
                if img.shape[:2] != (112, 112):
                    img = cv2.resize(img, (112, 112))
                if self.adaface is not None:
                    e = self._embed_ada(img)
                    if validate_embedding(e):
                        ada_embs.append(e)
                        ada_sids.append(sid)
                if self.mfn is not None:
                    e = self.mfn.get_embedding(img.astype(np.float32))
                    if validate_embedding(e):
                        mfn_embs.append(e)
                        mfn_sids.append(sid)
                if self.arcface is not None:
                    e = self.arcface.get_embedding(img.astype(np.float32))
                    if validate_embedding(e):
                        arcface_embs.append(e)
                        arcface_sids.append(sid)

        indices = {}
        student_ids_dict = {}
        self.total_enrolled = max(len(ada_sids), len(mfn_sids), len(arcface_sids))
        if ada_embs:
            a = np.vstack(ada_embs).astype(np.float32)
            faiss.normalize_L2(a)
            idx = faiss.IndexFlatIP(512)
            idx.add(a)
            indices["adaface"] = idx
            student_ids_dict["adaface"] = ada_sids
        if mfn_embs:
            a = np.vstack(mfn_embs).astype(np.float32)
            faiss.normalize_L2(a)
            idx = faiss.IndexFlatIP(512)
            idx.add(a)
            indices["mobilefacenet"] = idx
            student_ids_dict["mobilefacenet"] = mfn_sids
        if arcface_embs:
            a = np.vstack(arcface_embs).astype(np.float32)
            faiss.normalize_L2(a)
            idx = faiss.IndexFlatIP(512)
            idx.add(a)
            indices["arcface"] = idx
            student_ids_dict["arcface"] = arcface_sids

        logger.info(
            f"Built Triple FAISS: {', '.join(f'{k}={v.ntotal}' for k, v in indices.items())}"
        )
        return indices, student_ids_dict

    def _embed_tta(self, crop: np.ndarray, has_kps=False, kps_arr=None):
        """TTA: original + horizontal flip."""
        flipped = crop[:, ::-1, :].copy()

        kps_flip = None
        if has_kps and kps_arr is not None:
            kps_flip = kps_arr.copy()
            kps_flip[:, 0] = 112 - kps_flip[:, 0]
            kps_flip = kps_flip[[1, 0, 2, 4, 3], :]

        results = {}
        if self.adaface is not None:
            e1 = self._embed_ada(crop, kps_arr, normalize=False)
            e2 = self._embed_ada(flipped, kps_flip, normalize=False)
            if validate_embedding(e1) and validate_embedding(e2):
                avg = (e1 + e2) / 2.0
                results["adaface"] = avg / max(np.linalg.norm(avg), 1e-6)

        if self.mfn is not None:
            e1 = self.mfn.get_embedding(crop.astype(np.float32), normalize=False)
            e2 = self.mfn.get_embedding(flipped.astype(np.float32), normalize=False)
            if validate_embedding(e1) and validate_embedding(e2):
                avg = (e1 + e2) / 2.0
                results["mobilefacenet"] = avg / max(np.linalg.norm(avg), 1e-6)

        if self.arcface is not None:
            e1 = self.arcface.get_embedding(crop.astype(np.float32), normalize=False)
            e2 = self.arcface.get_embedding(flipped.astype(np.float32), normalize=False)
            if validate_embedding(e1) and validate_embedding(e2):
                avg = (e1 + e2) / 2.0
                results["arcface"] = avg / max(np.linalg.norm(avg), 1e-6)

        return results

    def _search_index(self, index, emb, sids_list, top_k=3):
        q = emb.reshape(1, -1).astype(np.float32)
        faiss.normalize_L2(q)
        k = min(100, index.ntotal)
        if k == 0:
            return {}

        D, I = index.search(q, k)
        seen = {}
        for r in range(k):
            i = int(I[0][r])
            s = float(D[0][r])
            if i < 0 or i >= len(sids_list):
                continue
            sid = sids_list[i]
            if sid not in seen:
                seen[sid] = s
            if len(seen) >= top_k:
                break
        return seen

    def process_face(
        self, aligned_bgr: np.ndarray, threshold: float, face_bbox_kps=None, top_k=2
    ):
        """
        Process a face crop through the Retinex enhancement and Dual-Model TTA.
        Checks Raw and Enhanced variants to find the highest match.
        """
        if not self.indices:
            return []

        # RC-2 fix: only enhance dark/blurry faces — skip for well-lit group photos
        _ens_gray = cv2.cvtColor(aligned_bgr.astype(np.uint8), cv2.COLOR_BGR2GRAY)
        if _ens_gray.mean() < 60 or cv2.Laplacian(_ens_gray, cv2.CV_64F).var() < 15:
            aligned_enh = enhance_face(aligned_bgr.copy())
        else:
            aligned_enh = aligned_bgr  # well-lit: skip enhancement, use raw embedding

        # Calculate keypoints in 112 space if face_bbox_kps is provided
        kps_112 = None
        has_kps = False
        if face_bbox_kps is not None:
            face_kps, bbox = face_bbox_kps
            x1, y1, x2, y2 = bbox
            w, h = max(x2 - x1, 1), max(y2 - y1, 1)
            kps_112 = np.array(
                [[(kp[0] - x1) / w * 112, (kp[1] - y1) / h * 112] for kp in face_kps],
                dtype=np.float32,
            )
            has_kps = True

        embeddings_raw = self._embed_tta(aligned_bgr, has_kps, kps_112)
        embeddings_enh = self._embed_tta(aligned_enh, has_kps, kps_112)

        all_matches = {}

        # Collect per-model top-1 votes for 2-of-3 majority decision (Phase 2)
        _model_votes: dict = {}

        for model_name in ["adaface", "mobilefacenet", "arcface"]:
            if model_name not in self.indices:
                continue

            _best_sid_this_model: str = ""
            _best_sim_this_model: float = 0.0

            for embs in [embeddings_raw, embeddings_enh]:
                if model_name not in embs:
                    continue
                matches = self._search_index(
                    self.indices[model_name], embs[model_name], self.student_ids[model_name], top_k=top_k * 2
                )
                for sid, sim in matches.items():
                    if sid not in all_matches or sim > all_matches[sid]:
                        all_matches[sid] = sim
                    if sim > _best_sim_this_model:
                        _best_sid_this_model = sid
                        _best_sim_this_model = sim

            # Cast this model's top-1 vote if it clears the threshold
            if _best_sid_this_model and _best_sim_this_model >= threshold:
                _model_votes[_best_sid_this_model] = (
                    _model_votes.get(_best_sid_this_model, 0) + 1
                )

        if not all_matches:
            return []

        # 2-of-3 majority boost: students agreed by ≥2 models get +0.05 similarity
        for sid, vote_count in _model_votes.items():
            if vote_count >= 2 and sid in all_matches:
                all_matches[sid] = min(1.0, all_matches[sid] + 0.05)

        # Sort all discovered candidates by highest similarity
        sorted_sids = sorted(all_matches.items(), key=lambda x: x[1], reverse=True)[
            :top_k
        ]

        candidates = []
        for sid, sim in sorted_sids:
            candidates.append(
                SearchCandidate(
                    student_id=sid,
                    student_name=self.student_meta.get(sid, sid),
                    cosine_similarity=sim,
                    confidence=sim,  # Map sim to confidence
                    matched=(sim >= threshold),
                )
            )

        return candidates

    def process_batch(
        self,
        aligned_faces: list[np.ndarray],
        threshold: float,
        face_bbox_kps_list=None,
        top_k=2,
    ):
        results = []
        for i, face in enumerate(aligned_faces):
            kps = face_bbox_kps_list[i] if face_bbox_kps_list else None
            candidates = self.process_face(face, threshold, kps, top_k=top_k)
            results.append(BatchSearchResult(candidates=candidates))
        return results

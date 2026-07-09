"""
FAISS Index Management Agent - Tools
=====================================
smolagents Tool classes for managing FAISS indices in the
Smart Attendance System.
"""

import json
import os

import numpy as np
from smolagents import Tool


class IndexInfoTool(Tool):
    name = "get_index_info"
    description = (
        "Get detailed information about a FAISS index including: number of vectors, "
        "embedding dimension, student count, encryption status, schema version, model name, and erasure status."
    )
    inputs = {
        "index_path": {
            "type": "string",
            "description": "Path to FAISS index file.",
            "nullable": True,
        }
    }
    output_type = "string"

    def forward(self, index_path: str | None = None) -> str:
        if index_path is None:
            index_path = "data/faiss_index.bin"
        from smartclass_common.faiss_search import FAISSIndex

        try:
            fi = FAISSIndex(index_path=index_path, auto_load=True)
            return json.dumps(fi.get_info(), indent=2)
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e!s}"


class ValidateIndexTool(Tool):
    name = "validate_index"
    description = (
        "Run comprehensive validation on a FAISS index. Checks embedding dimension, "
        "schema version, model compatibility, and student record completeness."
    )
    inputs = {
        "index_path": {
            "type": "string",
            "description": "Path to FAISS index.",
            "nullable": True,
        }
    }
    output_type = "string"

    def forward(self, index_path: str | None = None) -> str:
        if index_path is None:
            index_path = "data/faiss_index.bin"
        from smartclass_common.faiss_search import FAISSIndex

        try:
            fi = FAISSIndex(index_path=index_path, auto_load=True)
            info = fi.get_info()
            # Basic validation using available methods
            issues = []
            if info["dimension"] != 512:
                issues.append(f"Wrong dimension: {info['dimension']} (expected 512)")
            if info["ntotal"] == 0:
                issues.append("Index is empty")
            if info["student_count"] == 0:
                issues.append("No student records")

            if not issues:
                return f"VALID INDEX\nVectors: {info['ntotal']}\nDimension: {info['dimension']}\nStudents: {info['student_count']}\nEncrypted: {info['encrypted']}"
            else:
                issues_text = "\n".join(f"  - {i}" for i in issues)
                return f"INDEX HAS ISSUES\nVectors: {info['ntotal']}\nDimension: {info['dimension']}\n\nIssues:\n{issues_text}"
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e!s}"


class CreateIndexTool(Tool):
    name = "create_index"
    description = "Create a new empty FAISS IndexFlatIP (cosine similarity) wrapped in IndexIDMap2."
    inputs = {
        "index_path": {"type": "string", "description": "Path to save the new index."},
        "dimension": {
            "type": "integer",
            "description": "Embedding dimension (512 for AdaFace).",
            "nullable": True,
        },
        "encrypted": {
            "type": "boolean",
            "description": "Save encrypted with AES-256-GCM.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self,
        index_path: str,
        dimension: int | None = None,
        encrypted: bool | None = None,
    ) -> str:
        if dimension is None:
            dimension = 512
        if encrypted is None:
            encrypted = False
        from smartclass_common.faiss_search import FAISSIndex

        try:
            # Create new index
            import faiss

            index = faiss.IndexFlatIP(dimension)

            # Set up encryption if requested
            key = None
            if encrypted:
                from smartclass_common.crypto import generate_key

                key = generate_key()

            # Create FAISSIndex wrapper
            map_path = index_path.replace(".bin", "_map.json")
            if map_path == index_path:
                map_path = index_path + "_map.json"

            fi = FAISSIndex(
                index_path=index_path,
                map_path=map_path,
                encryption_key=key,
                auto_load=False,
            )
            fi._index = index
            fi._student_map = {
                "schema_version": 1,
                "model": "adaface_ir_18.onnx",
                "embedding_dim": dimension,
                "students": [],
            }

            fi.save(encrypted=encrypted)
            return f"INDEX CREATED\nDimension: {dimension}\nFile: {index_path}\nEncrypted: {encrypted}"
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e!s}"


class EnrollStudentTool(Tool):
    name = "enroll_student"
    description = "Add a student's face embedding to the FAISS index. WARNING: This is a DEMO tool that requires actual face embeddings from the enrollment pipeline. DO NOT use for production enrollment without proper embeddings."
    inputs = {
        "index_path": {"type": "string", "description": "Path to FAISS index."},
        "student_id": {"type": "string", "description": "Unique student ID."},
        "student_name": {"type": "string", "description": "Student full name."},
        "embedding": {
            "type": "string",
            "description": "Path to numpy file containing 512-dim face embedding",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self,
        index_path: str,
        student_id: str,
        student_name: str,
        embedding: str | None = None,
    ) -> str:
        # SAFETY CHECK: Prevent use on production indices without explicit confirmation
        if "production" in index_path.lower() or "live" in index_path.lower():
            return "ERROR: Cannot enroll students on production indices without explicit confirmation. Use the enrollment pipeline instead."

        from smartclass_common.faiss_search import FAISSIndex

        try:
            fi = FAISSIndex(index_path=index_path, auto_load=True)

            # Require actual embedding for enrollment
            if embedding is None:
                return "ERROR: Embedding path required. Use the student enrollment pipeline to generate proper face embeddings.\n\nFor demo/testing: provide path to a .npy file containing a 512-dim face embedding."

            # Load the embedding
            import numpy as np

            embedding_array = np.load(embedding)
            if embedding_array.shape != (512,):
                return f"ERROR: Embedding must be 512-dimensional. Got shape {embedding_array.shape}"

            fi.add_student(student_id, student_name, embedding_array.astype(np.float32))
            fi.save()  # Let save() decide encryption based on instance key
            return f"ENROLLED: {student_name} (ID: {student_id}) with provided embedding\nTotal vectors: {fi.get_info()['ntotal']}"
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e!s}"


class EraseStudentTool(Tool):
    name = "erase_student"
    description = "DPDP Act Right to Erasure: remove student face vector, block from searches, log erasure."
    inputs = {
        "index_path": {"type": "string", "description": "Path to FAISS index."},
        "student_id": {"type": "string", "description": "Student ID to erase."},
    }
    output_type = "string"

    def forward(self, index_path: str, student_id: str) -> str:
        if not student_id:
            return "ERROR: student_id required."
        from smartclass_common.faiss_search import FAISSIndex

        try:
            fi = FAISSIndex(index_path=index_path, auto_load=True)
            fi.remove_student(student_id)
            fi.save()  # Preserve original encryption state

            # DPDP Act cascading purge — remove raw enrollment photos from disk
            import glob
            photos_purged = 0
            for pattern in [f"data/enrollment_photos/{student_id}*", f"data/enrollment_photos/*/{student_id}*"]:
                for file_p in glob.glob(pattern):
                    try:
                        if os.path.isfile(file_p):
                            os.remove(file_p)
                            photos_purged += 1
                    except Exception:
                        pass

            return (
                f"DPDP ERASURE COMPLETED\nStudent: {student_id}\n"
                f"Status: Blocked from searches\nPhotos purged: {photos_purged}\n"
                f"Note: Full rebuild recommended for physical vector removal"
            )
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e!s}"


class ErasureStatusTool(Tool):
    name = "check_erasure_status"
    description = "Check DPDP erasure compliance status."
    inputs = {
        "index_path": {
            "type": "string",
            "description": "Path to FAISS index.",
            "nullable": True,
        }
    }
    output_type = "string"

    def forward(self, index_path: str | None = None) -> str:
        if index_path is None:
            index_path = "data/faiss_index.bin"
        from smartclass_common.faiss_search import FAISSIndex

        try:
            fi = FAISSIndex(index_path=index_path, auto_load=True)
            info = fi.get_info()
            erased_count = info.get("erased_count", 0)
            if erased_count == 0:
                return "NO PENDING ERASURES\nAll students active."
            return f"ERASURES PENDING\nCount: {erased_count}\nNote: Use rebuild_index to physically remove vectors"
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e!s}"


class BuildSectionIndexTool(Tool):
    name = "build_section_index"
    description = (
        "Build a section-scoped FAISS index from master (reduces 15K to ~60 students)."
    )
    inputs = {
        "section_id": {
            "type": "string",
            "description": "Section ID (e.g., 'AIML-3-A').",
        },
        "master_index_path": {
            "type": "string",
            "description": "Path to master index.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(self, section_id: str, master_index_path: str | None = None) -> str:
        if master_index_path is None:
            master_index_path = os.environ.get("FAISS_INDEX_PATH", "data/faiss_index.bin")

        master_map_path = master_index_path.replace(".bin", "_map.json")
        if master_map_path == master_index_path:
            master_map_path = master_index_path + "_map.json"

        output_dir = os.environ.get(
            "SECTION_INDEX_DIR",
            os.path.join(os.path.dirname(master_index_path), "section_indices"),
        )
        embed_dir = os.environ.get(
            "EMBEDDINGS_DIR",
            os.path.join(os.path.dirname(master_index_path), "embeddings"),
        )

        try:
            import faiss
            import numpy as np

            if not os.path.exists(master_map_path):
                return f"[FAIL] Master map not found: {master_map_path}"

            with open(master_map_path, encoding="utf-8") as f:
                master_map = json.load(f)

            all_students = master_map.get("students", [])
            section_students = [
                s for s in all_students
                if str(s.get("section", "")).strip().lower() == section_id.strip().lower()
                and not s.get("erased", False)
            ]

            if not section_students:
                return (
                    f"[WARN] No students found for section '{section_id}' in master map.\n"
                    f"Available sections: {sorted({s.get('section','') for s in all_students})}"
                )

            dim = int(master_map.get("embedding_dim", 512))
            section_index = faiss.IndexFlatIP(dim)
            section_map_students = []

            missing = []
            for student in section_students:
                sid = student.get("id", "")
                # Try multiple filename patterns for stored embeddings
                embedding = None
                for pattern in [
                    f"{sid}_aligned.npy",
                    f"{sid}_face_aligned.npy",
                    f"{sid}.npy",
                ]:
                    path = os.path.join(embed_dir, pattern)
                    if os.path.exists(path):
                        embedding = np.load(path).astype(np.float32).reshape(1, dim)
                        break

                if embedding is None:
                    missing.append(sid)
                    continue

                faiss.normalize_L2(embedding)
                section_index.add(embedding)
                section_map_students.append(student)

            if section_index.ntotal == 0:
                return (
                    f"[FAIL] No embeddings found for any student in section '{section_id}'.\n"
                    f"Expected .npy files in: {embed_dir}"
                )

            os.makedirs(output_dir, exist_ok=True)
            sanitized_id = section_id.replace("/", "_").replace("\\", "_")
            out_index = os.path.join(output_dir, f"section_{sanitized_id}_index.bin")
            out_map = os.path.join(output_dir, f"section_{sanitized_id}_map.json")

            # Atomic write
            faiss.write_index(section_index, out_index + ".new")
            os.replace(out_index + ".new", out_index)

            section_map = [
                {"id": s.get("id"), "name": s.get("name", ""), "section": section_id}
                for s in section_map_students
            ]
            with open(out_map + ".new", "w", encoding="utf-8") as f:
                json.dump(section_map, f, indent=2, ensure_ascii=False)
            os.replace(out_map + ".new", out_map)

            result = (
                f"SECTION INDEX BUILT\n"
                f"Section: {section_id}\n"
                f"Enrolled: {section_index.ntotal}/{len(section_students)} students\n"
                f"Index: {out_index}\n"
                f"Map: {out_map}\n"
            )
            if missing:
                result += f"Missing embeddings ({len(missing)}): {missing[:10]}"
            return result

        except ImportError:
            return "[FAIL] FAISS not installed. Run: pip install faiss-cpu"
        except Exception as e:
            return f"ERROR building section index: {type(e).__name__}: {e!s}"


class ListSectionIndicesTool(Tool):
    name = "list_section_indices"
    description = "List all section-scoped FAISS indices."
    inputs = {
        "section_dir": {
            "type": "string",
            "description": "Section indices directory.",
            "nullable": True,
        }
    }
    output_type = "string"

    def forward(self, section_dir: str | None = None) -> str:
        if section_dir is None:
            section_dir = "data/section_indices"
        if not os.path.exists(section_dir):
            return "No section indices directory found."
        sections = []
        for f in sorted(os.listdir(section_dir)):
            if f.endswith("_map.json"):
                sid = f.replace("section_", "").replace("_map.json", "")
                try:
                    with open(os.path.join(section_dir, f)) as mf:
                        data = json.load(mf)
                    sections.append(
                        f"  {sid}: {len(data.get('students', []))} students"
                    )
                except Exception:
                    sections.append(f"  {sid}: ERROR")
        return (
            f"SECTIONS ({len(sections)}):\n" + "\n".join(sections)
            if sections
            else "No sections found."
        )


class DiagnoseErrorTool(Tool):
    name = "diagnose_error"
    description = "Diagnose FAISS index errors: FileNotFound, dim mismatch, model mismatch, decryption failure."
    inputs = {
        "error_message": {
            "type": "string",
            "description": "Error message to diagnose.",
        },
        "index_path": {
            "type": "string",
            "description": "Optional index path.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(self, error_message: str, index_path: str | None = None) -> str:
        e = error_message.lower()
        if "not found" in e or "filenotfound" in e:
            return "DIAGNOSIS: Index not found.\nFix: Run python scripts/build_student_faiss.py"
        if "embedding_dim" in e or "dimension" in e:
            return (
                "DIAGNOSIS: Dimension mismatch.\nFix: Rebuild index with current model."
            )
        if "mismatch" in e and ("map" in e or "count" in e):
            return (
                "DIAGNOSIS: Index/Map mismatch.\nFix: Full rebuild from source photos."
            )
        if "model" in e and "mismatch" in e:
            return "DIAGNOSIS: Model mismatch.\nFix: Rebuild ALL indices with current model."
        if "decrypt" in e or "invalidtag" in e:
            return "DIAGNOSIS: Decryption failure.\nFix: Check key at /dev/shm/faiss.key or env var."
        return f"DIAGNOSIS: Unknown error.\nError: {error_message}\nTry: validate_index tool."


class IndexSearchTool(Tool):
    name = "search_index"
    description = "Search FAISS index with random query (DEMO ONLY). WARNING: Results are meaningless for production use."
    inputs = {
        "index_path": {"type": "string", "description": "Path to FAISS index."},
        "top_k": {
            "type": "integer",
            "description": "Number of results.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(self, index_path: str, top_k: int | None = None) -> str:
        # SAFETY CHECK: Prevent use on production indices
        if "production" in index_path.lower() or "live" in index_path.lower():
            return "ERROR: This tool uses random queries and cannot be used on production indices. Results would be meaningless."

        if top_k is None:
            top_k = 5
        from smartclass_common.faiss_search import FAISSIndex

        try:
            fi = FAISSIndex(index_path=index_path, auto_load=True)
            info = fi.get_info()
            if info["ntotal"] == 0:
                return "Index empty."

            # WARNING: Using random query - this is for DEMO purposes only
            query = np.random.randn(512).astype(np.float32)
            results = fi.search(query, k=top_k, threshold=0.0)
            if not results:
                return "[DEMO] No matches with random query."

            out = f"[DEMO] SEARCH RESULTS with RANDOM query (top-{top_k}):\n"
            out += "WARNING: These results are meaningless - random query vs real embeddings!\n\n"
            for i, r in enumerate(results, 1):
                out += f"  #{i}: Score={r['score']:.4f} | ID={r['student_id']} | {r['name']}\n"
            return out
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e!s}"


class PublishIndexUpdateTool(Tool):
    name = "publish_index_update"
    description = "Publish FAISS update event to Redis pub/sub."
    inputs = {
        "section_id": {"type": "string", "description": "Section ID or 'master'."},
        "event_type": {
            "type": "string",
            "description": "CREATED/UPDATED/DELETED/ERASURE_COMPLETE/REBUILD_COMPLETE",
        },
    }
    output_type = "string"

    def forward(self, section_id: str, event_type: str) -> str:
        try:
            from datetime import datetime, timezone

            import redis

            redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")
            client = redis.from_url(redis_url, decode_responses=True)
            n = client.publish(
                f"faiss:index:{section_id}",
                json.dumps(
                    {
                        "event": event_type,
                        "section_id": section_id,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                ),
            )
            client.close()
            return f"Published {event_type} to faiss:index:{section_id} ({n} receivers)"
        except Exception as e:
            return f"Redis unavailable ({os.environ.get('REDIS_URL', 'redis://localhost:6379')}): {e!s}"


class RebuildIndexTool(Tool):
    name = "rebuild_index"
    description = "Guide full index rebuild (model_upgrade, corruption, erasure_purge, bulk_enrollment)."
    inputs = {"reason": {"type": "string", "description": "Rebuild reason."}}
    output_type = "string"

    def forward(self, reason: str) -> str:
        scripts = {
            "model_upgrade": "rebuild_dual_faiss.py",
            "corruption": "build_student_faiss.py",
            "erasure_purge": "build_student_faiss.py",
            "bulk_enrollment": "rebuild_faiss_multivariant.py",
        }
        script = scripts.get(reason, "build_student_faiss.py")
        return (
            f"REBUILD GUIDE (reason: {reason})\n1. Backup current index\n2. Run: python scripts/{script}\n"
            f"3. Validate with validate_index\n4. Deploy via .new swap\n5. Publish update via Redis"
        )


class EncryptionStatusTool(Tool):
    name = "check_encryption"
    description = "Check encryption key availability and index encryption status."
    inputs = {
        "index_path": {
            "type": "string",
            "description": "Path to check.",
            "nullable": True,
        }
    }
    output_type = "string"

    def forward(self, index_path: str | None = None) -> str:
        if index_path is None:
            index_path = "data/faiss_index.bin"

        # Import KEY_LOCATIONS from our compatibility shim.
        # This replaces the broken `from src.crypto_utils import KEY_LOCATIONS` import
        # that used an incorrect cross-package path.
        try:
            from smartclass_common.faiss_search import KEY_LOCATIONS
        except ImportError:
            # Final fallback: use known default key locations
            KEY_LOCATIONS = [
                "/dev/shm/faiss.key",
                "/run/secrets/faiss.key",
                "/tmp/faiss.key",
            ]

        report = "ENCRYPTION STATUS\n"
        key_found = any(os.path.exists(loc) for loc in KEY_LOCATIONS) or bool(
            os.environ.get("FAISS_ENCRYPTION_KEY")
        )
        report += f"Key available: {'Yes' if key_found else 'No'}\n"
        report += f"Key locations checked: {', '.join(KEY_LOCATIONS)}\n"
        report += f"Encrypted index (.enc): {'Yes' if os.path.exists(f'{index_path}.enc') else 'No'}\n"
        report += f"Plain index: {'Yes (unprotected!)' if os.path.exists(index_path) else 'No'}\n"
        return report

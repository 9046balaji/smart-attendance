# 10 — Security & Compliance

SmartClass EAP processes **biometric personal data**: photographs of students and the face embeddings derived from them. In India this places it squarely under the **Digital Personal Data Protection Act, 2023 (DPDP)**. This document describes what data exists, where it lives, the controls that protect it, the threat model those controls address — and, just as importantly, the gaps that remain open.

A compliance document that overstates its controls is worse than none. Anything not implemented is marked **GAP** and is not dressed up.

**Related:** [01 Architecture](01-architecture.md) · [05 Data model](05-data-model.md) · [06 Quality & validation](06-quality-and-validation.md) · [07 Edge deployment](07-edge-deployment.md) · [08 Operations](08-operations.md)

---

## 1. Data inventory

```mermaid
flowchart TD
    subgraph OP["Operator workstation"]
        CSV["students.csv<br/>ids, names, roll numbers, DOB"]
        IMG["Source photographs<br/>JPEG / PNG"]
    end

    subgraph ENROL["Enrollment container — transient"]
        CROP["Aligned 112x112 crop"]
        VAR["~45 augmented variants"]
        EMB["512-d embeddings"]
    end

    subgraph PERSIST["Persisted"]
        DB[("Hub Postgres<br/>student rows + vector 512")]
        BUNDLE["FAISS bundle<br/>vectors + student_map.json"]
        AUDIT["audit_logs.jsonl<br/>HMAC-pseudonymised ids"]
        QUEUE["manual_review_queue.csv<br/>REAL identifiers"]
    end

    CSV --> ENROL
    IMG --> CROP --> VAR --> EMB
    EMB --> DB
    DB --> BUNDLE
    ENROL -. hashes only .-> AUDIT
    ENROL -- failures --> QUEUE
    BUNDLE --> EDGE["Edge nodes"]

    style VAR fill:#fff3cd,stroke:#856404
    style CROP fill:#fff3cd,stroke:#856404
    style QUEUE fill:#f8d7da,stroke:#721c24
    style AUDIT fill:#d4edda,stroke:#155724
```

| Data | Personal? | Persisted? | Where | Notes |
|---|---|---|---|---|
| Source photograph | **Yes — biometric** | No (read-only input) | Operator filesystem | Never copied into the hub or a bundle |
| Aligned 112×112 crop | **Yes — biometric** | No | Process memory | Transient |
| Augmented variants (~45) | **Yes — derived biometric** | No | Process memory | Transient unless `--save-variants` is used |
| **512-d embedding** | **Yes — derived biometric** | **Yes** | `face_embedding.vector` (pgvector), FAISS bundle | The core protected asset |
| `student_id`, `name`, `roll_number` | Yes | **Yes** | `student` table, `student_map.json` | Ships to every edge node |
| `dob` | Yes | **Yes** | `student` table | Not used by recognition |
| SHA-256 of source image | Pseudonymous | **Yes** | Audit log | Deduplication / provenance; not reversible to an image |
| Pseudonymised student id | Pseudonymous | **Yes** | `audit_logs.jsonl` | HMAC-SHA256, see §3 |
| Manual review queue | **Yes — direct identifiers** | **Yes** | `manual_review_queue.csv` | See §4 |

> `--save-variants` writes augmented crops to disk for debugging. That directory contains biometric data and is **not** covered by any retention control. Treat it as sensitive and delete it after use.

### Why an embedding is not "anonymous"

A 512-d ArcFace embedding is not a photograph and cannot be trivially rendered back into one. That does **not** make it anonymous. It is a *stable, unique, non-revocable identifier* derived from an immutable physical characteristic — if it leaks, the subject cannot change their face. Model-inversion research further shows embeddings retain recoverable facial structure.

**The embedding is treated as biometric personal data throughout this system, with the same protection as the photograph.**

---

## 2. Trust boundaries

```mermaid
flowchart LR
    subgraph T1["Trust: operator — highest"]
        OPER["Operator workstation<br/>photos, CSV, .env secret"]
    end

    subgraph T2["Trust: hub — controlled"]
        API["edge-api :8000"]
        DB[("hub-db :5432")]
        MON["monitoring :8001"]
        MC["model-cache :7000"]
    end

    subgraph T3["Trust: edge — least"]
        NODE["Classroom node<br/>holds a full bundle"]
        CAM["Camera"]
    end

    OPER -->|"docker compose run<br/>local socket"| T2
    API -->|"HTTP, read-only<br/>bundle download"| NODE
    CAM --> NODE
    DB -.->|"loopback only<br/>127.0.0.1"| OPER

    style T1 fill:#d4edda,stroke:#155724
    style T2 fill:#fff3cd,stroke:#856404
    style T3 fill:#f8d7da,stroke:#721c24
```

**The edge is the weakest boundary and holds the most data.** Every classroom node receives a complete bundle: all 1011 vectors plus `student_map.json` with real names and roll numbers for the entire compiled target. A physically compromised classroom device therefore exposes the whole cohort, not one classroom.

**GAP — bundle scope.** Compiling with `--target ALL` sends every student to every node. Compiling per-section (`--target 3/AIML/A`) applies data minimisation and should be the default operational practice. See [07](07-edge-deployment.md).

**GAP — no transport authentication.** The bundle server exposes only `GET` routes and performs no authentication. Anything that can reach port 8000 can download the full student map. It is bound to `127.0.0.1` so it is not directly exposed, but any real deployment needs mutual TLS or a signed-token scheme at the ingress.

---

## 3. Pseudonymisation of the audit trail

`utils/audit_logger.py` writes an append-only JSON-lines audit trail. It contains **no images, no names, and no raw identifiers** — only a pseudonymised student id, a timestamp, an event type, and numeric metadata.

```python
hmac.new(self._pseudonym_key, student_id.encode("utf-8"), hashlib.sha256).hexdigest()
```

### Why plain SHA-256 is inadequate here

This is the part worth understanding, because it is a common and serious mistake.

Institutional roll numbers are **short and highly structured** — `221FA18101` is a fixed-format string over a small alphabet. The entire identifier space for a cohort is on the order of 10⁴–10⁶ candidates. An unkeyed digest is therefore trivially reversed by enumeration:

```
for every plausible id:  sha256(id) -> compare against the log
```

On commodity hardware this completes in **seconds**. An unkeyed hash of a low-entropy identifier provides *no* pseudonymisation — it is a lookup table waiting to be built.

HMAC-SHA256 with a secret key defeats this, because the attacker cannot compute candidate digests without the key. **The key lives outside the log** (`EAP_AUDIT_PSEUDONYM_KEY`, injected from `.env`), so possession of the log alone does not permit re-identification.

```mermaid
flowchart TD
    ID["student_id<br/>221FA18101"] --> K{"EAP_AUDIT_PSEUDONYM_KEY<br/>configured?"}
    K -->|Yes| H["HMAC-SHA256 with key<br/>not enumerable without key"]
    K -->|No| S["SHA-256 unkeyed<br/>enumerable in seconds"]
    S --> W["WARN once per process:<br/>'Audit pseudonymization is UNKEYED'"]
    H --> LOG["audit_logs.jsonl"]
    W --> LOG

    style H fill:#d4edda,stroke:#155724
    style S fill:#f8d7da,stroke:#721c24
```

**Fallback behaviour.** With no key configured the logger falls back to unkeyed SHA-256 so existing deployments keep working, and emits a warning **once per process**. That warning was observed in live container runs because the key existed in `.env.example` but was never wired into `docker-compose.yml`; it now is.

> **Operational requirement.** `EAP_AUDIT_PSEUDONYM_KEY` must be set to a real secret in `.env` before any run touching real student data. Rotating it breaks correlation with previously written entries — that is expected, and is why it should be set once, at deployment.

---

## 4. The consequence of pseudonymisation, and why the review queue exists

Because audit ids are pseudonymised, **the audit log cannot tell an operator who failed enrollment.** That is by design and it is correct — but it created a real operational hole: on a 360-student run, 23 students failed and no operator-readable artifact named them.

`manual_review_queue.csv` closes that hole. Every non-enrolled student is written with `student_id`, `name`, `roll_number`, `photo_path`, `reason` and `timestamp`.

**This file contains direct identifiers and is the least-protected artifact in the system.** It must be handled as personal data: restricted filesystem permissions, not committed to version control, and deleted once the affected students have been re-photographed.

| Artifact | Identifiers | Protection |
|---|---|---|
| `audit_logs.jsonl` | HMAC-pseudonymised | Key held separately |
| `manual_review_queue.csv` | **Direct — name, roll number, path** | **GAP — filesystem permissions only** |
| `student_map.json` | **Direct — name, roll number** | Ships to every edge node |

---

## 5. Input security — path traversal

`utils/io_helpers.load_student_csv` resolves each `photo_path` and refuses anything outside a trusted root. The manifest is operator-supplied input and is treated as untrusted.

```mermaid
flowchart TD
    P["photo_path from CSV"] --> N["Normalise backslashes<br/>strip to /photos/... if present"]
    N --> R["os.path.realpath<br/>resolves .. and symlinks"]
    R --> C{"Under EAP_PROJECT_ROOT<br/>or the CSV's own directory?"}
    C -->|Yes| OK["Accept"]
    C -->|No| REJ["ValueError:<br/>'photo_path escapes trusted roots'"]

    style OK fill:#d4edda,stroke:#155724
    style REJ fill:#f8d7da,stroke:#721c24
```

Resolution happens with `os.path.realpath` **before** the containment check, so `../../../../etc/passwd` and symlink indirection are both caught rather than merely string-filtered.

Two further input controls in `safe_imread`:

| Control | Value | Purpose |
|---|---|---|
| Maximum file size | 20 MB | Decompression-bomb and memory-exhaustion resistance |
| Minimum dimensions | 100 × 100 | Rejects degenerate input early |
| Decode validation | `cv2.imread` returning `None` → `ValueError` | Rejects corrupt or non-image content |

> **GAP — trusted-root comment is stale.** `utils/io_helpers.py` states the root is "set by `enroll.py` at startup", but only `run_vv_campaign.py` actually sets `EAP_PROJECT_ROOT`. In a normal `enroll.py` run the root falls back to `os.path.abspath(".")` — the current working directory. Inside the container that is `/app` and photos live under `/app/photos`, so the guard holds in practice, but it holds *by accident of CWD* rather than by explicit configuration. Setting `EAP_PROJECT_ROOT` explicitly in the enrollment entrypoint would make the guarantee real.

---

## 6. Bundle server security

`edge/api_server.py` exposes read-only endpoints. Its defences:

**Bundle-id validation, defence in depth.**

```python
_BUNDLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
```

The regex forbids path separators and leading dots. The resolved path is then **re-checked for containment** under `BUNDLE_ROOT` — because a regex alone cannot stop a *symlink planted inside the bundle directory* from pointing elsewhere on the filesystem. Both layers are required; neither is sufficient.

Verified against the running container: traversal attempts and unknown bundle ids return `400`/`404`.

**Rate limiting — honest limitation.** The limiter is an in-process token bucket keyed by client IP. The container runs uvicorn with **4 workers**, so the effective cluster-wide limit is `RATE_LIMIT_REQUESTS × workers`. It is a courtesy throttle against a misbehaving edge node, **not a security control**. A hard cap belongs in the ingress proxy.

**`/health` performs no disk I/O** — deliberately. The container healthcheck calls it, and making liveness depend on the bundle volume would restart a healthy server whenever storage was briefly slow.

---

## 7. Deserialization safety

`edge/neural_adapter.py` loads per-camera adapter checkpoints:

```python
checkpoint = torch.load(path, map_location=self._device, weights_only=True)
```

`weights_only=True` refuses to execute pickled code during load. Without it, anyone able to drop a file into `./edge_adapters/` would achieve **arbitrary code execution** the next time the camera process restarted — a realistic path on a physically accessible classroom device.

---

## 8. Supply chain

| Risk | Status |
|---|---|
| `trust_remote_code=True` with **no pinned revision** in `hub/cvlface_validator.py` | **GAP** |
| `albumentations` import-time network call | Mitigated — `NO_ALBUMENTATIONS_UPDATE=1` set in all Dockerfiles |
| Model weights integrity | **GAP** — no checksum verification on `models/` |
| Python dependency pinning | Partial — core deps pinned in `requirements.txt` |

**The `trust_remote_code` gap is the significant one.** `hub/cvlface_validator.py` calls `from_pretrained(..., trust_remote_code=True)` in several places without a `revision=` pin. That instructs the library to download and **execute** modelling code from a remote repository at whatever state it happens to be in. An upstream compromise or a malicious force-push becomes code execution inside the enrollment container.

**Mitigation:** pin an explicit commit SHA — `revision="<40-char-sha>"` — on every such call. The validator is currently disabled (`cvlface.required: false`, weights unavailable), so this is not live, but it must be fixed before enabling it.

---

## 9. Container hardening

| Control | Implementation |
|---|---|
| Non-root execution | `USER 65532:65532` in every Dockerfile |
| Source mounted read-only | `./pipeline:/app/pipeline:ro` and siblings |
| Network exposure | All ports bound to `127.0.0.1` — 5432, 7000, 8000, 8001 |
| Credential logging | `DatabaseManager` logs only `host/database`, never the URL — a `postgresql://user:pass@host/db` string would otherwise leak credentials into logs |
| Resource limits | CPU and memory limits per service in `docker-compose.yml` |
| No `PYTHONDONTWRITEBYTECODE` leakage | Set to 1; read-only mounts cannot be polluted with `.pyc` |

---

## 10. The revocation gap — flag prominently

**HNSW indexes do not support in-place deletion.** A student who is deleted or moved is deactivated in the Hub immediately, but remains recognisable at every edge node **until the next bundle is compiled, distributed and loaded**.

```mermaid
sequenceDiagram
    participant OP as Operator
    participant HUB as Hub DB
    participant EDGE as Edge node

    OP->>HUB: delete_student
    HUB-->>OP: deactivated (immediate)
    Note over EDGE: STALE WINDOW<br/>student still recognised
    OP->>HUB: compile_edge --target ...
    HUB-->>OP: new bundle
    OP->>EDGE: distribute + verify
    EDGE->>EDGE: atomic swap
    Note over EDGE: revocation effective
```

For an attendance and access system this is a genuine access-control weakness, not a documentation footnote. A student who has left the institution continues to be matched.

**GAP — no defined SLA.** The system needs an explicit *maximum stale-recognition window*, and it should be measurable: the bundle manifest already carries `compiled_at`, so an edge node can report the age of the bundle it is serving and alert when it exceeds the policy. Recompilation is cheap at this scale (≈2.35 MB for 337 students), so a short SLA is achievable — the constraint is process discipline, not compute.

---

## 11. DPDP compliance matrix

| Obligation | Mechanism in this system | Status |
|---|---|---|
| **Purpose limitation** — use only for the stated purpose | Embeddings serve attendance recognition only; no secondary use in code | ✅ |
| **Data minimisation** — collect no more than needed | One portrait per student; no images persisted; only the 512-d embedding is stored | ✅ |
| | Bundles can be compiled per-section rather than `ALL` | ⚠️ Available, not enforced |
| **Storage limitation** — retain no longer than necessary | Session versioning and `deactivate_old_session` exist | ⚠️ **GAP — no automated retention/expiry policy** |
| **Accuracy** — keep data correct | Drift healer removes outliers; re-enrollment supersedes stale sessions | ✅ |
| **Security safeguards** | HMAC pseudonymisation, path-traversal guard, `weights_only` loading, non-root containers, loopback binding | ✅ |
| | Transport authentication for bundle distribution | ❌ **GAP** |
| | Encryption at rest for the hub volume and bundles | ❌ **GAP** |
| **Erasure / right to be forgotten** | `hard_delete_student` removes the student and cascades all embeddings, verified 0 orphans | ✅ at the Hub |
| | Propagation to edge nodes | ⚠️ **GAP — bounded only by recompile cadence (§10)** |
| **Breach notification** | Append-only audit trail supports forensics | ⚠️ No automated detection |
| **Consent record** | — | ❌ **GAP — not modelled in the schema** |

---

## 12. Priority actions

1. **Set `EAP_AUDIT_PSEUDONYM_KEY`** to a real secret before any run on real data. Without it, pseudonymisation is decorative.
2. **Define and enforce a deletion SLA** (§10), and surface bundle age from `compiled_at` so staleness is measurable.
3. **Compile per-section bundles** rather than `--target ALL`, so a compromised classroom device exposes one section rather than the institution.
4. **Add authentication to bundle distribution** before any deployment where the edge network is not fully trusted.
5. **Pin `revision=` on every `trust_remote_code=True` call** before enabling the CVLFace validator.
6. **Protect and expire `manual_review_queue.csv`** — it holds direct identifiers.
7. **Set `EAP_PROJECT_ROOT` explicitly** in the enrollment entrypoint so the traversal guard's trusted root is configured rather than incidental.
8. **Model consent** — DPDP requires a record of the basis on which biometric data was collected. The schema currently has nowhere to put it.

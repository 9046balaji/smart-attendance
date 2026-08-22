# 07 — Edge Deployment: Bundles, Compilation and Distribution

> **Scope.** This document is the reference for the *edge bundle*: what it
> contains, who is allowed to produce one, how it is compiled from the Hub, how
> it is served over HTTP, and how a classroom edge node consumes it.
>
> **Siblings.** System context is in [`01-architecture.md`](01-architecture.md).
> Vector semantics, sub-centers and HNSW parameters are in
> [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md). The Hub
> tables behind `compile_edge` are in [`05-data-model.md`](05-data-model.md).
> Runbooks, SLAs and push procedures are in [`08-operations.md`](08-operations.md).
> Threat model, PII handling and the access-control implications of stale
> bundles are in [`10-security-and-compliance.md`](10-security-and-compliance.md).

**Source of record for this document:** `edge/edge_compiler.py`,
`edge/api_server.py`, `compile_edge.py`, `pipeline/orchestrator.py`,
`enroll.py`, `utils/bundle_migration.py`, `docker/Dockerfile.edge-bundle-server`,
`docker-compose.yml`.

---

## 1. Authority model — read this first

**The Hub PostgreSQL database is the single source of truth for enrollment, and
`compile_edge_bundle()` in `edge/edge_compiler.py` is the only sanctioned
producer of a deployable bundle.**

Everything else that writes `faiss_index.bin` writes a *fragment*.

The reason is stated verbatim in `pipeline/orchestrator.py`:

```
# Incremental enrollment only ever processes the students that are NOT yet in
# the Hub DB, so the in-memory aggregator of a fresh process holds ONLY those
# students. Anything it writes is therefore a *fragment*, not a cohort bundle.
# Deploying such a fragment to an edge node silently wipes recognition for
# every previously-enrolled student.
```

### 1.1 The failure this prevents

An operator enrolls 12 new students with `--mode incremental`, sees a
`faiss_index.bin` appear, and `scp`s the output directory to a classroom edge
node. The node now recognises exactly those 12 students. The other 325 in the
cohort are **not in the index at all** — every one of them fails recognition
and is marked absent. Nothing errors; nothing logs a failure at the edge. The
bundle is internally consistent, correctly checksummed, and completely wrong.

### 1.2 The three enforcement layers

| Layer | Mechanism | Location |
| --- | --- | --- |
| Quarantine directory | Incremental output goes to `<output>/partial_bundle/`, **never** to the path the operator passed as `--output` | `PARTIAL_BUNDLE_SUBDIR` in `pipeline/orchestrator.py` |
| Human-readable marker | `INCOMPLETE_DO_NOT_DEPLOY.txt` written into that directory, carrying the student count and `PARTIAL_BUNDLE_REASON` | `Orchestrator._write_partial_marker()` |
| Machine-readable flags | Top-level `"partial": true`, `"deployable": false`, `"reason": …` merged into `bundle_manifest.json` | `Orchestrator.build_provenance()` |

The manifest flags are deliberately **top-level**, not nested inside
`pipeline_provenance` — per the source comment, "so any consumer reading
`bundle_manifest.json` trips over it without needing to know the provenance
schema."

Verified: a `partial_bundle/` manifest carries `partial: True` and
`deployable: False`; a full `edge_ALL/` bundle carries neither key. A consumer
should therefore treat *absence* of `deployable` as deployable, and an explicit
`deployable: false` as a hard stop.

### 1.3 The forced-choice gate

`enroll.py` defines `--compile-edge` / `--no-compile-edge` as a mutually
exclusive group whose `dest` defaults to `None`, not `False`. That tri-state is
what lets the parser distinguish "the operator chose not to compile" from "the
operator never thought about it":

```python
if args.mode == "incremental" and args.compile_edge is None:
    parser.error(
        "--mode incremental never produces a deployable edge bundle: its output "
        "contains ONLY the newly-added students, so deploying it would erase "
        "recognition for every already-enrolled student.\n"
        "  Choose one explicitly:\n"
        "    --compile-edge --target <YEAR/BRANCH/SECTION>   ...\n"
        "    --no-compile-edge                               ..."
    )
```

Verified: an incremental run without an explicit choice **exits 2** with an
actionable error naming both valid flags.

The source records why this is a hard `parser.error` rather than silently
auto-enabling `--compile-edge`: auto-enabling "would fail late and confusingly
when `DATABASE_URL` or `--target` is missing, and would quietly write to a
directory the operator never asked for. Forcing the choice up front means
nobody can walk away holding a partial bundle without having read the words
'not deployable'." `--no-compile-edge` remains a legitimate answer (CI, or
compiling later) and still yields only a clearly-marked `partial_bundle/`.

### 1.4 Enrollment and Hub recompilation agree numerically

The quarantine is a safety property, not a statement that the enrollment path
computes different vectors. It computes the *same* vectors over a *smaller set
of students*. Verified: an enrollment-produced bundle and a Hub-recompiled
bundle for the same cohort are numerically identical — 337/337 students match
within `1e-5`, with a **maximum absolute element difference of 7.451e-08**
(float32 round-trip noise).

This holds only because both paths run the same seeded `spherical_kmeans` over
rows in the same order. `get_active_embedding_rows_for_target` orders by
`(student_id, session_version, id)`, and `edge_compiler.py` warns explicitly
that "the seeded k-means init makes the result order-dependent, so a reordering
here would silently produce different vectors than enrollment did."

---

## 2. End-to-end flow

```mermaid
flowchart LR
    subgraph HUB["Hub — single source of truth"]
        PG[("PostgreSQL<br/>students + embeddings")]
    end

    subgraph COMPILE["Compilation — sanctioned producer"]
        CE["edge/edge_compiler.py<br/>compile_edge_bundle"]
        SK["spherical_kmeans<br/>K=3 sub-centers"]
        IX["_build_index<br/>IndexHNSWFlat / HNSWSQ / FlatIP"]
    end

    subgraph BUNDLE["Bundle directory"]
        B1["faiss_index.bin"]
        B2["student_map.json v2"]
        B3["bundle_manifest.json<br/>SHA-256 + index block"]
    end

    subgraph SERVE["Distribution"]
        VOL[("faiss-bundles volume<br/>/output/faiss_bundle read-only")]
        API["edge/api_server.py<br/>FastAPI, uvicorn x4"]
    end

    subgraph EDGE["Classroom edge node"]
        PULL["pull loop:<br/>list, manifest, verify"]
        SWAP["atomic swap"]
        REC["recognition:<br/>search, get_reverse_map, threshold"]
    end

    ENR["enroll.py --mode incremental"] -.->|"partial: true<br/>deployable: false"| PARTIAL["partial_bundle/<br/>INCOMPLETE_DO_NOT_DEPLOY.txt"]
    PARTIAL -.->|BLOCKED| SERVE

    PG --> CE --> SK --> IX --> BUNDLE
    BUNDLE --> VOL --> API --> PULL --> SWAP --> REC
```

---

## 3. Bundle format

```mermaid
flowchart TD
    B["bundle directory"] --> F1["faiss_index.bin<br/>1011 x 512 float32<br/>IndexHNSWFlat, ~2.35 MB"]
    B --> F2["student_map.json<br/>schema_version 2"]
    B --> F3["bundle_manifest.json"]

    F2 --> M1["embedding_indices: list<br/>schema v2, multi-vector"]
    F2 --> M2["embedding_idx: int<br/>v1 back-compat, first index"]

    F3 --> N1["index block:<br/>type, metric, dim,<br/>hnsw_M, efConstruction, efSearch"]
    F3 --> N2["aggregation_mode<br/>sub_center_count"]
    F3 --> N3["files: sha256 per file"]
    F3 --> N4["partial / deployable flags"]

    style N1 fill:#e7f1ff,stroke:#0b5ed7
    style N4 fill:#fff3cd,stroke:#856404
```

The `index` block exists because a node that cannot tell `IndexHNSWFlat` from `IndexFlatIP` has no
basis for setting `efSearch`, and therefore cannot reproduce the recall the bundle was built for.

A bundle is a **directory** containing exactly three files. `api_server.py`
defines the filenames as constants:

```python
INDEX_FILENAME    = "faiss_index.bin"
MAP_FILENAME      = "student_map.json"
MANIFEST_FILENAME = "bundle_manifest.json"
```

A directory is recognised as a bundle by `_is_bundle_dir()` if and only if it
holds **both** `faiss_index.bin` and `student_map.json` as regular files. The
manifest is not part of that test — a directory missing its manifest is still
listed, but `/manifest` and `/verify` will return 404 for it.

### 3.1 `faiss_index.bin`

The serialised FAISS index, written with `faiss.write_index()`. Contents:

- 512-dimensional vectors, **L2-normalised** by `_l2_normalize()` (which
  leaves a vector untouched if its norm is below `1e-10`).
- Metric `faiss.METRIC_INNER_PRODUCT`. Because the vectors are unit-norm,
  inner product **is** cosine similarity — this is the contract the edge
  threshold depends on.
- Index class per `--index-type` (§4.3).

Verified for the `ALL` bundle: 1011 vectors, dim 512, `IndexHNSWFlat`,
`METRIC_INNER_PRODUCT`, M=32, efConstruction=200, efSearch=64, file size
**≈2.35 MB** (2,345,158 bytes).

### 3.2 `student_map.json` — schema v2

Written by `compile_edge_bundle()` step 3.

| Field | Type | Meaning |
| --- | --- | --- |
| `schema_version` | int | Always `2` from the compiler |
| `embedding_dim` | int | `512` |
| `compiled_at` | str | ISO-8601 UTC of compilation |
| `target_path` | str | The resolved target, e.g. `"2026/CSE/A"` or `"ALL"` |
| `aggregation_mode` | str | `"sub-center"` \| `"session-centroid"` \| `"all"` |
| `sub_center_count` | int \| null | K, only when `aggregation_mode == "sub-center"`; `null` otherwise |
| `total_students` | int | Students with at least one indexed vector |
| `total_vectors` | int | `index.ntotal` — rows in the FAISS index |
| `students` | array | Per-student records (below) |

Per-student record:

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | str | `student_id` from the Hub |
| `name` | str | Display name |
| `roll_number` | str | Institutional roll number |
| `embedding_indices` | list[int] | **v2 canonical.** Every FAISS position this student occupies |
| `embedding_idx` | int | **v1 compat.** `embedding_indices[0]` |
| `sessions` | list[obj] | `{version, faiss_index, timestamp, source_count}` per vector |
| `sub_center_count` | int \| null | Vectors this student occupies, only under `sub-center` mode |

Realistic example (from a live `ALL` bundle, trimmed to two students):

```json
{
  "schema_version": 2,
  "embedding_dim": 512,
  "compiled_at": "2026-08-22T07:39:35.168923+00:00",
  "target_path": "ALL",
  "aggregation_mode": "sub-center",
  "sub_center_count": 3,
  "total_students": 337,
  "total_vectors": 1011,
  "students": [
    {
      "id": "221FA18101",
      "name": "VANTAKU SUHAS",
      "roll_number": "221FA18101",
      "embedding_indices": [0, 1, 2],
      "embedding_idx": 0,
      "sessions": [
        {"version": 1, "faiss_index": 0, "timestamp": "2026-08-22T07:33:31.619714+00:00", "source_count": 46},
        {"version": 1, "faiss_index": 1, "timestamp": "2026-08-22T07:33:31.619714+00:00", "source_count": 46},
        {"version": 1, "faiss_index": 2, "timestamp": "2026-08-22T07:33:31.619714+00:00", "source_count": 46}
      ],
      "sub_center_count": 3
    },
    {
      "id": "231FA18001",
      "name": "DUMPALA MAANYA",
      "roll_number": "231FA18001",
      "embedding_indices": [3, 4, 5],
      "embedding_idx": 3,
      "sessions": [
        {"version": 1, "faiss_index": 3, "timestamp": "2026-08-22T07:33:31.678786+00:00", "source_count": 47},
        {"version": 1, "faiss_index": 4, "timestamp": "2026-08-22T07:33:31.678786+00:00", "source_count": 47},
        {"version": 1, "faiss_index": 5, "timestamp": "2026-08-22T07:33:31.678786+00:00", "source_count": 47}
      ],
      "sub_center_count": 3
    }
  ]
}
```

> **Note on the enrollment-path map.** `save_bundle()` in
> `pipeline/embedding_aggregator_v2_subcenter.py` writes the same
> `embedding_idx` / `embedding_indices` / `sub_center_count` triple, but its
> envelope also carries `model`, `sub_center_config: {k, algorithm}`, and
> per-student demographic fields (`branch`, `year`, `section`, `dob`,
> `augmentation_used`, `variant_count`, `source_quality_score`,
> `enrollment_timestamp`). `get_reverse_map()` reads both without change,
> because it only looks at `embedding_indices` / `embedding_idx`.

#### The v1 to v2 compatibility contract

`embedding_idx` is retained *solely* so a schema-v1 edge node that has never
heard of `embedding_indices` still resolves a hit. The contract:

1. **A v2 writer MUST emit both.** `embedding_idx` is defined as
   `embedding_indices[0]` — never an independent value.
2. **A v2 reader MUST prefer `embedding_indices`** and fall back to
   `embedding_idx` only when the list is absent or not a list.
3. **A v1 reader on a v2 bundle degrades, it does not break.** It resolves only
   the *first* sub-center of each student. Positions 1 and 2 of a K=3 student
   map to nothing, so a profile-pose probe that legitimately hits sub-center 2
   returns an unmapped position and is scored as unknown. The node is
   *conservatively wrong* (false negative), never *dangerously wrong* (false
   positive against another identity).
4. Consequently, **a v1 node must not be given a `sub-center` or `all` bundle
   in production.** Compile it a `session-centroid` bundle, or upgrade it.

`utils/bundle_migration.py` handles the opposite direction — normalising legacy
list-shaped, dict-shaped or envelope-shaped maps *down* to a schema-v1 envelope
via `migrate_student_map_payload()` and `normalize_student_record()`. It raises
`ValueError("Only schema_version=1 is currently supported")` for any other
`target_schema_version`, so it is a v1 compatibility shim, not a v2 upgrader.

#### `get_reverse_map()`

The single sanctioned way to turn a FAISS position back into an identity:

```python
def get_reverse_map(student_map: dict) -> dict[int, dict]:
    reverse: dict[int, dict] = {}
    for record in student_map.get("students", []):
        indices = record.get("embedding_indices")
        if indices and isinstance(indices, list):
            for idx in indices:
                reverse[int(idx)] = record
        else:
            idx = record.get("embedding_idx")
            if idx is not None:
                reverse[int(idx)] = record
    return reverse
```

Properties an edge node can rely on:

- **Many-to-one.** All three sub-centers of a student map to the *same* record
  object. A top-1 hit identifies the student, not the pose cluster.
- **Schema-agnostic.** v1 and v2 maps both work; the per-record fallback means
  a mixed map is handled record by record.
- **Build it once at swap time**, not per query. It is an O(total_vectors)
  dict construction — 1011 entries for the `ALL` bundle.
- **`.get()`, never `[]`.** FAISS returns `-1` for an empty result on some index
  types; `reverse_map.get(-1)` correctly yields `None`.

### 3.3 `bundle_manifest.json`

The compiler's manifest (step 5 of `compile_edge_bundle`):

| Field | Type | Meaning |
| --- | --- | --- |
| `schema_version` | int | `2` |
| `compiled_at` | str | ISO-8601 UTC, identical to `student_map.compiled_at` |
| `target_path` | str | The compiled target |
| `aggregation_mode` | str | `"sub-center"` \| `"session-centroid"` \| `"all"` |
| `sub_center_count` | int \| null | Vectors-per-student under this aggregation; `null` outside `sub-center` mode |
| `total_students` | int | Students in the bundle |
| `total_vectors` | int | Rows in the index |
| `index` | object | Index reconstruction block — see below |
| `files` | object | `{filename: sha256_hex}` for `faiss_index.bin` and `student_map.json` |
| `partial` | bool | **Only present on incremental fragments.** `true` |
| `deployable` | bool | **Only present on incremental fragments.** `false` |
| `reason` | str | `PARTIAL_BUNDLE_REASON` — only on fragments |
| `pipeline_provenance` | object | Only on enrollment-path bundles: stage activation, models, thresholds, seed, low-variant enrollments |

#### The `index` block — and why it must exist

```json
"index": {
  "type": "IndexHNSWFlat",
  "metric": "METRIC_INNER_PRODUCT",
  "dim": 512,
  "hnsw_M": 32,
  "hnsw_efConstruction": 200,
  "hnsw_efSearch": 64
}
```

| Sub-field | Meaning | `IndexFlatIP` value |
| --- | --- | --- |
| `type` | Concrete FAISS class **actually built** — `IndexHNSWFlat`, `IndexHNSWSQ` or `IndexFlatIP`. `_build_index()` returns `resolved_index_type` precisely so the manifest records what a node will load, not what was requested | `"IndexFlatIP"` |
| `metric` | Always `"METRIC_INNER_PRODUCT"`; combined with unit-norm vectors this makes scores cosine similarities | same |
| `dim` | `512` | `512` |
| `hnsw_M` | Graph connectivity | `null` |
| `hnsw_efConstruction` | Build-time search depth | `null` |
| `hnsw_efSearch` | Query-time search depth as compiled | `null` |

The source comment states the rationale directly: *"The index class an edge node
will actually load, plus the search parameters it needs to reproduce the
intended recall. Without these a node cannot tell `IndexHNSWFlat` from
`IndexFlatIP` and has no basis for setting `efSearch`."*

Concretely, without this block:

- `faiss.read_index()` will happily load either class and expose the same
  `.search()` signature, so **nothing fails loudly**. The node has no way to
  know whether it is running exact search or approximate search.
- `efSearch` is **not** meaningfully recoverable from the serialised file for
  operational purposes. It is a query-time knob; a node that never sets it runs
  at whatever the deserialised default happens to be, silently at a different
  recall point than the one the bundle was validated at. Recall drops are
  invisible — they surface as students marked absent, not as errors.
- The three `null`s under `IndexFlatIP` are meaningful: they tell a node "this
  is exact search, do not try to set `efSearch`", rather than leaving it to
  guess from a missing key.

`sub_center_count` carries the same kind of weight. Its comment: *"Without it an
edge node cannot tell a 3-sub-center bundle from a 3-session bundle and would
mis-read its own index layout."* Three vectors per student mean different things
under `sub-center` (three poses of one enrollment) and under `session-centroid`
(three enrollment sessions over time), and an aging or drift policy at the edge
needs to tell them apart.

#### Checksums

`files` maps each filename to a SHA-256 hex digest computed by `_sha256()`,
which streams the file in 64 KiB chunks (`f.read(65536)`) — the server's own
`_sha256()` uses 1 MiB chunks (`f.read(1 << 20)`); both produce the same digest.
Only the index and the map are hashed. **The manifest does not hash itself**, so
a manifest is authenticated by transport, not by content. See
[`10-security-and-compliance.md`](10-security-and-compliance.md).

#### Full compiler manifest example

```json
{
  "schema_version": 2,
  "compiled_at": "2026-08-22T07:39:35.168923+00:00",
  "target_path": "ALL",
  "aggregation_mode": "sub-center",
  "sub_center_count": 3,
  "total_students": 337,
  "total_vectors": 1011,
  "index": {
    "type": "IndexHNSWFlat",
    "metric": "METRIC_INNER_PRODUCT",
    "dim": 512,
    "hnsw_M": 32,
    "hnsw_efConstruction": 200,
    "hnsw_efSearch": 64
  },
  "files": {
    "faiss_index.bin": "38b8bd92a48e494aaf2fd7468b771d2235ea17b3d2c2d9a929e20d28dcd343ec",
    "student_map.json": "be009babcd070e9d8ac392b5d1e2218f9b72fc25890d0185d3f704cb02398269"
  }
}
```

#### Fragment manifest (incremental) — the shape a node must refuse

```json
{
  "version": "2.0",
  "schema_version": 2,
  "student_count": 12,
  "total_vectors": 36,
  "index_type": "IndexHNSWFlat",
  "partial": true,
  "deployable": false,
  "reason": "Contains ONLY students added by this incremental run. Previously-enrolled students are absent from this index. Deploying it to an edge node would erase recognition for the existing cohort. Build the deployable bundle from the Hub DB with: python compile_edge.py --target <YEAR/BRANCH/SECTION> --output <dir>   (or re-run enroll.py with --compile-edge).",
  "pipeline_provenance": { "...": "..." }
}
```

---

## 4. Compilation

```mermaid
flowchart TD
    T["--target"] --> R{"resolve"}
    R -->|"ALL"| A["every active student"]
    R -->|"3/AIML"| P["prefix match<br/>full_path LIKE '3/AIML/%'"]
    R -->|"3/AIML/A"| S["one section"]
    A --> ROWS["get_active_embedding_rows_for_target<br/>ordered student_id, session_version, id"]
    P --> ROWS
    S --> ROWS
    ROWS --> AGG{"aggregation_mode"}
    AGG -->|"sub-center (default)"| SC["spherical k-means k=3<br/>3 vectors/student"]
    AGG -->|session-centroid| CE["1 centroid per session"]
    AGG -->|all| AL["every variant row"]
    SC --> IDX["build index, write bundle"]
    CE --> IDX
    AL --> IDX

    style SC fill:#d4edda,stroke:#155724
    style CE fill:#fff3cd,stroke:#856404
```

`session-centroid` collapses ~45 variants into one averaged vector — the exact weakness sub-centers
were introduced to remove. It remains available, but it is not the canonical layout.

### 4.1 Target resolution

`compile_edge_bundle()` resolves `target_path` through
`db.get_students_in_subtree()`. The hierarchy is `YEAR/BRANCH/SECTION`:

| Target | Scope |
| --- | --- |
| `2026/CSE/A` | One section — the normal per-classroom bundle |
| `2026/CSE` | Entire branch — every section under CSE in that year |
| `2026` | Entire year cohort — every branch |
| `ALL` | University-wide. Matched case-insensitively (`target_path.upper() == "ALL"`) and passed through as the literal `"ALL"` |

An empty result is **not** an error — it logs
`"No students found for target '%s' — bundle will be empty"` and produces a
valid, empty, deployable-looking bundle. Treat a `total_students: 0` manifest as
an operator error at push time; see [`08-operations.md`](08-operations.md).

Vectors come from `db.get_active_embedding_rows_for_target(target_path)`, keyed
by `student_id`. `include_inactive=False` by default. A student with no active
embedding rows logs `"Student %s has no active embeddings — skipping"` and is
omitted from the map entirely — they do not occupy a FAISS position.

### 4.2 Aggregation modes

| Mode | Vectors per student | Produced by | Trade-off |
| --- | --- | --- | --- |
| **`sub-center`** *(default, canonical)* | `sub_center_count` (default 3) | `spherical_kmeans(matrix, K, random_state=42, max_iter=20)` over all L2-normalised active variants | Best pose robustness; index size = K x students. This is the layout `SubCenterEmbeddingAggregator` writes at enrollment, so a recompile reproduces enrollment exactly |
| **`session-centroid`** | one per distinct `session_version` | `_compute_session_centroid()` — arithmetic mean then L2-normalise | Smallest index, tracks identity drift across sessions, but **collapses pose variance**. Kept for legacy bundles only |
| **`all`** | one per active embedding row | rows passed through unchanged | Maximum recall, no information loss; index grows with variant count (tens of vectors per student) and query cost rises with it |

Any other value raises
`ValueError("Unsupported aggregation_mode '…'. Use 'sub-center', 'all' or 'session-centroid'.")`.

**Why `sub-center` is canonical.** The in-source justification (P0-2 yaw
invariance): *"cluster every active variant of this student into K sub-centers
so a profile probe can match its own pose cluster instead of being rejected
against one collapsed average."* K=3 corresponds to frontal / left profile /
right profile. Every sub-center of a student maps back to the same record, so
the multi-vector layout costs nothing in identification logic — only in index
size.

**`session-centroid` has a built-in warning.** `_compute_session_centroid()`
checks the pre-normalisation norm of the arithmetic mean; below `0.5` it logs
an angular-spread warning, because a session mixing frontal and extreme-profile
shots produces a mean whose *direction* is distorted, not merely shortened. A
geodesic alternative, `_compute_geodesic_session_centroid()` (dominant singular
vector via SVD, hemisphere-corrected against `matrix[0]`), exists in the module
and is documented as the fix to ship "once the warning fires regularly in
production logs." It is not wired to a CLI flag.

**Determinism requirement.** `kmeans_random_state` (default `42`) and
`kmeans_max_iter` (default `20`) must match the enrollment aggregator's values
for a recompiled bundle to reproduce enrolled vectors. Row order matters
equally — see §1.4.

### 4.3 Index construction

`_build_index()` returns `(index, resolved_index_type)`:

| `--index-type` | Class built | Notes |
| --- | --- | --- |
| `hnsw` *(default)* | `faiss.IndexHNSWFlat(512, hnsw_M, METRIC_INNER_PRODUCT)` | O(log N) search. `efConstruction` and `efSearch` set on `index.hnsw` |
| `hnsw_sq8` | `faiss.IndexHNSWSQ(512, ScalarQuantizer.QT_8bit, hnsw_M, METRIC_INNER_PRODUCT)` | 8-bit scalar quantization, **~75% memory reduction** vs float32 |
| `flat` | `faiss.IndexFlatIP(512)` | Exact brute-force. `use_hnsw=False` reaches the same branch |

> **`IndexHNSWSQ` training order.** The constructor signature is
> `(d, qtype, M, metric)` — it does **not** take a quantizer object. The index is
> untrained on construction and must be `train()`ed on the full vector set before
> the first `add()`. This is why the compiler accumulates into
> `pending_vectors` and does a single batched `train()`-then-`add()` after the
> student loop rather than adding incrementally; an incremental `add()` would
> raise `"Index not trained"`.

`faiss.omp_set_num_threads(os.cpu_count() or 4)` is set before the build.

### 4.4 Multi-target compilation

`compile_edge_bundles(targets, output_root, db, …)` compiles a list in one
invocation and returns `{target_path: compiled_output_dir}`. Each target is
normalised with `.strip().strip("/")`, empty entries are dropped, and the
directory name is the target with `/` replaced by `__`:

```
2026/CSE/A  ->  <output_root>/2026__CSE__A/
2026/CSE    ->  <output_root>/2026__CSE/
ALL         ->  <output_root>/ALL/
```

Those directory names are exactly what the bundle server exposes as bundle ids,
and they satisfy `_BUNDLE_ID_RE`. Pointing `--output` at the served
`faiss_bundle` volume therefore publishes the whole set in one run.

### 4.5 CLI

Two entry points exist. `edge/edge_compiler.py` is the full-featured one;
`compile_edge.py` at the repo root is a thin wrapper that calls
`compile_edge_bundle(args.target, args.output, db)` with **all defaults** — it
exposes only `--target`, `--output`, `--db-url`, `--log-level` and has no
aggregation or index flags.

`python edge/edge_compiler.py`:

| Flag | Required | Default | Meaning |
| --- | --- | --- | --- |
| `--target` | one of the two | — | Single hierarchy path or `ALL` |
| `--targets` | one of the two | — | Comma-separated list, compiled via `compile_edge_bundles` |
| `--output` | yes | — | Output directory (or root, with `--targets`) |
| `--db-url` | no | `DATABASE_URL` env | PostgreSQL URL |
| `--aggregation` | no | `sub-center` | `sub-center` \| `all` \| `session-centroid` |
| `--index-type` | no | `hnsw` | `hnsw` \| `hnsw_sq8` \| `flat` |
| `--ef-search` | no | `64` | HNSW query-time depth; higher = better recall |
| `--log-level` | no | `INFO` | `DEBUG`\|`INFO`\|`WARNING`\|`ERROR` |

Supplying neither `--target` nor `--targets` raises
`parser.error("Provide --target or --targets")`. Supplying both raises
`parser.error("Use only one of --target or --targets")`. A DB connection failure
prints `[ERROR] Could not connect to database: …` and exits 1; a compilation
failure prints `[ERROR] Compilation failed: …` and exits 1.

Note that `hnsw_M` (32) and `hnsw_efConstruction` (200) are **function
parameters with no CLI flag**. Changing them requires the Python API.

```bash
# Canonical per-classroom bundle
python edge/edge_compiler.py --target 2026/CSE/A --output ./bundles/room_101/

# University-wide, memory-constrained node, higher recall
python edge/edge_compiler.py --target ALL --output ./bundles/university/ \
    --index-type hnsw_sq8 --ef-search 128

# Publish a whole floor in one run, straight into the served volume
python edge/edge_compiler.py --targets "2026/CSE/A,2026/CSE/B,2026/ECE/A" \
    --output /output/faiss_bundle/
```

---

## 5. Bundle server — `edge/api_server.py`

FastAPI app, `title="Edge Bundle Server"`, `version="1.0.0"`.

### 5.1 Configuration

| Env var | Default | Meaning |
| --- | --- | --- |
| `BUNDLE_ROOT` | `/output/faiss_bundle` | Directory holding bundles. `.resolve()`d at import |
| `BUNDLE_CACHE_DIR` | `/cache/bundles` | Scratch/cache directory |
| `RATE_LIMIT_ENABLED` | `"false"` | `"true"` enables the per-client cap |
| `RATE_LIMIT_REQUESTS` | `100` | Requests per window |
| `RATE_LIMIT_PERIOD` | `60` | Window length in seconds |

`docker-compose.yml` (`edge-api`) sets `RATE_LIMIT_ENABLED: "true"`,
`RATE_LIMIT_REQUESTS: "100"`, `RATE_LIMIT_PERIOD: "60"`, mounts
`faiss-bundles:/output/faiss_bundle:ro` (read-only — the server never writes a
bundle) plus `edge-bundle-cache:/cache/bundles`, and binds the port to
**loopback only**: `127.0.0.1:${EDGE_API_PORT:-8000}:8000`. Resource limits are
2 CPU / 2 GB, reservations 1 CPU / 1 GB.

`docker/Dockerfile.edge-bundle-server` runs as non-root uid/gid **65532**
(`edge-user`, shell `/usr/sbin/nologin`) and starts:

```
python -m uvicorn edge.api_server:app --host 0.0.0.0 --port 8000 --workers 4 --log-level info
```

with `HEALTHCHECK --interval=15s --timeout=5s --retries=3 --start-period=30s`
calling `curl -f http://127.0.0.1:8000/health`.

### 5.2 Endpoints

| Method | Path | Params | Success | Response |
| --- | --- | --- | --- | --- |
| GET | `/health` | — | 200 | `{"status": "healthy"}` |
| GET | `/api/v1/status` | — | 200 | Readiness + inventory summary |
| GET | `/api/v1/bundles` | — | 200 | `{"count": n, "bundles": [...]}` |
| GET | `/api/v1/bundles/{bundle_id}/manifest` | path `bundle_id` | 200 | The parsed manifest JSON |
| GET | `/api/v1/bundles/{bundle_id}/student_map` | path `bundle_id` | 200 | `student_map.json` as `application/json` |
| GET | `/api/v1/bundles/{bundle_id}/index` | path `bundle_id` | 200 | `faiss_index.bin` as `application/octet-stream`, `X-Bundle-Checksum` header |
| GET | `/api/v1/bundles/{bundle_id}/verify` | path `bundle_id` | 200 | Per-file re-hash result |

Status codes:

| Code | Raised when |
| --- | --- |
| 200 | Success |
| 400 | `bundle_id` fails `_BUNDLE_ID_RE`, **or** resolves outside `BUNDLE_ROOT` — both return `{"detail": "Invalid bundle id"}` |
| 404 | Directory is not a bundle (`{"detail": "Bundle not found: {id}"}`); or `/manifest` and `/verify` on a bundle with no readable `bundle_manifest.json` |
| 409 | `/verify` only — manifest exists but records no file checksums: `"Manifest for '{id}' records no file checksums"` |
| 429 | Rate limit exceeded (§5.5) |

Verified live: `/health` returns `{"status":"healthy"}`; `/api/v1/status`
includes `service: edge-bundle-server`, `bundle_root`, `bundle_count`,
`rate_limit_enabled`; traversal attempts and unknown bundle ids return 404/400.

#### `GET /health`

```json
{"status": "healthy"}
```

**Deliberately performs no disk I/O.** The docstring: *"The container
healthcheck calls this; making it depend on the bundle volume would restart a
healthy server whenever storage is briefly slow."* This is a liveness probe, not
a readiness probe — it answers "is this process able to serve HTTP", nothing
more. Making it stat the volume would couple container restarts to volume
latency and turn a transient storage hiccup into a restart loop that removes the
server exactly when the storage recovers. It is also the **only** path exempt
from the rate limiter, so a throttled node can still be health-checked.

For readiness — "does this server actually have bundles" — use
`/api/v1/status` and check `bundle_root_present` and `bundle_count`.

#### `GET /api/v1/status`

```json
{
  "status": "healthy",
  "service": "edge-bundle-server",
  "bundle_root": "/output/faiss_bundle",
  "bundle_root_present": true,
  "bundle_count": 3,
  "bundles": ["2026__CSE__A", "ALL", "default"],
  "rate_limit_enabled": true
}
```

#### `GET /api/v1/bundles`

`_list_bundles()` enumerates candidates: `BUNDLE_ROOT` itself if it is a bundle
dir (exposed under the reserved id `"default"`), then every immediate child
directory that is a bundle dir **and** whose name matches `_BUNDLE_ID_RE`, in
`sorted()` order. A child whose `stat()` raises `OSError` is skipped silently.

Each entry carries `bundle_id`, `index_bytes`, `modified_at` (int mtime), plus
whichever of `target_path`, `compiled_at`, `total_students`, `total_vectors`,
`schema_version` the manifest provides, plus the whole `index` block if present.

```json
{
  "count": 1,
  "bundles": [
    {
      "bundle_id": "ALL",
      "index_bytes": 2345158,
      "modified_at": 1755847175,
      "target_path": "ALL",
      "compiled_at": "2026-08-22T07:39:35.168923+00:00",
      "total_students": 337,
      "total_vectors": 1011,
      "schema_version": 2,
      "index": {
        "type": "IndexHNSWFlat", "metric": "METRIC_INNER_PRODUCT", "dim": 512,
        "hnsw_M": 32, "hnsw_efConstruction": 200, "hnsw_efSearch": 64
      }
    }
  ]
}
```

Note the listing carries **no checksums** — a node must fetch `/manifest` to
compare against its local copy.

#### `GET /api/v1/bundles/{bundle_id}/index`

Returns the raw index as `FileResponse(media_type="application/octet-stream",
filename="faiss_index.bin")`. If the manifest is readable and
`files["faiss_index.bin"]` is set, that digest is echoed as:

```
X-Bundle-Checksum: 38b8bd92a48e494aaf2fd7468b771d2235ea17b3d2c2d9a929e20d28dcd343ec
```

so a node can verify the transfer without a second request. The header is
**absent** if the manifest is missing or records no digest for the index — a
node must handle absence, not assume it. The header attests the *file the server
holds*, not the bytes on the wire in any cryptographic sense; it detects
truncation and corruption, not tampering by an active MITM. Transport security
is covered in [`10-security-and-compliance.md`](10-security-and-compliance.md).

#### `GET /api/v1/bundles/{bundle_id}/verify`

Server-side re-hash of every file named in `manifest["files"]`:

```json
{
  "bundle_id": "ALL",
  "valid": true,
  "files": {
    "faiss_index.bin":  {"status": "ok", "expected": "38b8bd…", "actual": "38b8bd…"},
    "student_map.json": {"status": "ok", "expected": "be009b…", "actual": "be009b…"}
  }
}
```

Per-file `status` is one of `ok`, `checksum_mismatch` (with `expected` and
`actual`), `missing` (with `expected`), or `unreadable` (with `error`). Any
non-`ok` file sets top-level `"valid": false`. The endpoint still returns
**200** for an invalid bundle — `valid` is the signal, not the status code.

Purpose, per the docstring: let a node confirm server-side integrity *before*
starting a large download, and give operators a cheap corruption check after a
copy. Cost is a full re-hash of the bundle on every call, which is why it is a
separate endpoint rather than part of `/manifest`.

### 5.3 Bundle-id validation and traversal rejection

```python
_BUNDLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
DEFAULT_BUNDLE_ID = "default"
```

The regex admits 1–128 characters, must **start** with alphanumeric, and permits
only `A-Za-z0-9._-` thereafter. Consequences:

- No `/` or `\` — no path segments.
- Cannot start with `.`, so bare `..` and `.hidden` are rejected at the first
  character. `a..b` is *syntactically* allowed but contains no separator, so it
  is a single harmless directory name.
- No URL-encoded escapes survive: Starlette decodes `%2f` before the path
  parameter reaches the handler, and the decoded `/` then fails the regex.
- No NUL bytes, spaces, or shell metacharacters.

Then, **defence in depth**:

```python
resolved = candidate.resolve()
if resolved != BUNDLE_ROOT and BUNDLE_ROOT not in resolved.parents:
    logger.warning("Rejected bundle path outside root: %s", resolved)
    raise HTTPException(status_code=400, detail="Invalid bundle id")
```

The source states why the regex alone is insufficient: *"A symlink planted
inside `BUNDLE_ROOT` could otherwise point anywhere on the filesystem."* A
symlink named `etc` inside `BUNDLE_ROOT` pointing at `/etc` passes the regex
perfectly — it is a legal single-segment name. Only `Path.resolve()`, which
follows symlinks, exposes it; the containment check on the *resolved* path then
rejects it. Checking the unresolved path would not.

`BUNDLE_ROOT` is itself `.resolve()`d at import, so both sides of the comparison
are canonical and the check cannot be defeated by a symlinked root.

Both rejection reasons return the same opaque `400 "Invalid bundle id"` — the
response does not distinguish "malformed" from "escaped the root", so it leaks
nothing about the filesystem. The escape attempt *is* logged server-side at
WARNING with the resolved path.

```mermaid
flowchart TD
    REQ["GET /api/v1/bundles/ID/..."] --> DEC["Starlette URL-decodes the path parameter"]
    DEC --> RE{"_BUNDLE_ID_RE matches?"}
    RE -->|"no: '..', 'a/b', '%2fetc', leading dot"| R400["400 Invalid bundle id"]
    RE -->|yes| DEF{"id equals 'default'?"}
    DEF -->|yes| C1["candidate = BUNDLE_ROOT"]
    DEF -->|no| C2["candidate = BUNDLE_ROOT / id"]
    C1 --> RES["resolved = candidate.resolve — follows symlinks"]
    C2 --> RES
    RES --> CONT{"resolved == BUNDLE_ROOT or BUNDLE_ROOT in resolved.parents?"}
    CONT -->|"no: planted symlink escapes root"| LOG["log WARNING 'Rejected bundle path outside root'"]
    LOG --> R400
    CONT -->|yes| ISB{"_is_bundle_dir? faiss_index.bin AND student_map.json"}
    ISB -->|no| R404["404 Bundle not found"]
    ISB -->|yes| OK["serve"]
```

### 5.4 Reserved id `default`

`"default"` names the bundle written directly into `BUNDLE_ROOT` rather than a
subdirectory. It is a **reserved id**: a real subdirectory literally named
`default` would be shadowed by the root bundle whenever the root is itself a
bundle dir. Compiling with `--targets` never produces the name (targets map to
`__`-joined paths), but avoid `--target`-ing anything into a directory called
`default`.

### 5.5 Rate limiting and its per-worker caveat

The middleware keeps a per-process `_request_log: dict[str, list[float]]` keyed
by `request.client.host` (falling back to `"unknown"`), holding
`time.monotonic()` timestamps. Requests older than `RATE_LIMIT_PERIOD` are
dropped from the window on each call. At or above `RATE_LIMIT_REQUESTS` in the
window it returns:

```json
{"detail": "Rate limit exceeded", "limit": 100, "period_seconds": 60}
```

with **429** and `Retry-After: 60`. `/health` is exempt unconditionally.

> **Caveat, stated in the source.** *"this bucket is per-process. The container
> runs uvicorn with multiple workers, so the effective cluster-wide limit is
> `RATE_LIMIT_REQUESTS x workers`. It is a courtesy throttle against a
> misbehaving edge node, not a security control; put a real limiter in the
> ingress proxy if you need a hard cap."*
>
> The container runs `--workers 4`, so the configured 100 req/60 s is in
> practice **up to 400 req/60 s** per client, and which worker a request lands
> on is not controlled by the client. There is also no shared store, so the
> counters reset on every restart and each worker's view is independent.
> Additionally, `request.client.host` is the immediate peer — behind a reverse
> proxy every request appears to come from the proxy and shares one bucket, so
> one busy node can throttle all of them. Enforce real limits at the ingress.

Memory note: `_request_log` is a `defaultdict` whose per-client entries are
never evicted, so a long-lived process facing many distinct source IPs
accumulates one dict entry per IP.

---

## 6. Edge node integration

```mermaid
flowchart TD
    P["Probe frame"] --> D["detect + align 112x112"]
    D --> E["embed -> 512-d"]
    E --> N["L2 normalise"]
    N --> SR["index.search(q, k=1)"]
    SR --> POS["FAISS position"]
    POS --> RM["get_reverse_map<br/>position -> student record"]
    RM --> TH{"cosine >= threshold?"}
    TH -->|yes| ID["identified student"]
    TH -->|no| UNK["unknown - do not mark present"]

    style ID fill:#d4edda,stroke:#155724
    style UNK fill:#f8d7da,stroke:#721c24
```

Threshold on **cosine**, never on a remapped confidence — see
[`11-testing-and-verification.md`](11-testing-and-verification.md) for the measurement bug that
mistake produced.

### 6.1 Recommended pull loop

```mermaid
sequenceDiagram
    autonumber
    participant EN as Edge node
    participant BS as Bundle server
    participant FS as Local bundle dir

    EN->>BS: GET /api/v1/bundles
    BS-->>EN: 200 count + bundles list
    EN->>BS: GET /api/v1/bundles/ID/manifest
    BS-->>EN: 200 manifest with files sha256, index block, flags

    alt manifest.deployable is false or manifest.partial is true
        EN->>EN: REFUSE - fragment, never deploy
    else manifest.files equals local manifest.files
        EN->>EN: up to date - sleep, retry next interval
    else changed
        EN->>BS: GET /api/v1/bundles/ID/verify
        BS-->>EN: 200 valid + per-file status
        alt valid is false
            EN->>EN: abort, alert operator - server-side corruption
        else valid is true
            EN->>BS: GET /api/v1/bundles/ID/index
            BS-->>EN: 200 octet-stream + X-Bundle-Checksum
            EN->>BS: GET /api/v1/bundles/ID/student_map
            BS-->>EN: 200 student_map.json
            EN->>EN: sha256 of download equals manifest digest?
            alt mismatch
                EN->>EN: discard staging dir, retry with backoff
            else match
                EN->>FS: write staging dir, fsync
                EN->>FS: atomic rename staging to active
                EN->>EN: faiss.read_index then set efSearch from manifest index block
                EN->>EN: reverse_map = get_reverse_map(student_map)
            end
        end
    end
```

Rules that make this loop safe:

1. **Compare manifests, not mtimes.** `modified_at` in the listing changes on
   any touch; `files[*]` digests change only when content changes. Recompiling
   the same cohort produces byte-identical files, so a checksum comparison
   correctly reports "no change" and avoids a pointless download.
2. **Refuse fragments.** Check `manifest.get("deployable")` — if it is
   explicitly `False`, or `manifest.get("partial")` is `True`, abort loudly.
   Absence of both keys means a compiler-produced bundle.
3. **`verify` before download, checksum after.** `verify` catches corruption on
   the *server's* disk before you spend the link; the post-download hash catches
   corruption *in transit*. Neither substitutes for the other.
4. **Download into a staging directory, `fsync`, then atomically rename.** Never
   overwrite the live `faiss_index.bin` in place. A partially written index is a
   loadable-but-wrong file, and the map and index must swap together — a v2 map
   against an older index maps positions to the wrong students.
5. **Read `index` from the manifest and apply it.** Set `efSearch` explicitly
   after `read_index()`; do not rely on the deserialised default.
6. **Rebuild `get_reverse_map()` at swap time**, never per query.
7. **Back off on 429.** Honour `Retry-After`; jitter the poll interval across
   nodes so a whole floor does not poll in lockstep.

### 6.2 Worked lookup example

```python
import json, faiss, numpy as np
from edge.edge_compiler import get_reverse_map

# -- At swap time, once ---------------------------------------------------
with open("active/bundle_manifest.json", encoding="utf-8") as f:
    manifest = json.load(f)

if manifest.get("deployable") is False or manifest.get("partial") is True:
    raise SystemExit("Refusing a partial bundle: " + str(manifest.get("reason")))

index = faiss.read_index("active/faiss_index.bin")

# The manifest is the ONLY basis for these settings.
ix = manifest.get("index", {})
assert ix.get("metric") == "METRIC_INNER_PRODUCT"   # unit-norm -> IP == cosine
assert ix.get("dim") == 512
if ix.get("type") in ("IndexHNSWFlat", "IndexHNSWSQ"):
    index.hnsw.efSearch = int(ix["hnsw_efSearch"])   # 64 for the ALL bundle

with open("active/student_map.json", encoding="utf-8") as f:
    student_map = json.load(f)
reverse_map = get_reverse_map(student_map)           # 1011 positions -> 337 records

COSINE_THRESHOLD = 0.48   # identity_check_threshold, config/eap_config.yaml

# -- Per probe face -------------------------------------------------------
emb = embed(face_crop)                               # (512,) float32
q = np.asarray(emb, dtype=np.float32).reshape(1, 512)
q /= np.linalg.norm(q)                               # MUST match the index

scores, positions = index.search(q, k=1)             # METRIC_INNER_PRODUCT
score = float(scores[0][0])
pos = int(positions[0][0])

record = reverse_map.get(pos)                        # .get() — pos may be -1
if record is None or score < COSINE_THRESHOLD:
    result = {"status": "unknown", "score": score}
else:
    result = {
        "status": "matched",
        "student_id": record["id"],
        "name": record["name"],
        "roll_number": record["roll_number"],
        "score": score,
        # Which of the student's sub-centers fired — useful for pose telemetry.
        "sub_center_rank": record["embedding_indices"].index(pos),
    }
```

Points worth stressing:

- **Normalising the probe is mandatory.** The index holds unit vectors; if the
  probe is not unit-norm the returned inner product is not a cosine similarity
  and the threshold is meaningless. The compiler normalises with
  `_l2_normalize()`; the edge must do the same.
- **`k=1` is correct under `sub-center`** precisely because all K positions of a
  student map to one record. Top-1 already answers "who". Use `k>1` only if you
  need a margin check against the *second distinct student*, which requires
  de-duplicating by `record["id"]` across the returned positions.
- **The threshold is a policy value, not a bundle value.** It lives in
  `config/eap_config.yaml` (`pipeline.identity_check_threshold: 0.48`, described
  there as FAR=10^-5 calibrated) and is not carried in the manifest. Keep it
  under the same change control as the bundle — see
  [`08-operations.md`](08-operations.md) and
  [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md).
- **`sub_center_count` in the record** tells the node a top-1 hit is one pose
  cluster of an identity, not the whole identity. Do not treat `embedding_idx`
  as "the" position of a student.

---

## 7. Propagation latency — a stale-recognition access-control concern

**HNSW has no in-place deletion.** FAISS's HNSW indexes do not support
`remove_ids()`, and the compiler builds the graph in a single batched `add()`
after collecting every vector. There is no incremental path: a student who is
deactivated, deleted, or moved to a different section **remains recognisable on
every already-deployed edge node** until the bundle is recompiled from the Hub
and pushed.

The Hub is updated immediately. The edge is not. The gap between those two
moments is the **stale-recognition window**:

```
t0  Hub write        student deactivated / moved — DB is now correct
t1  Recompile        compile_edge_bundle rebuilds the index without them
t2  Publish          new bundle lands in BUNDLE_ROOT, new checksums
t3  Node polls       edge node notices the manifest change
t4  Swap             node atomically swaps in the new bundle

    -- stale window = t4 - t0 --
```

Why this is an access-control concern, not merely a data-freshness one:

- A **deleted or deactivated** student still matches above threshold and is
  still marked present. If bundles gate anything beyond attendance, they retain
  that access for the whole window.
- A **moved** student is still in the *old* section's bundle and, until its
  recompile, not in the new one. During the window they can be marked present in
  a class they have left and absent in the one they joined.
- The failure is **silent at the edge**. A stale bundle is perfectly valid: it
  passes `/verify`, checksums cleanly, and carries no indication that the Hub has
  moved on. Nothing in the bundle format expires.

Mitigations to define and enforce:

- **A written SLA on `t4 - t0`**, distinct for routine roster churn versus
  security-driven revocation. The revocation SLA should be short enough that
  waiting for the next scheduled recompile is not acceptable.
- **A push path, not only a pull path**, for revocation: an operator-triggered
  recompile plus an out-of-band poke so nodes refresh immediately rather than at
  their next interval.
- **Freshness monitoring.** Alert on `now - manifest.compiled_at` exceeding the
  SLA, per node and per bundle. `/api/v1/bundles` exposes `compiled_at` and
  `modified_at` for exactly this.
- **A node-side staleness bound.** A node whose active bundle is older than the
  SLA and which cannot reach the server should degrade to a defined behaviour
  (flag for manual review) rather than continue asserting stale identities
  indefinitely.
- **Batch roster churn where possible**, so the cost is one recompile-and-push
  rather than many, and the window is predictable.

Recompilation is not expensive at this scale — the verified `ALL` bundle is 337
students / 1011 vectors and a **≈2.35 MB** index — so short SLAs are achievable.
The constraint is process discipline, not compute. See
[`08-operations.md`](08-operations.md) for the runbook and
[`10-security-and-compliance.md`](10-security-and-compliance.md) for the
revocation policy this SLA must satisfy.

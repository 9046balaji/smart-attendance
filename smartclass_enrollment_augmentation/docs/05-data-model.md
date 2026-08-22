# 05 — Data Model, ORM and Student Lifecycle

The **Hub** is a PostgreSQL 16 database with the `pgvector` extension. It is the single
source of truth for SmartClass EAP: every accepted face-variant embedding produced by the
enrollment pipeline ([`02-enrollment-pipeline.md`](02-enrollment-pipeline.md)) is written
here, and every deployable edge bundle ([`07-edge-deployment.md`](07-edge-deployment.md))
is compiled *from* here. Nothing on an edge node is authoritative; the Hub is.

Source of record for this document:

| Concern | File |
|---|---|
| ORM models / DDL | `hub/models.py` |
| All data access + lifecycle | `hub/database_manager.py` |
| Pool slot DAO consumers | `hub/lru_subcenter_pool.py` |
| Outlier retirement | `hub/drift_healer.py` |
| CLI lifecycle modes | `enroll.py` |

Live hub at time of writing: **337 active students**, **5 organization nodes**,
**~45.7 active embedding rows per student**, **0 orphan embeddings**.

---

## 1. Schema overview

```mermaid
erDiagram
    ORGANIZATION_NODE ||--o{ ORGANIZATION_NODE : "parent_id (unused)"
    ORGANIZATION_NODE ||--o{ STUDENT : "section_id"
    STUDENT ||--o{ FACE_EMBEDDING : "student_id (CASCADE)"

    ORGANIZATION_NODE {
        uuid id PK
        enum node_type
        varchar100 name
        uuid parent_id FK "SET NULL, always NULL in prod"
        varchar500 full_path UK "e.g. 3/AIML/A"
        int year_num
        timestamptz created_at
    }
    STUDENT {
        uuid id PK
        varchar50 student_id UK "institution ID"
        varchar200 name
        varchar50 roll_number
        varchar20 dob
        uuid section_id FK "SET NULL"
        bool is_active
        timestamptz created_at
        timestamptz updated_at
    }
    FACE_EMBEDDING {
        uuid id PK
        varchar50 student_id FK "to student.student_id, CASCADE"
        vector512 vector "pgvector, L2-normalised"
        timestamptz session_timestamp
        timestamptz enrollment_ts
        float quality_score
        int variant_count
        varchar64 source_img_hash
        varchar100 model_version
        bool is_active
        int session_version
        varchar16 slot_type
        int slot_index
        int match_count
        timestamptz last_matched_at
        varchar32 deactivation_reason
    }
```

All primary keys are `uuid4` generated client-side by SQLAlchemy
(`default=uuid.uuid4`), never database sequences — so IDs are stable across
dump/restore and can be minted before a flush.

---

## 2. `organization_node`

Self-referencing hierarchy node. Declared type ladder: university → year → branch → section.

| Column | Type | Null | Default | Purpose |
|---|---|---|---|---|
| `id` | `UUID` | no | `uuid4()` | Primary key. |
| `node_type` | `node_type_enum` | no | — | One of `university`, `year`, `branch`, `section`. |
| `name` | `VARCHAR(100)` | no | — | Node's own label (e.g. `"A"`). |
| `parent_id` | `UUID` | yes | NULL | FK to `organization_node.id`, `ON DELETE SET NULL`. |
| `full_path` | `VARCHAR(500)` | no | — | Slash-joined path, unique. |
| `year_num` | `INTEGER` | yes | NULL | Numeric year component of the path. |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | Row creation. |

**Keys and indexes**

| Name | Kind | Serves |
|---|---|---|
| PK on `id` | primary key | Referential target for `student.section_id`. |
| `uq_org_node_path` | unique on `full_path` | Makes `_get_or_create_section()` idempotent — the path *is* the identity of a node, which is why no recursive ancestor creation is needed. |
| `ix_org_path_prefix` | btree on `full_path` with `text_pattern_ops` | Subtree scans: `full_path LIKE 'prefix/%'` in `get_students_in_subtree()` and `get_active_embedding_rows_for_target()`. `text_pattern_ops` is what lets a `LIKE 'x/%'` prefix predicate use the index under a non-C collation. |
| FK `parent_id` to `organization_node.id` | self FK, `ON DELETE SET NULL` | Deleting a parent orphans children rather than cascading away a whole faculty. |

### 2.1 Hierarchy — what is declared vs. what exists (honest note)

`full_path` gives O(1) lookup by exact path and an index-backed prefix scan for a subtree,
with no recursive CTE and no tree traversal. That is the design.

**In the live database, only `section`-type nodes exist.** All 5 nodes are sections
(`3/AIML/A` … `3/AIML/E`). Consequently:

- `NodeType.university`, `NodeType.year`, `NodeType.branch` are declared in the enum but
  **never instantiated** — `_get_or_create_section()` creates exactly one node, with
  `node_type=NodeType.section`, and no ancestors.
- `parent_id` is **always NULL**.
- The `children` and `parent` relationships on `OrganizationNode` are therefore **dead
  code paths** in production. They compile and would work, but nothing populates them.

The hierarchy is *flat with structured names*, not a tree. Prefix matching on `full_path`
is what actually delivers "all sections in a branch", so the missing intermediate nodes
cost nothing today. They would matter the moment anything needs to attach data to a
branch or year itself (a branch-level policy, a year-level retention rule).

### 2.2 The `"3"` ambiguity

In the live paths, the first segment `"3"` is the **year of study** (third-year students),
not a calendar year. But `_get_or_create_section()` takes an `int year` argument,
`_parse_section_path()` calls `int(parts[0])`, the column is named `year_num`, and
docstrings throughout `models.py` and `database_manager.py` use `2026/CSE/A` — a
calendar-year example.

This is a real ambiguity, not a cosmetic one. Year-of-study is **not stable over time**:
`3/AIML/A` in one intake year and `3/AIML/A` two years later denote **different people**.
Since `full_path` is the unique key and the only student-to-cohort linkage, a second
cohort would collide on the same node. Either the intake year must enter the path
(`2026/3/AIML/A`) or `year_num` must be repurposed to carry the cohort — see
[`08-operations.md`](08-operations.md) for the migration implication and
[`10-security-and-compliance.md`](10-security-and-compliance.md) for the identity-linkage
consequence.

---

## 3. `student`

| Column | Type | Null | Default | Purpose |
|---|---|---|---|---|
| `id` | `UUID` | no | `uuid4()` | Internal primary key. |
| `student_id` | `VARCHAR(50)` | no | — | **Institution identifier** (e.g. `231FA18001`). Unique + indexed. This, not `id`, is the FK target from `face_embedding` and the key for every external lookup. |
| `name` | `VARCHAR(200)` | no | `""` | Display name. |
| `roll_number` | `VARCHAR(50)` | no | `""` | Roll number; used for `--save-variants` folder naming. |
| `dob` | `VARCHAR(20)` | yes | NULL | Date of birth as a string (no date type). |
| `section_id` | `UUID` | yes | NULL | FK to `organization_node.id`, `ON DELETE SET NULL`, indexed. |
| `is_active` | `BOOLEAN` | — | `True` | Soft-delete flag. Edge compilation filters on it. |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | Enrollment time. |
| `updated_at` | `TIMESTAMPTZ` | no | `now()`, `onupdate now()` | Last mutation. |

**Indexes**

| Name | Serves |
|---|---|
| unique index on `student_id` | Every `get_student`, `move_student_to_section`, `deactivate_student`, and the FK from `face_embedding`. |
| index on `section_id` | `get_students_in_subtree()` — `section_id IN (node_ids) AND is_active` after the path prefix scan. |

**The `embeddings` relationship carries `cascade="all, delete", passive_deletes=True`.**
This is load-bearing; see §7.5.

---

## 4. `face_embedding`

One row **per accepted augmented variant** — the Hub deliberately does not centroid-merge
(contrast `pipeline/embedding_aggregator.py`; see
[`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md)).

| Column | Type | Null | Default | Purpose |
|---|---|---|---|---|
| `id` | `UUID` | no | `uuid4()` | Primary key. Travels with the vector out of `get_active_embedding_rows_for_target()` so consumers retire exactly the row they analysed. |
| `student_id` | `VARCHAR(50)` | no | — | FK to `student.student_id`, `ON DELETE CASCADE`, indexed. |
| `vector` | `vector(512)` (pgvector) | no | — | L2-normalised float32 ArcFace embedding. Falls back to `TEXT` when `pgvector` is not importable — **dev only**. |
| `session_timestamp` | `TIMESTAMPTZ` | no | — | When the source photo was taken. |
| `enrollment_ts` | `TIMESTAMPTZ` | no | `now()` | When the row was written. |
| `quality_score` | `FLOAT` | — | `0.0` | Mean cosine quality for the session. |
| `variant_count` | `INTEGER` | — | `0` | Total variants attempted (accepted + rejected). |
| `source_img_hash` | `VARCHAR(64)` | yes | NULL | SHA-256 of the source image, for dedup. |
| `model_version` | `VARCHAR(100)` | — | `"w600k_mbf.onnx"` | ONNX model that produced the vector. **Embedding spaces are model-specific — never mix versions in one FAISS index.** |
| `is_active` | `BOOLEAN` | — | `True` (indexed) | Whether the row is eligible for edge compilation. |
| `session_version` | `INTEGER` | — | `1` | Temporal session (§5). |
| `slot_type` | `VARCHAR(16)` | no | `'dynamic'` | `'anchor'` or `'dynamic'` (LRU pool). |
| `slot_index` | `INTEGER` | yes | NULL | Slot 0 = locked anchor; 1..`max_dynamic_slots` = adaptive. |
| `match_count` | `INTEGER` | no | `0` | Increments on verified classroom recognition; drives LRU eviction ranking. |
| `last_matched_at` | `TIMESTAMPTZ` | yes | NULL | Recency half of the LRU score. |
| `deactivation_reason` | `VARCHAR(32)` | yes | NULL | Why the row was retired; NULL while active (§7). |

**Indexes**

| Name | Columns | Serves |
|---|---|---|
| `ix_face_embedding_student_id` | `student_id` | FK enforcement and per-student fetches. |
| `ix_face_embedding_is_active` | `is_active` | Broad active/inactive filtering and audit counts. |
| `ix_fe_student_active` | `(student_id, is_active)` | `get_active_embeddings()`, `get_active_embeddings_for_student()`, `deactivate_student()` — the hottest shape. |
| `ix_fe_session_lookup` | `(student_id, session_version, is_active)` | `add_face_embeddings(supersede_existing=True)` and `deactivate_old_session()` — both filter on all three. |
| `ix_fe_pool_slot` | `(student_id, slot_type, is_active)` | LRU pool reads and `deactivate_pool_slot()` (which additionally asserts `slot_type != 'anchor'`). |

**FK behaviour.** At the database level `face_embedding_student_id_fkey` is verified to
have `confdeltype = 'c'` — `ON DELETE CASCADE`. Deleting a student removes its embeddings
in the database, not in Python. That fact is exactly what `passive_deletes=True` exists to
defer to.

---

## 5. Temporal versioning

```mermaid
flowchart LR
    subgraph V1["session_version = 1, January"]
        A1["~45 rows<br/>is_active = true"]
    end
    subgraph V2["session_version = 2, July"]
        A2["~45 rows<br/>is_active = true"]
    end
    V1 --> IDX["Both sessions enter<br/>the same FAISS bundle"]
    V2 --> IDX
    IDX --> BOTH["Old and new appearance<br/>both recognisable"]

    RE["Re-run enrollment<br/>at session_version = 1"] -.->|"supersede_existing"| SUP["v1 rows -> is_active false<br/>reason = superseded"]
    SUP -.->|"v2 untouched"| V2

    style BOTH fill:#d4edda,stroke:#155724
```

Supersession is scoped **to the same `session_version`**. Re-running an initial enrollment replaces
that session; it never disturbs a later six-month update.

`session_version` numbers enrollment sessions for one student: `1` = initial enrollment,
`2` = six-month face update, `3` = following-year update, and so on.

**Old sessions stay `is_active=True`.** `add_face_embeddings()` never auto-retires another
session. The edge compiler includes *all* active rows, so the FAISS index simultaneously
covers the student's old and new appearance:

- old-look face (enrollment photo) — still matched via v1 vectors,
- new-look face (six months later) — matched via v2 vectors,
- identity drift over a four-year degree is absorbed without a recognition gap.

Retiring a session is an explicit, separate act: `deactivate_old_session(student_id,
session_version)`. Use it only for a genuinely bad session (a poor-quality intake batch),
never as routine hygiene.

**Interaction with re-enrollment.** Re-enrolling a student is *not* the same as adding a
session. Passing `--session-version 2` adds a session; re-running enrollment at the
*same* `--session-version` replaces it (§6). The operator's choice of that flag is the
only thing distinguishing "the student looks different now" from "the previous run of
this same session was wrong".

---

## 6. Idempotency and supersession

```mermaid
flowchart TD
    RUN["enroll.py run N"] --> SUP{"supersede_existing<br/>default true"}
    SUP -->|true| DEACT["UPDATE ... is_active=false,<br/>deactivation_reason='superseded'<br/>WHERE same session_version"]
    SUP -->|false| NOOP["append only"]
    DEACT --> INS["INSERT ~45 fresh rows"]
    NOOP --> INS
    INS --> RESULT["45.7 active rows/student"]
    NOOP -.->|"what happened before"| BLOAT["396.7 active rows/student<br/>133,698 stale rows"]

    style RESULT fill:#d4edda,stroke:#155724
    style BLOAT fill:#f8d7da,stroke:#721c24
```

`add_face_embeddings(..., supersede_existing=True)` — the default — first runs:

```sql
UPDATE face_embedding
   SET is_active = FALSE, deactivation_reason = 'superseded'
 WHERE student_id = :sid AND session_version = :ver AND is_active = TRUE
```

then inserts the new rows. **Only the same `session_version` is touched**; other sessions
are untouched, so temporal versioning survives. Set `supersede_existing=False` only to
deliberately accumulate within one session.

This closed a real accumulation bug. Before idempotency, each enrollment run appended a
full variant set: the hub held **396.7 active rows per student** where ~45 is correct —
**133,698 stale rows** across the cohort, and with `aggregation_mode="all"` that bloat
would have been compiled straight into the edge index. After the fix: **45.7 active rows
per student**, everything else correctly inactive.

---

## 7. Deactivation reasons and row lifecycle

`deactivation_reason` is stamped on **every** retirement path:

| Value | Written by | Meaning |
|---|---|---|
| `student_deactivated` | `deactivate_student()` | Retired because the *student* was soft-deleted. |
| `superseded` | `add_face_embeddings()` | Replaced by a newer run of the same session. |
| `drift_healed` | `deactivate_embeddings_by_id()` (called by `hub/drift_healer.py`) | DBSCAN identified the row as an outlier off the identity manifold. |
| `slot_evicted` | `deactivate_pool_slot()` | Dynamic LRU pool slot evicted. |

```mermaid
flowchart TD
    N["new row inserted<br/>is_active=TRUE<br/>reason=NULL"] --> A{active}
    A -->|"re-enrol, same session_version"| S["is_active=FALSE<br/>'superseded'"]
    A -->|"drift healer: DBSCAN label = -1"| D["is_active=FALSE<br/>'drift_healed'"]
    A -->|"LRU eviction, slot_index != 0"| E["is_active=FALSE<br/>'slot_evicted'"]
    A -->|"deactivate_student"| P["is_active=FALSE<br/>'student_deactivated'"]
    A -->|"deactivate_old_session"| O["is_active=FALSE<br/>reason left NULL"]
    P -->|"reactivate_student --reactivate-embeddings"| A
    S -.->|never restored| S
    D -.->|never restored| D
    E -.->|never restored| E
```

**Why the distinction is load-bearing.** Reactivating a student must restore only what
*that student's own deactivation* removed. Rows retired for unrelated reasons encode
decisions that reactivation has no mandate to reverse — a superseded row is stale data, a
`drift_healed` row was judged not to be this person's face. Without the reason column
there is no way to tell them apart, and there was no way: see §7.5.

One gap worth noting: `deactivate_old_session()` flips `is_active` **without** stamping a
reason, so rows it retires carry `deactivation_reason = NULL`. They are not restored by
`reactivate_student` (which requires the reason to equal `student_deactivated`), so the
behaviour is safe — but the column is not universally populated, and audit queries that
group by reason will show a NULL bucket.

### 7.5 Fixed bugs that shape the model

**Hard delete — `NotNullViolation`.** `hard_delete_student()` always failed with
`null value in column "student_id"`. The `Student.embeddings` relationship lacked
`passive_deletes`, so SQLAlchemy's default de-association ran *before* the DELETE and
issued `UPDATE face_embedding SET student_id = NULL` — rejected by the NOT NULL
constraint. No student could ever be hard-deleted. Fixed by declaring
`cascade="all, delete", passive_deletes=True`, which defers removal to the database's
`ON DELETE CASCADE`. Verified: **0 orphan embeddings** afterwards.

**Reactivate — mass resurrection.** `reactivate_student()` ran an unfiltered
`UPDATE ... SET is_active = TRUE WHERE student_id = ...`, resurrecting every row ever
deactivated. Measured on student `231FA18001`: deactivation retired **47** rows;
reactivation restored **995** — 948 stale duplicates *plus rows the drift healer had
deliberately removed as outliers*, silently undoing drift healing and pushing discarded
vectors back into the next edge bundle. After scoping the predicate to
`deactivation_reason = 'student_deactivated'`: **47 out, 47 back**.

**Duplicate accumulation.** See §6.

---

## 8. Student lifecycle

```mermaid
stateDiagram-v2
    [*] --> Enrolled : enroll_student / --mode full|incremental
    Enrolled --> Enrolled : --mode update_student (supersedes same session)
    Enrolled --> Enrolled : --session-version 2 (new session, v1 stays active)
    Enrolled --> Moved : --mode move_student --move-to PATH
    Moved --> Enrolled : section_id updated, embeddings retained
    Enrolled --> Deactivated : --mode delete_student (soft)
    Moved --> Deactivated : --mode delete_student (soft)
    Deactivated --> Enrolled : --mode reactivate_student [--reactivate-embeddings]
    Enrolled --> HardDeleted : --mode delete_student --hard-delete
    Deactivated --> HardDeleted : --mode delete_student --hard-delete
    HardDeleted --> [*] : rows gone via FK CASCADE
```

### 8.1 Operations reference

| Operation | CLI invocation | DB effect | Edge consequence |
|---|---|---|---|
| `upsert_student_hierarchy(year, branch, section, student_data)` | implicit in every enrollment mode | Get-or-creates the section `OrganizationNode` by `full_path`; inserts or updates the `Student` (name, roll_number, dob, section_id). Safe to call repeatedly. | New section path becomes a compilable target. |
| `enroll_student(...)` | `--mode full` / `--mode incremental` | Calls `upsert_student_hierarchy()` then `add_face_embeddings()` at the given `session_version`. | Rows enter the next compile. |
| `add_face_embeddings(..., supersede_existing=True)` | `--mode update_student --student-id ID [--session-version N]` | Retires active rows at the same `session_version` as `superseded`, then inserts the new set. | Replaces that session in the next bundle. |
| `move_student_to_section(student_id, target_path)` | `--mode move_student --student-id ID --move-to 3/AIML/B` | Repoints `section_id` to the get-or-created target node and sets `is_active=True`. **Embeddings untouched.** | Impacts **two** targets — old and new path — and `enroll.py` records both in `impacted_targets` for auto-recompile. |
| `deactivate_student(student_id, deactivate_embeddings=True)` | `--mode delete_student` (add `--keep-embeddings-active` to skip embeddings) | `student.is_active=False`; all active embeddings become `is_active=False, deactivation_reason='student_deactivated'`. Returns `embeddings_deactivated`. | Student disappears from the *next* bundle only. |
| `reactivate_student(student_id, reactivate_embeddings=False)` | `--mode reactivate_student --student-id ID [--reactivate-embeddings]` | `student.is_active=True`; with the flag, restores **only** rows with `deactivation_reason='student_deactivated'`, clearing the reason to NULL. | Recompile of the student's section path. |
| `hard_delete_student(student_id)` | `--mode delete_student --hard-delete` | `session.delete(student)`; embeddings removed by DB `ON DELETE CASCADE` via `passive_deletes=True`. Returns `False` if not found. | **Irreversible.** No row survives for audit — prefer soft delete for anything reversible. |
| `deactivate_old_session(student_id, session_version)` | library call (no CLI mode) | Retires all active rows at that `session_version`. Rows are **not deleted** — audit trail preserved. Reason left NULL. | That session leaves the next bundle. |
| `get_students_in_subtree(section_path)` | used by compile / drift healing | Prefix-matches `full_path` (`== path OR LIKE 'path/%'`, or all nodes for `"ALL"`), then selects active students in those nodes. | Defines a bundle's membership. |
| `get_active_embedding_rows_for_target(section_path)` | used by `edge/edge_compiler.py` and `hub/drift_healer.py` | One joined query (no N+1): active embeddings of active students under the path. Returns `{student_id: [{id, vector, session_version, timestamp}]}`. | Direct input to FAISS index construction. |
| `deactivate_embeddings_by_id(embedding_ids)` | `python -m hub.drift_healer --target 3/AIML/A --auto-heal` | Row-precise `is_active=False, deactivation_reason='drift_healed'` by primary key. | Outliers leave the next bundle. |

**Ordering guarantee.** `get_active_embedding_rows_for_target()` orders by
`(student_id, session_version, id)`. The `id` tiebreaker makes the ordering **total and
reproducible** — required because the drift healer maps positional cluster indices back
onto those rows, which is only sound under a deterministic order.

Lifecycle modes emit audit events through `utils/audit_logger.py`
(`log_student_moved`, `log_student_deactivated`, `log_student_reactivated`) —
see [`10-security-and-compliance.md`](10-security-and-compliance.md).

### 8.2 LRU sub-center pool DAO

`hub/lru_subcenter_pool.py` keeps a bounded per-student pool: **one locked anchor slot
(index 0, never evicted)** plus up to `max_dynamic_slots` (default **4**) adaptive
appearance slots promoted from verified classroom observations, gated by
`anchor_similarity_min` (default **0.55**).

| DAO method | Effect |
|---|---|
| `get_active_embeddings_for_student(student_id)` | Active rows ordered by `(slot_index, id)`, each as a dict with `id`, `vector`, `slot_type`, `slot_index`, `match_count`, `last_matched_at`, `session_version`. |
| `insert_pool_embedding(student_id, vector, slot_type, slot_index, session_version, model_version)` | Inserts one slot row. Rejects any vector whose shape is not `(512,)`. |
| `deactivate_pool_slot(student_id, slot_index)` | Evicts a dynamic slot, stamping `deactivation_reason='slot_evicted'`. **Refuses `slot_index=0`** and additionally filters `slot_type != 'anchor'` — losing the anchor would destroy the student's identity guarantee. |
| `record_slot_match(student_id, slot_index)` | `match_count += 1`, stamps `last_matched_at`. Unless this is called on every successful recognition, every slot scores zero and eviction degrades to picking an arbitrary row. |

---

## 9. Schema migration: `_ensure_pool_columns()`

```mermaid
flowchart TD
    START["DatabaseManager init"] --> CA["Base.metadata.create_all"]
    CA --> T{"Table exists?"}
    T -->|no| NEW["CREATE TABLE<br/>with every column"]
    T -->|yes| GAP["Table kept as-is<br/>new columns NOT added"]
    GAP --> FIX["_ensure_pool_columns"]
    FIX --> ALT["ALTER TABLE ... ADD COLUMN IF NOT EXISTS<br/>slot_type, slot_index,<br/>match_count, last_matched_at,<br/>deactivation_reason"]
    ALT --> IDXC["CREATE INDEX IF NOT EXISTS<br/>ix_fe_pool_slot"]
    NEW --> READY["Schema current"]
    IDXC --> READY

    style GAP fill:#f8d7da,stroke:#721c24
    style READY fill:#d4edda,stroke:#155724
```

`create_all()` adds missing *tables* but never missing *columns*. Without the explicit backfill, a
hub created before the pool columns existed would keep an outdated `face_embedding` and every pool
query would fail. Failures are logged rather than raised — enrollment and edge compilation do not
depend on these columns.

`DatabaseManager.__init__` calls `Base.metadata.create_all(self._engine)` and then
`_ensure_pool_columns()`. The second call is not redundant:

> `create_all()` adds missing **tables**, but never missing **columns** on a table that
> already exists.

A hub created before the pool columns existed would keep an outdated `face_embedding`
and every pool query would fail. `_ensure_pool_columns()` therefore issues idempotent
DDL — `ADD COLUMN IF NOT EXISTS` for `slot_type`, `slot_index`, `match_count`,
`last_matched_at` and `deactivation_reason`, plus `CREATE INDEX IF NOT EXISTS
ix_fe_pool_slot` (`create_all()` does not add indexes to an existing table either).

Failures are **logged, not raised**: a hub without pool columns is still fully usable for
enrollment and edge compilation, which are the critical paths. This is a lightweight
in-process migration, not a substitute for a real migration tool — see
[`08-operations.md`](08-operations.md).

---

## 10. Edge propagation and the stale-recognition window

FAISS **HNSW indexes have no in-place deletion.** The edge compiler builds
`IndexHNSWFlat` / `IndexHNSWSQ` (`edge/edge_compiler.py`); there is no removal path.
Therefore:

> A delete, a move, or a drift-heal changes the Hub **immediately**, but reaches an edge
> node only after a **full recompile and push** of that node's bundle.

Between the database write and the bundle push, a deactivated or hard-deleted student is
**still recognisable** at every edge node running the old index, and a moved student is
still recognisable in their old section.

This is an **access-control concern**, not merely a freshness one: the window is exactly
the period in which a revoked identity still authenticates. It needs a **defined,
monitored SLA** — a maximum tolerable staleness, an alert when a node's bundle version
lags the Hub, and a forced-recompile path for revocations. `enroll.py` helps by tracking
`impacted_targets` (for a move, **both** the old and the new path) and auto-compiling them
when `--compile-edge` is passed without an explicit `--target`; that automation is the
mechanism, but the SLA itself is an operational commitment. See
[`07-edge-deployment.md`](07-edge-deployment.md),
[`08-operations.md`](08-operations.md) and
[`10-security-and-compliance.md`](10-security-and-compliance.md).

Verified move behaviour: section changed `3/AIML/A → 3/AIML/B`, **all 47 embeddings
retained** — a move is a pointer change, never a re-enrollment.

---

## See also

- [`01-architecture.md`](01-architecture.md) — hub-and-spoke topology and where the DB sits.
- [`02-enrollment-pipeline.md`](02-enrollment-pipeline.md) — how variants become rows here.
- [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md) — vector semantics, aggregation modes, FAISS index types.
- [`07-edge-deployment.md`](07-edge-deployment.md) — bundle compilation and push.
- [`08-operations.md`](08-operations.md) — migrations, drift-healing runs, recompile cadence.
- [`10-security-and-compliance.md`](10-security-and-compliance.md) — audit logging, deletion guarantees, the staleness window.

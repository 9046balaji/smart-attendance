---
title: FAISS Index Management Agent
emoji: 🗃️
colorFrom: indigo
colorTo: purple
sdk: gradio
sdk_version: 5.34.2
app_file: app.py
pinned: false
license: mit
tags:
- faiss
- face-recognition
- attendance
- dpdp-compliance
- encryption
- smolagents
- ml-intern
---

# 🗃️ FAISS Index Management Agent

Manages FAISS vector indices for the Smart Attendance face recognition system (15,000+ students).

## Overview
This agent is responsible for the vector search capabilities of the system. It handles creating, updating, managing, and securing the facial embeddings used for attendance marking.

## Architecture

```
IndexIDMap2(IndexFlatIP) — 512-D cosine similarity
├── Supports add_with_ids (enrollment)
├── Supports remove_ids (DPDP erasure)
└── ~15K students × 1-3 variants = ~30MB

Section Indices: ~60 students each, <1ms search
Encryption: AES-256-GCM, serialize→encrypt→write (no plaintext on disk)
```

## Features

- **Index CRUD**: Create, load, validate, search indices
- **Enrollment**: Add students with face embeddings
- **Section Scoping**: Per-classroom indices (60 students vs 15K)
- **AES-256-GCM Encryption**: Face data never stored in plaintext
- **DPDP Act Compliance**: Right to erasure with audit logging
- **Diagnostics**: Troubleshoot common index errors
- **Redis Pub/Sub**: Notify recognition servers of updates
- **A/B Deployment**: Atomic index swaps via .new files

## Quick Start
1. Create a `.env` file containing `FAISS_ENCRYPTION_KEY` and optionally `REDIS_URL` or `HF_TOKEN`.
2. Install dependencies: `pip install -r requirements.txt`
3. Run the Gradio interface: `python app.py`

## Modes

1. **🤖 Agent Chat**: Talk to the FAISS management agent (needs API key)
2. **🔧 Standalone Tools**: Direct tool execution (no API key needed)

## Configuration
| Environment Variable | Description |
|----------------------|-------------|
| `FAISS_ENCRYPTION_KEY` | 32-byte hex string for AES-256-GCM encryption. |
| `REDIS_URL` | URL for Redis Pub/Sub index swap notifications. |
| `HF_TOKEN` | Hugging Face token for the agent models. |

## API Reference
This module provides a programmatic tool API via `tools.py`:
- `create_index(dim)`: Create a fresh IndexFlatIP with IndexIDMap2.
- `search_index(index_path, query_vector, k)`: Perform k-NN search on encrypted index.
- `enroll_student(index_path, student_id, embedding)`: Add embedding securely.
- `delete_embeddings(index_path, student_id)`: Remove specific embeddings for DPDP compliance.
- `validate_index(index_path)`: Verify structural integrity.

## Troubleshooting
- **Index Corrupted**: Run `validate_index` tool to check for structural inconsistencies. Re-encrypt from backups if needed.
- **Search Not Returning Anything**: Ensure vector dimensions match (typically 512-D) and embeddings are properly normalized before cosine similarity.
- **Decryption Failed**: Check if `FAISS_ENCRYPTION_KEY` changed or wasn't provided.

"""
generate_section_indices.py — Build per-section FAISS indices from a master index.

Creates section-scoped IndexFlatIP files so edge nodes can download only relevant
students for a room.

Usage:
  python generate_section_indices.py
  python generate_section_indices.py --section CSE_Y2_A
"""

import argparse
import hashlib
import json
import logging
import os
from collections import defaultdict

import faiss
import numpy as np


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate per-section FAISS IndexFlatIP files from master FAISS index"
    )
    parser.add_argument(
        "--index-path",
        default="data/faiss_index.bin",
        help="Path to master FAISS index (default: data/faiss_index.bin)",
    )
    parser.add_argument(
        "--map-path",
        default="data/student_map.json",
        help="Path to student map JSON (default: data/student_map.json)",
    )
    parser.add_argument(
        "--output-dir",
        default="data/sections",
        help="Directory for section index outputs (default: data/sections)",
    )
    parser.add_argument(
        "--section",
        default="",
        help="Generate only one section key, e.g. CSE_Y2_A",
    )
    return parser.parse_args()


def load_inputs(index_path, map_path):
    if not os.path.exists(index_path):
        raise FileNotFoundError(f"Master index not found: {index_path}")
    if not os.path.exists(map_path):
        raise FileNotFoundError(f"Student map not found: {map_path}")

    logger.info("Loading master FAISS index: %s", index_path)
    index = faiss.read_index(index_path)

    logger.info("Loading student map: %s", map_path)
    with open(map_path, "r", encoding="utf-8") as f:
        student_map = json.load(f)

    if not isinstance(student_map, list):
        raise ValueError("student_map.json must be a JSON list")

    if index.ntotal != len(student_map):
        raise ValueError(
            f"Index/student_map size mismatch: index.ntotal={index.ntotal}, map={len(student_map)}"
        )

    return index, student_map


def section_keys_for_record(record):
    department = record.get("department")
    year = record.get("year")
    section = record.get("section")

    # Support both single section (string) and multi-section (list/tuple/set)
    if isinstance(section, (list, tuple, set)):
        section_values = list(section)
    else:
        section_values = [section]

    keys = []
    for sec in section_values:
        if department in (None, "") or year in (None, "") or sec in (None, ""):
            continue
        keys.append(f"{department}_Y{year}_{sec}")
    return keys


def build_section_groups(student_map):
    grouped = defaultdict(list)
    grouped_records = defaultdict(list)

    for idx, record in enumerate(student_map):
        keys = section_keys_for_record(record)
        for key in keys:
            grouped[key].append(idx)
            grouped_records[key].append(record)

    return grouped, grouped_records


def contiguous_ranges(sorted_indices):
    if not sorted_indices:
        return []

    ranges = []
    start = sorted_indices[0]
    prev = start

    for i in sorted_indices[1:]:
        if i == prev + 1:
            prev = i
            continue
        ranges.append((start, prev - start + 1))
        start = i
        prev = i

    ranges.append((start, prev - start + 1))
    return ranges


def reconstruct_rows(index, indices):
    if not indices:
        return np.zeros((0, index.d), dtype=np.float32)

    ordered = sorted(indices)
    ranges = contiguous_ranges(ordered)
    chunks = []

    for start, count in ranges:
        chunk = index.reconstruct_n(start, count)
        chunks.append(np.asarray(chunk, dtype=np.float32))

    all_rows = np.vstack(chunks)

    # Map reconstructed rows back to the original requested order
    pos_by_idx = {idx: pos for pos, idx in enumerate(ordered)}
    ordered_positions = [pos_by_idx[i] for i in indices]
    return all_rows[ordered_positions]


def write_section_outputs(section_key, vectors, records, output_dir):
    os.makedirs(output_dir, exist_ok=True)

    index_path = os.path.join(output_dir, f"{section_key}.faiss")
    map_path = os.path.join(output_dir, f"{section_key}_map.json")
    checksum_path = os.path.join(output_dir, f"{section_key}.sha256")

    section_index = faiss.IndexFlatIP(vectors.shape[1])
    if vectors.shape[0] > 0:
        vectors = vectors.astype(np.float32, copy=True)
        faiss.normalize_L2(vectors)
        section_index.add(vectors)

    tmp_index = index_path + ".tmp"
    tmp_map = map_path + ".tmp"
    tmp_checksum = checksum_path + ".tmp"

    faiss.write_index(section_index, tmp_index)
    os.replace(tmp_index, index_path)

    with open(tmp_map, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)
    os.replace(tmp_map, map_path)

    with open(index_path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()

    with open(tmp_checksum, "w", encoding="utf-8") as f:
        f.write(digest)
    os.replace(tmp_checksum, checksum_path)

    return index_path, map_path, checksum_path


def main():
    args = parse_args()

    index, student_map = load_inputs(args.index_path, args.map_path)
    logger.info("Master index loaded: ntotal=%d, dim=%d", index.ntotal, index.d)

    grouped_indices, grouped_records = build_section_groups(student_map)
    if not grouped_indices:
        logger.warning("No valid section groups found in student_map.json")
        return

    section_keys = sorted(grouped_indices.keys())

    if args.section:
        if args.section not in grouped_indices:
            raise ValueError(f"Section not found: {args.section}")
        section_keys = [args.section]

    logger.info("Generating %d section index file(s)", len(section_keys))

    print("section_key | num_students | index_path | map_path | checksum_path")
    print("-" * 100)

    for section_key in section_keys:
        indices = grouped_indices[section_key]
        records = grouped_records[section_key]

        vectors = reconstruct_rows(index, indices)
        index_path, map_path, checksum_path = write_section_outputs(
            section_key=section_key,
            vectors=vectors,
            records=records,
            output_dir=args.output_dir,
        )

        print(
            f"{section_key} | {len(records)} | {index_path} | {map_path} | {checksum_path}"
        )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
SmartClass EAP — Standalone Pipeline & Model Latency Benchmark Suite

Usage:
    python benchmark_pipeline.py --quick
    python benchmark_pipeline.py --iterations 20 --output ./benchmark_results/
"""

import argparse
import json
import logging
import os
import sys
import time

import numpy as np

# Restrict thread pools for single-threaded baseline benchmark
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.config_loader import load_config
from pipeline.pipeline_profiler import PipelineProfiler

logger = logging.getLogger(__name__)


def benchmark_faiss(num_vectors: int, dim: int = 512, num_queries: int = 100) -> dict:
    """Benchmark FAISS IndexFlatIP vs IndexHNSWFlat query latency."""
    import faiss

    # Synthetic normalized embeddings
    vectors = np.random.randn(num_vectors, dim).astype(np.float32)
    faiss.normalize_L2(vectors)

    queries = np.random.randn(num_queries, dim).astype(np.float32)
    faiss.normalize_L2(queries)

    # 1. IndexFlatIP (Brute Force)
    flat_index = faiss.IndexFlatIP(dim)
    flat_index.add(vectors)

    t0 = time.perf_counter()
    _scores, _ids = flat_index.search(queries, k=1)
    flat_time_ms = (time.perf_counter() - t0) * 1000.0 / num_queries

    # 2. IndexHNSWFlat (Graph ANN)
    hnsw_index = faiss.IndexHNSWFlat(dim, 32, faiss.METRIC_INNER_PRODUCT)
    hnsw_index.hnsw.efConstruction = 200
    hnsw_index.hnsw.efSearch = 64
    hnsw_index.add(vectors)

    t0 = time.perf_counter()
    _scores_h, _ids_h = hnsw_index.search(queries, k=1)
    hnsw_time_ms = (time.perf_counter() - t0) * 1000.0 / num_queries

    return {
        "num_vectors": num_vectors,
        "flat_ip_latency_ms_per_query": round(flat_time_ms, 4),
        "hnsw_latency_ms_per_query": round(hnsw_time_ms, 4),
        "speedup_factor": round(flat_time_ms / max(hnsw_time_ms, 1e-6), 2),
    }


def benchmark_models(config: dict, iterations: int = 10) -> dict:
    """Benchmark individual neural model inference latencies."""
    results = {}
    profiler = PipelineProfiler(enabled=True)
    use_gpu = config["pipeline"].get("use_gpu", False)

    # 1. SCRFD Face Preprocessor
    try:
        from pipeline.preprocessor import FacePreprocessor

        detector = FacePreprocessor(
            detector_model_path=config["models"]["detector"],
            use_gpu=use_gpu,
            detector_mode=config.get("detector", {}).get("mode", "scrfd"),
        )
        dummy_img = np.zeros((640, 640, 3), dtype=np.uint8)

        # Warmup
        for _ in range(2):
            try:
                detector.preprocess(dummy_img)
            except Exception:
                pass

        for _ in range(iterations):
            t0 = time.perf_counter()
            try:
                detector.preprocess(dummy_img)
            except Exception:
                pass
            profiler.record_model("SCRFD_Detector_2.5G", (time.perf_counter() - t0) * 1000.0)
    except Exception as e:
        logger.warning("Failed to benchmark SCRFD detector: %s", e)

    # 2. Identity Validator (MobileFaceNet)
    try:
        from pipeline.identity_validator import IdentityValidator

        validator = IdentityValidator(
            recognizer_model_path=config["models"]["recognizer"],
            threshold=0.48,
            use_gpu=use_gpu,
            backend_name="mobilefacenet",
        )
        dummy_crop = np.zeros((112, 112, 3), dtype=np.uint8)

        for _ in range(iterations):
            t0 = time.perf_counter()
            validator.get_embedding(dummy_crop)
            profiler.record_model("MobileFaceNet_Embedding", (time.perf_counter() - t0) * 1000.0)

        # Batch forward pass (40 crops)
        dummy_batch = [dummy_crop] * 40
        for _ in range(iterations):
            t0 = time.perf_counter()
            validator.get_embeddings_batch(dummy_batch)
            profiler.record_model("MobileFaceNet_Batch40", (time.perf_counter() - t0) * 1000.0)

    except Exception as e:
        logger.warning("Failed to benchmark MobileFaceNet: %s", e)

    results["model_stats"] = profiler.get_model_stats()
    return results


def run_benchmark(iterations: int, output_dir: str) -> None:
    """Run full latency benchmark suite."""
    print("=" * 70)
    print(" SmartClass EAP — Pipeline & Model Benchmark Suite")
    print("=" * 70)

    os.makedirs(output_dir, exist_ok=True)
    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "eap_config.yaml")
    config = load_config(config_path)

    # FAISS Search Benchmarks
    print("\n[1/2] Benchmarking FAISS Vector Search Latency...")
    section_faiss = benchmark_faiss(num_vectors=150, num_queries=200)  # 50 students x 3 sub-centers
    global_faiss = benchmark_faiss(num_vectors=15000, num_queries=200)  # 5000 students x 3 sub-centers

    print(f"  - Section Bundle (150 vectors):  Flat={section_faiss['flat_ip_latency_ms_per_query']} ms | HNSW={section_faiss['hnsw_latency_ms_per_query']} ms")
    print(f"  - Global Bundle (15,000 vectors): Flat={global_faiss['flat_ip_latency_ms_per_query']} ms | HNSW={global_faiss['hnsw_latency_ms_per_query']} ms (Speedup: {global_faiss['speedup_factor']}x)")

    # Model Inferences Benchmarks
    print(f"\n[2/2] Benchmarking Biometric Model Inferences ({iterations} iterations)...")
    model_results = benchmark_models(config, iterations=iterations)

    summary = {
        "benchmark_timestamp": time.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "faiss_benchmarks": {
            "section_bundle_150_vectors": section_faiss,
            "global_bundle_15000_vectors": global_faiss,
        },
        "model_benchmarks": model_results.get("model_stats", {}),
    }

    # Save JSON Report
    json_path = os.path.join(output_dir, "benchmark_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\n[EAP] Benchmark JSON saved: {json_path}")

    # Generate Markdown Report
    md_path = os.path.join(output_dir, "benchmark_report.md")
    md_lines = [
        "# SmartClass EAP Benchmark Report",
        f"**Generated:** {summary['benchmark_timestamp']}",
        "",
        "## 1. Vector Search Latency (FAISS)",
        "| Bundle Type | Vectors | FlatIP Latency | HNSW Latency | Speedup |",
        "| :--- | :--- | :--- | :--- | :--- |",
        f"| **Section Bundle** | 150 | {section_faiss['flat_ip_latency_ms_per_query']} ms | {section_faiss['hnsw_latency_ms_per_query']} ms | {section_faiss['speedup_factor']}x |",
        f"| **Global Bundle** | 15,000 | {global_faiss['flat_ip_latency_ms_per_query']} ms | {global_faiss['hnsw_latency_ms_per_query']} ms | {global_faiss['speedup_factor']}x |",
        "",
        "## 2. Model Inference Latencies",
        "| Model | Calls | Mean (ms) | Min (ms) | Max (ms) | P95 (ms) |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for model_name, stats in summary["model_benchmarks"].items():
        md_lines.append(
            f"| `{model_name}` | {stats['count']} | {stats['mean_ms']} | {stats['min_ms']} | {stats['max_ms']} | {stats['p95_ms']} |"
        )

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")
    print(f"[EAP] Benchmark Markdown report saved: {md_path}")
    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(description="SmartClass EAP Benchmark Suite")
    parser.add_argument("--quick", action="store_true", help="Run fast 5-iteration benchmark")
    parser.add_argument("--iterations", type=int, default=15, help="Number of benchmark iterations (default: 15)")
    parser.add_argument("--output", default="./logs/benchmark_results/", help="Output directory for reports")
    args = parser.parse_args()

    iters = 3 if args.quick else args.iterations
    run_benchmark(iterations=iters, output_dir=args.output)


if __name__ == "__main__":
    main()

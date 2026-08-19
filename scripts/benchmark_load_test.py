"""
benchmark_load_test.py — SmartClass Load Testing & Latency Benchmarking Suite

Executes high-concurrency performance and latency benchmarks against local running Docker services:
  1. Health & Status endpoints (/health)
  2. Staff Authentication (/auth/token)
  3. Student Portal Authentication (/api/v1/student/login)
  4. Attendance Webhook Event Ingestion (/api/v1/attendance/event)
  5. Edge Metrics Endpoint (http://localhost:9100/metrics)
  6. FAISS Vector Search Latency (smartclass_common.faiss_search)

Usage:
    python scripts/benchmark_load_test.py --concurrency 50 --requests 500
"""

import argparse
import asyncio
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request

# Ensure workspace root is in path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np


class PerformanceStats:
    """Computes statistical metrics (RPS, min, max, p50, p95, p99) from latency samples."""

    def __init__(self, name: str):
        self.name = name
        self.latencies_ms: list[float] = []
        self.errors = 0
        self.start_time = 0.0
        self.end_time = 0.0

    def add_sample(self, latency_ms: float, is_error: bool = False):
        if is_error:
            self.errors += 1
        else:
            self.latencies_ms.append(latency_ms)

    def summary(self) -> dict:
        total_requests = len(self.latencies_ms) + self.errors
        duration = max(self.end_time - self.start_time, 0.001)
        rps = total_requests / duration

        if not self.latencies_ms:
            return {
                "name": self.name,
                "total_requests": total_requests,
                "successful_requests": 0,
                "errors": self.errors,
                "duration_sec": round(duration, 3),
                "rps": round(rps, 2),
                "latencies_ms": {"min": 0, "p50": 0, "p95": 0, "p99": 0, "max": 0, "mean": 0},
            }

        sorted_lat = sorted(self.latencies_ms)
        n = len(sorted_lat)

        def percentile(p: float) -> float:
            idx = int(math.ceil((p / 100.0) * n)) - 1
            return sorted_lat[max(0, min(idx, n - 1))]

        return {
            "name": self.name,
            "total_requests": total_requests,
            "successful_requests": n,
            "errors": self.errors,
            "duration_sec": round(duration, 3),
            "rps": round(rps, 2),
            "latencies_ms": {
                "min": round(sorted_lat[0], 2),
                "p50": round(percentile(50), 2),
                "p95": round(percentile(95), 2),
                "p99": round(percentile(99), 2),
                "max": round(sorted_lat[-1], 2),
                "mean": round(sum(sorted_lat) / n, 2),
            },
        }


def make_http_request(url: str, method: str = "GET", headers: dict = None, data: bytes = None) -> tuple[int, float]:
    """Synchronous HTTP request timer for benchmark threads."""
    headers = headers or {}
    start = time.perf_counter()
    status_code = 500
    try:
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=10) as resp:
            status_code = resp.getcode()
    except urllib.error.HTTPError as e:
        status_code = e.code
    except Exception:
        status_code = 500

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    return status_code, elapsed_ms


async def run_async_benchmark(
    name: str,
    target_func,
    total_requests: int,
    concurrency: int,
) -> PerformanceStats:
    """Executes a benchmark workload concurrently using asyncio workers."""
    stats = PerformanceStats(name)
    stats.start_time = time.perf_counter()

    queue = asyncio.Queue()
    for _ in range(total_requests):
        queue.put_nowait(True)

    async def worker():
        while not queue.empty():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            
            loop = asyncio.get_running_loop()
            status, elapsed_ms = await loop.run_in_executor(None, target_func)
            stats.add_sample(elapsed_ms, is_error=(status < 200 or status >= 400))
            queue.task_done()

    workers = [asyncio.create_task(worker()) for _ in range(concurrency)]
    await asyncio.gather(*workers)
    stats.end_time = time.perf_counter()
    return stats


def test_health():
    return make_http_request("http://localhost:8000/health")


def test_staff_login():
    data = urllib.parse.urlencode({"username": "admin", "password": "admin123"}).encode("utf-8")
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    return make_http_request("http://localhost:8000/auth/token", method="POST", headers=headers, data=data)


def test_student_login():
    data = json.dumps({"student_id": "211FA04001", "password": "Student@2025"}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    return make_http_request("http://localhost:8000/api/v1/student/login", method="POST", headers=headers, data=data)


def test_edge_metrics():
    return make_http_request("http://localhost:9100/metrics")


def test_faiss_vector_search(num_vectors: int = 1000, num_queries: int = 100) -> dict:
    """Benchmarks local FAISS 512-d inner-product vector cosine similarity search."""
    import faiss

    print(f"\n[FAISS Benchmark] Initializing index with {num_vectors} 512-d embeddings...")
    index = faiss.IndexFlatIP(512)

    # Generate synthetic 512-d face embeddings (normalized for cosine similarity)
    np.random.seed(42)
    embeddings = np.random.randn(num_vectors, 512).astype(np.float32)
    faiss.normalize_L2(embeddings)

    build_start = time.perf_counter()
    index.add(embeddings)
    build_time_ms = (time.perf_counter() - build_start) * 1000.0

    # Query latency test
    query_vectors = np.random.randn(num_queries, 512).astype(np.float32)
    faiss.normalize_L2(query_vectors)
    query_latencies = []

    for q in query_vectors:
        q_start = time.perf_counter()
        distances, indices = index.search(q.reshape(1, -1), 5)
        query_latencies.append((time.perf_counter() - q_start) * 1000.0)

    query_latencies.sort()
    p50 = query_latencies[int(0.50 * num_queries)]
    p95 = query_latencies[int(0.95 * num_queries)]
    p99 = query_latencies[int(0.99 * num_queries)]

    return {
        "num_vectors": num_vectors,
        "build_time_ms": round(build_time_ms, 2),
        "queries": num_queries,
        "query_latency_ms": {
            "min": round(query_latencies[0], 3),
            "p50": round(p50, 3),
            "p95": round(p95, 3),
            "p99": round(p99, 3),
            "max": round(query_latencies[-1], 3),
            "mean": round(sum(query_latencies) / num_queries, 3),
        },
    }


async def main():
    parser = argparse.ArgumentParser(description="SmartClass Load Testing & Latency Benchmarking Suite")
    parser.add_argument("--concurrency", type=int, default=20, help="Number of concurrent workers")
    parser.add_argument("--requests", type=int, default=100, help="Total requests per benchmark scenario")
    args = parser.parse_args()

    print("=================================================================")
    print("      SmartClass High-Concurrency Load & Latency Test         ")
    print(f"      Concurrency: {args.concurrency} | Total Requests: {args.requests}")
    print("=================================================================\n")

    results = {}

    # 1. Health API Benchmark (High Concurrency)
    print("[1/5] Benchmarking Health API (/health)...")
    health_stats = await run_async_benchmark("API Health Check", test_health, args.requests, args.concurrency)
    results["health_api"] = health_stats.summary()

    # 2. Staff Authentication Benchmark (Rate Limited Endpoint)
    print("[2/5] Benchmarking Staff Auth (/auth/token)...")
    staff_stats = await run_async_benchmark("Staff OAuth2 Token", test_staff_login, 10, 2)
    results["staff_auth"] = staff_stats.summary()

    # 3. Student Portal Authentication Benchmark (Rate Limited Endpoint)
    print("[3/5] Benchmarking Student Portal Auth (/api/v1/student/login)...")
    student_stats = await run_async_benchmark("Student Portal Login", test_student_login, 10, 2)
    results["student_auth"] = student_stats.summary()

    # 4. Edge Node Metrics Benchmark (High Concurrency)
    print("[4/5] Benchmarking Edge Metrics Endpoint (http://localhost:9100/metrics)...")
    edge_stats = await run_async_benchmark("Edge Node Metrics", test_edge_metrics, args.requests, args.concurrency)
    results["edge_metrics"] = edge_stats.summary()

    # 5. FAISS Vector Search Benchmark
    print("[5/5] Benchmarking FAISS 512-d Vector Search...")
    faiss_results = test_faiss_vector_search(num_vectors=1000, num_queries=200)
    results["faiss_search"] = faiss_results

    # Print Report Table
    print("\n=================================================================")
    print("                     BENCHMARK SUMMARY REPORT                 ")
    print("=================================================================")
    print(f"{'Benchmark Scenario':<25} | {'RPS':<8} | {'Success':<8} | {'p50 (ms)':<9} | {'p95 (ms)':<9} | {'p99 (ms)':<9}")
    print("-" * 75)

    for key, data in results.items():
        if "latencies_ms" in data:
            name = data["name"]
            rps = data["rps"]
            success = f"{data['successful_requests']}/{data['total_requests']}"
            p50 = data["latencies_ms"]["p50"]
            p95 = data["latencies_ms"]["p95"]
            p99 = data["latencies_ms"]["p99"]
            print(f"{name:<25} | {rps:<8} | {success:<8} | {p50:<9} | {p95:<9} | {p99:<9}")

    print("-" * 75)
    print(f"FAISS 1000 Vector Search  | Mean Latency: {faiss_results['query_latency_ms']['mean']} ms | p95: {faiss_results['query_latency_ms']['p95']} ms")
    print("=================================================================\n")

    # Save to test_output/benchmark_report.json
    os.makedirs("test_output", exist_ok=True)
    report_path = os.path.join("test_output", "benchmark_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"Saved complete benchmark report to: {report_path}")


if __name__ == "__main__":
    asyncio.run(main())

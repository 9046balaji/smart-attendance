import time
import numpy as np
import sys
import os
import json

# Add project root to sys.path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from smartclass_common.faiss_search import FAISSIndex
from smartclass_common.crypto import encrypt_bytes, decrypt_bytes

def benchmark_faiss():
    print("\n--- FAISS Search Benchmarks ---")
    dim = 512
    index_path = os.path.join(os.path.dirname(__file__), "test.index")
    map_path = os.path.join(os.path.dirname(__file__), "test_map.json")
    # 32 bytes for the key
    encryption_key = b"0" * 32
    
    # Initialize with auto_load=False since index doesn't exist yet
    idx_manager = FAISSIndex(index_path=index_path, map_path=map_path, encryption_key=encryption_key, auto_load=False)
    
    # Generate 1000 vectors
    print(f"Generating 1,000 synthetic {dim}-D embeddings...")
    embeddings = np.random.random((1000, dim)).astype('float32')
    student_ids = [str(i) for i in range(1000)]
    
    # Benchmark Adding
    start = time.time()
    for i in range(1000):
        # FAISSIndex.add_student(student_id, name, embedding)
        idx_manager.add_student(student_ids[i], f"Student {i}", embeddings[i])
    add_time = time.time() - start
    print(f"Add 1,000 students: {add_time:.4f}s ({add_time/1000*1000:.4f}ms per add)")
    
    # Save/Encrypt
    start = time.time()
    idx_manager.save()
    save_time = time.time() - start
    print(f"Save & Encrypt index: {save_time:.4f}s")
    
    # Load/Decrypt
    start = time.time()
    idx_manager.load()
    load_time = time.time() - start
    print(f"Load & Decrypt index: {load_time:.4f}s")
    
    # Benchmark Search
    query = np.random.random((dim,)).astype('float32')
    start = time.time()
    for _ in range(100):
        idx_manager.search(query, k=10)
    search_time = time.time() - start
    print(f"Search 100 times (k=10): {search_time:.4f}s ({search_time/100*1000:.4f}ms per search)")
    
    # Cleanup
    for p in [index_path, map_path, idx_manager._erasure_log_path]:
        if os.path.exists(p):
            os.remove(p)

def benchmark_crypto():
    print("\n--- Crypto Benchmarks ---")
    data = b"This is some sensitive face embedding data" * 100
    key = b"0" * 32
    
    start = time.time()
    for _ in range(1000):
        encrypted = encrypt_bytes(data, key)
    enc_time = time.time() - start
    print(f"Encrypt 1,000 times: {enc_time:.4f}s")
    
    start = time.time()
    for _ in range(1000):
        decrypted = decrypt_bytes(encrypted, key)
    dec_time = time.time() - start
    print(f"Decrypt 1,000 times: {dec_time:.4f}s")

if __name__ == "__main__":
    print("Starting SmartClass Performance Benchmarks...")
    benchmark_faiss()
    benchmark_crypto()
    print("\nBenchmarks complete.")

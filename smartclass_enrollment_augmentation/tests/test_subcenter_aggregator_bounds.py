import sys
import numpy as np
import pytest
import faiss

from pipeline.embedding_aggregator_v2_subcenter import SubCenterEmbeddingAggregator

def test_spherical_kmeans_degenerate():
    """Verify subcenter clustering behaves correctly when input sample count <= K."""
    agg = SubCenterEmbeddingAggregator(embedding_dim=512, k_sub_centers=3)
    
    # 2 input embeddings (less than K=3)
    embs = np.random.randn(2, 512).astype(np.float32)
    embs /= np.linalg.norm(embs, axis=1, keepdims=True)

    sub_centers, labels = agg._apply_spherical_kmeans(embs)
    
    # Expected output subcenters should have shape (3, 512)
    assert sub_centers.shape == (3, 512)
    # Check that labels array corresponds to inputs
    assert labels.shape == (2,)

def test_spherical_kmeans_collinear():
    """Verify spherical K-Means handles highly collinear/identical vectors without collapsing."""
    agg = SubCenterEmbeddingAggregator(embedding_dim=512, k_sub_centers=3)
    
    # Create identical vectors
    vec = np.random.randn(512).astype(np.float32)
    vec /= np.linalg.norm(vec)
    
    embs = np.tile(vec, (10, 1)) # 10 identical vectors

    sub_centers, labels = agg._apply_spherical_kmeans(embs)
    
    assert sub_centers.shape == (3, 512)
    # Ensure vectors are normalized
    norms = np.linalg.norm(sub_centers, axis=1)
    assert np.allclose(norms, 1.0, atol=1e-5)

def test_spherical_kmeans_collapsing_clusters():
    """Verify spherical K-Means handles collapsed/empty clusters during iteration."""
    agg = SubCenterEmbeddingAggregator(embedding_dim=512, k_sub_centers=3)
    
    # Create 4 vectors where 3 are identical, and 1 is slightly different
    vec1 = np.random.randn(512).astype(np.float32)
    vec1 /= np.linalg.norm(vec1)
    
    vec2 = np.random.randn(512).astype(np.float32)
    vec2 /= np.linalg.norm(vec2)
    
    embs = np.vstack([vec1, vec1, vec1, vec2]) # 4 vectors, 3 identical
    
    sub_centers, labels = agg._apply_spherical_kmeans(embs)
    assert sub_centers.shape == (3, 512)
    assert labels.shape == (4,)

"""
SmartClass EAP — Shared Spherical K-Means (single source of truth)

Two independent producers build the FAISS vectors an edge node loads:

  * ``pipeline/embedding_aggregator_v2_subcenter.SubCenterEmbeddingAggregator``
    during enrollment (``enroll.py``), and
  * ``edge/edge_compiler.compile_edge_bundle`` when recompiling a bundle from
    the Hub database.

If each carried its own clustering code they would drift apart and a
recompiled bundle would silently stop matching the enrolled one — the same
student would land on different sub-centers, changing accept/reject decisions
at the door. This module holds the one implementation both call, so a
recompile is bit-for-bit reproducible from the Hub's stored variant rows.

The routine is a *pure* function of ``(embeddings, k, random_state,
max_iter)``: seeded init, max-dot-product assignment, normalized-mean update,
then an angular-dispersion repulsion pass. Given the same rows in the same
order it always returns the same sub-centers.
"""

from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger(__name__)


def _farthest_point_init(embeddings: np.ndarray, k: int) -> np.ndarray:
    """Pick k well-separated starting centroids, independently of row order.

    Seeds from the direction least aligned with the global mean, then
    repeatedly takes the vector whose greatest similarity to any chosen
    centroid is smallest — classic farthest-point (maximin) selection, on the
    sphere.

    Why not the previous ``rng.choice`` init: seeded random selection picks
    *indices*, so the outcome depends on the order rows happen to arrive in.
    The Hub returns embeddings ordered by ``FaceEmbedding.id``, which is a
    uuid4 — effectively random relative to the order enrollment generated the
    variants in. The same student's same vectors therefore clustered
    differently depending on which producer ran, and a database restore that
    reassigned ids would silently change the deployed bundle. Measured on real
    data, a mere permutation moved sub-centers by cosine 0.79-0.99.

    Ties are broken by lowest index, which only matters for exactly-equal
    similarities; for distinct face embeddings that does not occur in practice.

    Args:
        embeddings: Shape (N, D) L2-normalized rows, N > k.
        k: Number of centroids to select.

    Returns:
        Shape (k, D) array of selected starting centroids.
    """
    mean_direction = embeddings.mean(axis=0)
    mean_norm = np.linalg.norm(mean_direction)
    if mean_norm > 1e-10:
        mean_direction = mean_direction / mean_norm

    # First centroid: the most "extreme" pose relative to the cohort mean.
    chosen = [int(np.argmin(embeddings @ mean_direction))]

    # Track, per row, its best similarity to any centroid chosen so far.
    best_sim = embeddings @ embeddings[chosen[0]]
    while len(chosen) < k:
        nxt = int(np.argmin(best_sim))
        chosen.append(nxt)
        best_sim = np.maximum(best_sim, embeddings @ embeddings[nxt])

    return embeddings[chosen].copy()


def _least_covered_row(embeddings: np.ndarray, centroids: np.ndarray) -> np.ndarray:
    """Return the row whose best similarity to any centroid is lowest."""
    best_sim = (embeddings @ centroids.T).max(axis=1)
    return embeddings[int(np.argmin(best_sim))].copy()


def spherical_kmeans(
    embeddings: np.ndarray,
    k: int,
    random_state: int = 42,
    max_iter: int = 20,
) -> tuple[np.ndarray, np.ndarray]:
    """Apply **True** Spherical K-Means clustering to embeddings.

    Assigns clusters by maximum cosine similarity (dot product on unit
    vectors) and updates centroids as normalized means — both steps stay
    on the unit hypersphere throughout iteration.  This matches what
    ``eap_config.yaml`` (``kmeans_algorithm: "spherical"``) promises.

    The old implementation used sklearn's Euclidean Lloyd K-Means and only
    normalized centroids *after* convergence, which distorts angular
    relationships for embeddings with high pose variance.

    Args:
        embeddings: Shape (N, D) array of L2-normalized embeddings.
        k: Number of sub-centers to produce.
        random_state: Seed for centroid initialization. Reproducibility of a
            recompiled bundle depends on this *and* on the input rows being
            supplied in a stable order.
        max_iter: Maximum Lloyd-style iterations before stopping.

    Returns:
        Tuple of (sub_centers, cluster_labels):
            sub_centers: Shape (K, D) sub-center vectors (normalized).
            cluster_labels: Shape (N,) cluster assignment for each
                embedding.

    Note:
        If N <= k, returns all embeddings as sub-centers (degenerate).
    """
    n_samples = embeddings.shape[0]

    # Degenerate case: fewer embeddings than requested sub-centers
    if n_samples <= k:
        logger.warning(
            "Fewer embeddings (%d) than sub-centers (%d); using all as sub-centers",
            n_samples,
            k,
        )
        centroid = embeddings.mean(axis=0)
        norm = np.linalg.norm(centroid)
        centroid = centroid / norm if norm > 1e-10 else centroid
        sub_centers = np.vstack([embeddings, np.tile(centroid, (k - n_samples, 1))])
        cluster_labels = np.arange(n_samples)
        return sub_centers, cluster_labels

    # ── True Spherical K-Means ──────────────────────────────────────────
    # Initialization and every reseed are order-invariant, so the result is a
    # function of the vector *set*. random_state is retained for API
    # compatibility but no longer influences the outcome.
    centroids = _farthest_point_init(embeddings, k)

    labels = np.zeros(n_samples, dtype=np.int32)

    for iteration in range(max_iter):
        # Assignment step: assign each embedding to the nearest centroid
        # by maximum cosine similarity (dot product on unit sphere)
        similarities = np.dot(embeddings, centroids.T)  # (N, K)
        new_labels = np.argmax(similarities, axis=1).astype(np.int32)

        # Check for convergence
        if iteration > 0 and np.array_equal(labels, new_labels):
            logger.debug("Spherical K-Means converged at iteration %d", iteration)
            break
        labels = new_labels

        # Update step: compute mean of assigned embeddings, normalize back
        # onto the unit sphere
        for cluster_idx in range(k):
            mask = labels == cluster_idx
            if np.any(mask):
                cluster_mean = embeddings[mask].mean(axis=0)
                norm = np.linalg.norm(cluster_mean)
                if norm > 1e-10:
                    centroids[cluster_idx] = cluster_mean / norm
                else:
                    # Collapsed cluster: reseed from the row least covered by
                    # the current centroids. Order-invariant, unlike drawing a
                    # random index, so the whole routine stays a function of
                    # the vector *set* rather than its arrival order.
                    centroids[cluster_idx] = _least_covered_row(embeddings, centroids)
                    logger.warning(
                        "Spherical K-Means: cluster %d collapsed "
                        "(near-zero mean); reseeding centroid",
                        cluster_idx,
                    )
            else:
                centroids[cluster_idx] = _least_covered_row(embeddings, centroids)
                logger.warning(
                    "Spherical K-Means: cluster %d is empty; reseeding centroid",
                    cluster_idx,
                )

    # Angular dispersion regularization: prevent sub-center angular collapse
    if k > 1:
        for i in range(k):
            repulsion = np.zeros_like(centroids[i])
            for j in range(k):
                if i != j:
                    dot_sim = float(np.dot(centroids[i], centroids[j]))
                    if dot_sim > 0.75:  # Force angular diversity across yaw/pitch
                        repulsion += (dot_sim - 0.75) * centroids[j]
            centroids[i] = centroids[i] - 0.20 * repulsion
            c_norm = np.linalg.norm(centroids[i])
            if c_norm > 1e-10:
                centroids[i] /= c_norm

    sub_centers = centroids  # L2-normalized with optimal angular dispersion
    return sub_centers, labels

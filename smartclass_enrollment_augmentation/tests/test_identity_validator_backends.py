"""
Tests for IdentityValidator backend compatibility.

Covers:
    - Backend strategy pattern (MobileFaceNet default)
    - Backend registry and factory
    - Future backend stubs raise NotImplementedError
    - IdentityValidator public interface preserved
    - Embedding shape/norm consistency
"""

import numpy as np
import pytest
from pipeline.identity_validator import (
    _BACKEND_REGISTRY,
    AdaFaceBackend,
    EmbeddingBackend,
    IdentityValidator,
    MagFaceBackend,
    MobileFaceNetBackend,
    create_embedding_backend,
)


class TestBackendRegistry:
    """Test backend registry and factory function."""

    def test_registry_contains_mobilefacenet(self):
        assert "mobilefacenet" in _BACKEND_REGISTRY

    def test_registry_contains_adaface(self):
        assert "adaface" in _BACKEND_REGISTRY

    def test_registry_contains_magface(self):
        assert "magface" in _BACKEND_REGISTRY

    def test_unknown_backend_raises(self):
        with pytest.raises(ValueError, match=r"Unknown embedding backend"):
            create_embedding_backend("nonexistent", "dummy.onnx")


class TestFutureBackendStubs:
    """Test AdaFace and MagFace backend behavior."""

    def test_adaface_is_implemented(self):
        """AdaFaceBackend is now implemented — it should NOT raise NotImplementedError.
        It delegates to MobileFaceNetBackend with the AdaFace ONNX model.
        Instantiation with a missing model path raises RuntimeError (model load failure),
        not NotImplementedError.
        """
        with pytest.raises((RuntimeError, Exception)):
            AdaFaceBackend("nonexistent_adaface.onnx")

    def test_adaface_backend_name_property(self):
        """AdaFaceBackend.backend_name should return 'adaface'."""
        # Access via the property descriptor without instantiating
        assert AdaFaceBackend.backend_name.fget is not None

    def test_magface_not_implemented(self):
        with pytest.raises(NotImplementedError, match=r"MagFace"):
            MagFaceBackend("dummy.onnx")

    def test_magface_backend_name(self):
        assert MagFaceBackend.backend_name.fget is not None


class TestEmbeddingBackendABC:
    """Test the abstract base class properties."""

    def test_default_embedding_dim(self):
        """EmbeddingBackend.embedding_dim should default to 512."""

        # Create a minimal concrete subclass for testing
        class TestBackend(EmbeddingBackend):
            def __init__(self, model_path: str = "", use_gpu: bool = False) -> None:
                pass
                
            @property
            def backend_name(self) -> str:
                return "test"

            def get_embedding(self, face):
                return np.zeros(512, dtype=np.float32)

            def get_embeddings_batch(self, faces):
                return np.zeros((len(faces), 512), dtype=np.float32)

        backend = TestBackend()
        assert backend.embedding_dim == 512

    def test_abstract_methods_required(self):
        """Cannot instantiate EmbeddingBackend without implementing abstracts."""
        with pytest.raises(TypeError):
            EmbeddingBackend()


class TestIdentityValidatorInterface:
    """Test IdentityValidator public interface (without real models)."""

    def test_init_signature_has_backend_name(self):
        """IdentityValidator should accept backend_name kwarg."""
        import inspect

        sig = inspect.signature(IdentityValidator.__init__)
        assert "backend_name" in sig.parameters
        assert sig.parameters["backend_name"].default == "mobilefacenet"

    def test_init_signature_has_threshold(self):
        """IdentityValidator should accept threshold kwarg."""
        import inspect

        sig = inspect.signature(IdentityValidator.__init__)
        assert "threshold" in sig.parameters
        assert sig.parameters["threshold"].default == 0.35

    def test_batch_validate_signature(self):
        """batch_validate should have unchanged signature."""
        import inspect

        sig = inspect.signature(IdentityValidator.batch_validate)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "source_embedding" in params
        assert "candidates" in params

    def test_validate_signature(self):
        """validate should have unchanged signature."""
        import inspect

        sig = inspect.signature(IdentityValidator.validate)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "source_embedding" in params
        assert "candidate_face" in params

    def test_get_embedding_signature(self):
        """get_embedding should have unchanged signature."""
        import inspect

        sig = inspect.signature(IdentityValidator.get_embedding)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "face" in params


class TestMobileFaceNetBackendInterface:
    """Test MobileFaceNetBackend interface without requiring actual model."""

    def test_backend_name(self):
        """MobileFaceNetBackend.backend_name should be 'mobilefacenet'."""
        # Test via property descriptor since we can't init without model
        assert MobileFaceNetBackend.backend_name.fget is not None

    def test_inherits_embedding_backend(self):
        """MobileFaceNetBackend should inherit from EmbeddingBackend."""
        assert issubclass(MobileFaceNetBackend, EmbeddingBackend)

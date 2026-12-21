"""Primary runtime remains deterministic unless neural is explicitly selected."""
from unittest import mock

from nspc.core import neural_g2p as nn
from nspc.core import text


def test_neural_refine_defaults_to_false(monkeypatch):
    monkeypatch.delenv("NSPC_ENABLE_NEURAL", raising=False)
    monkeypatch.delenv("NSPC_DISABLE_NEURAL", raising=False)
    assert nn.is_enabled() is False
    monkeypatch.setenv("NSPC_ENABLE_NEURAL", "1")
    assert nn.is_enabled() is True
    monkeypatch.setenv("NSPC_DISABLE_NEURAL", "1")
    assert nn.is_enabled() is False


def test_normal_word_path_never_loads_neural_model_by_default(monkeypatch):
    monkeypatch.delenv("NSPC_ENABLE_NEURAL", raising=False)
    monkeypatch.delenv("NSPC_DISABLE_NEURAL", raising=False)
    with mock.patch.object(nn, "default_model",
                           side_effect=AssertionError("automatic model load")):
        tokens = text.phonemize_word("कालो")
    assert tokens
    assert nn.is_enabled() is False

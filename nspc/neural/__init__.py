"""Explicit, opt-in neural backends for Nepali Speech Phones Kit.

Importing :mod:`nspc` never loads these models or alters the deterministic
runtime. Users must deliberately call a loader below. These preserved models
are separate from, and are not claimed to improve, the primary rule engine.
"""

import os
from typing import Any, Dict


def load_pure_neural(use_c_kernel: bool = True) -> Any:
    """Load the standalone pure-neural ensemble with provided bundled assets.

    Returns an explicit ``PureNeuralG2PModel``/ensemble. No network access or
    third-party ML package is used. On unsupported platforms the pure-Python
    implementation is used instead of an unavailable native C accelerator.
    """
    from nspc.core import pure_neural_g2p as runtime

    path = runtime._DEFAULT_BUNDLE_PATH
    if not os.path.exists(path):
        raise FileNotFoundError("bundled pure-neural model is missing: " + path)
    return runtime.PureNeuralG2PEnsemble(
        runtime.unpack_ensemble_bundle(path), use_c_kernel=use_c_kernel)


def load_rule_neural(use_c_kernel: bool = True) -> Any:
    """Load the preserved rule-prior neural refinement ensemble, explicitly."""
    from nspc.core import neural_g2p as runtime

    path = runtime._DEFAULT_BUNDLE_PATH
    if not os.path.exists(path):
        raise FileNotFoundError("bundled rule-neural model is missing: " + path)
    return runtime.NeuralG2PEnsemble(
        runtime._unpack_bundle_to_cache(path), use_c_kernel=use_c_kernel)


def backend_info() -> Dict[str, Any]:
    """Describe optional backends without changing the default engine."""
    info = {}
    for name, loader in (("pure_neural", load_pure_neural),
                         ("rule_neural", load_rule_neural)):
        model = loader()
        info[name] = {
            "available": model is not None,
            "backend": getattr(model, "backend", None),
            "version": getattr(model, "version", None),
        }
    return info


__all__ = ["load_pure_neural", "load_rule_neural", "backend_info"]

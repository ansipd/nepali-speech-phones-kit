"""Regression for the observed Windows native-library hang."""
import sys
from unittest import mock

import pytest

from nspc.core import neural_g2p as ng
from nspc.core import pure_neural_g2p as png


@pytest.mark.skipif(sys.platform == "linux", reason="foreign-library guard is for non-Linux systems")
def test_non_linux_never_loads_bundled_elf_library():
    with mock.patch.object(ng.ctypes, "CDLL", side_effect=AssertionError("must not load ELF")), \
         mock.patch.object(png.ctypes, "CDLL", side_effect=AssertionError("must not load ELF")):
        assert ng._load_c_kernel() is None
        assert png._load_c_kernel() is None


def test_direct_model_load_is_opt_in_and_assets_are_available():
    # No primary-engine change is required to select the experimental backend.
    model = png.default_pure_neural_model()
    assert model is not None
    assert all(t for t in model.phonemize_word("नमस्ते"))
    assert m_is_int8_model(ng.default_model())


def m_is_int8_model(model):
    return model is not None and model.n_params > 0 and model.is_int8

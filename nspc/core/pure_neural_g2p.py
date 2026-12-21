# -*- coding: utf-8 -*-
"""
nspc/core/pure_neural_g2p.py
=====================================================================
Standalone, zero-rule, zero-lexicon, zero-ML-dependency Pure Neural
End-to-End Devanagari Conformer G2P engine (`NSPC_PN1`).

Takes ONLY a raw Devanagari word and emits canonical NSPC phones
directly from neural logits (4 phonetic heads: schwa, va, nasal, alt).
Supports single models and logit-averaged multi-architecture ensembles
packed in a single UTF-8 ASCII zlib+base64 bundle (`NSPC_PNB1`), with
C11 SIMD acceleration (<0.3 ms/word) and automatic pure-Python fallback.
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import math
import os
import re
import struct
import tempfile
import threading
import zlib
import sys
from typing import Dict, List, Optional, Sequence, Tuple, Union

from . import inventory as _inventory
from . import mixed_script as _mixed_script
from . import pure_neural_align as _pna
from . import pure_neural_subword as _pns

_CORE_DIR = os.path.dirname(os.path.abspath(__file__))
_DATA_DIR = os.path.join(os.path.dirname(_CORE_DIR), "data")
_DEFAULT_BUNDLE_PATH = os.path.join(_DATA_DIR, "pure_neural_g2p_v1.b64")
_DEFAULT_CONTEXT_BUNDLE_PATH = os.path.join(_DATA_DIR, "pure_neural_context_v1.b64")
_KERNEL_SO_PATH = os.path.join(_CORE_DIR, "_pure_neural_kernel.so")

_SQRT_2_OVER_PI = 0.7978845608028654
_LN_EPS = 1e-5


def _load_c_kernel():
    # Bundled `_pure_neural_kernel.so` is Linux ELF. Windows can block
    # inside ctypes.CDLL trying to load the incompatible image, before the
    # OSError fallback can execute. Never call that native API cross-platform.
    if sys.platform != "linux":
        return None
    if not os.path.exists(_KERNEL_SO_PATH):
        return None
    try:
        lib = ctypes.CDLL(_KERNEL_SO_PATH)
        lib.nspc_pn_load.argtypes = [ctypes.c_char_p]
        lib.nspc_pn_load.restype = ctypes.c_void_p
        lib.nspc_pn_free.argtypes = [ctypes.c_void_p]
        lib.nspc_pn_free.restype = None
        lib.nspc_pn_forward.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int32),
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
        ]
        lib.nspc_pn_forward.restype = ctypes.c_int
        return lib
    except OSError:
        return None


_C_LIB = _load_c_kernel()


def pack_ensemble_bundle(shard_paths: Sequence[str], out_b64_path: str) -> int:
    """Pack one or more `NSPC_PN1` INT8 binary shards into a compact ASCII base64 bundle."""
    parts: List[bytes] = [b"NSPC_PNB1", struct.pack("<I", len(shard_paths))]
    for p in shard_paths:
        with open(p, "rb") as rf:
            blob = rf.read()
        parts.append(struct.pack("<I", len(blob)))
        parts.append(blob)
    raw = b"".join(parts)
    comp = zlib.compress(raw, level=9)
    b64 = base64.b64encode(comp).decode("ascii")
    lines = [
        "# NSPC Pure Neural Conformer G2P Ensemble Bundle (NSPC_PNB1)",
        f"# shards={len(shard_paths)} raw_bytes={len(raw)} zlib_bytes={len(comp)}",
    ]
    for i in range(0, len(b64), 100):
        lines.append(b64[i:i + 100])
    with open(out_b64_path, "w", encoding="utf-8", newline="\n") as wf:
        wf.write("\n".join(lines) + "\n")
    return os.path.getsize(out_b64_path)


def unpack_ensemble_bundle(bundle_path: str) -> Tuple[str, ...]:
    with open(bundle_path, "r", encoding="utf-8") as f:
        b64_data = "".join(ln.strip() for ln in f if ln.strip() and not ln.startswith("#"))
    raw = zlib.decompress(base64.b64decode(b64_data))
    if raw[:9] != b"NSPC_PNB1":
        raise ValueError(f"Invalid pure neural bundle magic in {bundle_path!r}")
    (n_shards,) = struct.unpack("<I", raw[9:13])
    pos = 13
    blobs: List[bytes] = []
    for _ in range(n_shards):
        (sz,) = struct.unpack("<I", raw[pos:pos + 4])
        pos += 4
        blobs.append(raw[pos:pos + sz])
        pos += sz
    digest = hashlib.sha256(raw).hexdigest()[:12]
    cache_dir = os.path.join(tempfile.gettempdir(), f"nspc_pure_neural_{digest}")
    os.makedirs(cache_dir, exist_ok=True)
    out_paths: List[str] = []
    for idx, blob in enumerate(blobs, 1):
        p = os.path.join(cache_dir, f"m{idx}.bin")
        if not os.path.exists(p) or os.path.getsize(p) != len(blob):
            tmp_p = f"{p}.{os.getpid()}.tmp"
            with open(tmp_p, "wb") as wf:
                wf.write(blob)
            os.replace(tmp_p, p)
        out_paths.append(p)
    return tuple(out_paths)


def _gelu(x: float) -> float:
    return 0.5 * x * (1.0 + math.tanh(_SQRT_2_OVER_PI * (x + 0.044715 * x * x * x)))


def _ln_rows(X: List[List[float]], g: List[float], b: List[float], D: int) -> List[List[float]]:
    inv_d = 1.0 / D
    out: List[List[float]] = []
    for x in X:
        mu = sum(x) * inv_d
        var = sum((v - mu) * (v - mu) for v in x) * inv_d
        inv_s = 1.0 / math.sqrt(var + _LN_EPS)
        out.append([(x[c] - mu) * inv_s * g[c] + b[c] for c in range(D)])
    return out


def _lin_rows(X: List[List[float]], W: List[float], b: List[float], in_d: int, out_d: int) -> List[List[float]]:
    out: List[List[float]] = []
    for x in X:
        y = list(b)
        for i in range(in_d):
            xi = x[i]
            base = i * out_d
            for o in range(out_d):
                y[o] += xi * W[base + o]
        out.append(y)
    return out


class PureNeuralG2PModel:
    """Loaded `NSPC_PN1` Pure Neural End-to-End Conformer G2P model."""

    def __init__(
        self,
        path: str,
        use_c_kernel: bool = True,
        subword_model: Optional[_pns.UnsupervisedSubwordModel] = None,
    ):
        self.path = path
        self.subword_model = subword_model
        self._c_handle = None
        self._load_header_and_weights(path, load_py_weights=not (use_c_kernel and _C_LIB is not None))
        if use_c_kernel and _C_LIB is not None:
            h = _C_LIB.nspc_pn_load(path.encode("utf-8"))
            if h:
                self._c_handle = h
        if self._c_handle is None and not self._py_loaded:
            self._load_header_and_weights(path, load_py_weights=True)
        self.backend = "c11" if self._c_handle is not None else "python"

    def __del__(self):
        if getattr(self, "_c_handle", None) is not None and _C_LIB is not None:
            try:
                _C_LIB.nspc_pn_free(self._c_handle)
            except Exception:
                pass
            self._c_handle = None

    def _load_header_and_weights(self, path: str, load_py_weights: bool) -> None:
        with open(path, "rb") as f:
            magic = f.read(8)
            if magic == b"NSPC_PN2":
                hdr = struct.unpack("<14I", f.read(56))
                (
                    self.version, self.vocab, self.max_pos, self.f_in,
                    self.D, self.H, self.DFF, self.n_layers,
                    self.k_conv, self.max_rel, is_q_flag, n_tensors,
                    self.bi_buckets, self.tri_buckets,
                ) = hdr
            elif magic == b"NSPC_PN1":
                hdr = struct.unpack("<12I", f.read(48))
                (
                    self.version, self.vocab, self.max_pos, self.f_in,
                    self.D, self.H, self.DFF, self.n_layers,
                    self.k_conv, self.max_rel, is_q_flag, n_tensors,
                ) = hdr
                self.bi_buckets = 0
                self.tri_buckets = 0
            else:
                raise ValueError(f"Bad NSPC_PN1/PN2 magic in {path!r}")
            self.DH = self.D // self.H
            self.pad_conv = self.k_conv // 2
            self.rel_buckets = 2 * self.max_rel + 1
            self.is_int8 = bool(is_q_flag)
            self.n_params = 0
            tensors: List[List[float]] = []
            for _ in range(n_tensors):
                is_q, sz = struct.unpack("<BI", f.read(5))
                self.n_params += sz
                if is_q:
                    (scale,) = struct.unpack("<f", f.read(4))
                    raw = f.read(sz)
                    if load_py_weights:
                        qvals = struct.unpack(f"<{sz}b", raw)
                        tensors.append([v * scale for v in qvals])
                else:
                    raw = f.read(sz * 4)
                    if load_py_weights:
                        tensors.append(list(struct.unpack(f"<{sz}f", raw)))
            self._py_loaded = load_py_weights
            if load_py_weights:
                self._assign_py_tensors(tensors)

    def _assign_py_tensors(self, ts: List[List[float]]) -> None:
        ti = 0
        self.e_char = ts[ti]; ti += 1
        if self.bi_buckets > 0:
            self.e_bi_l = ts[ti]; ti += 1
            self.e_bi_r = ts[ti]; ti += 1
            self.e_tri = ts[ti]; ti += 1
        self.e_pos_s = ts[ti]; ti += 1
        self.e_pos_e = ts[ti]; ti += 1
        self.w_feat = ts[ti]; ti += 1
        self.b_feat = ts[ti]; ti += 1
        self.w_stem = ts[ti]; ti += 1
        self.b_stem = ts[ti]; ti += 1
        self.ln0_g = ts[ti]; ti += 1
        self.ln0_b = ts[ti]; ti += 1
        self.blocks = []
        for _ in range(self.n_layers):
            b = {}
            for k in (
                "ln1_g", "ln1_b", "wq", "bq", "wk", "bk", "wv", "bv", "wo", "bo", "rel_bias",
                "ln2_g", "ln2_b", "w_dw", "b_dw", "w_pw", "b_pw",
                "ln3_g", "ln3_b", "w1", "b1", "w2", "b2",
            ):
                b[k] = ts[ti]; ti += 1
            self.blocks.append(b)
        self.lnf_g = ts[ti]; ti += 1
        self.lnf_b = ts[ti]; ti += 1
        self.w_sw = ts[ti]; ti += 1
        self.b_sw = ts[ti]; ti += 1
        self.w_va = ts[ti]; ti += 1
        self.b_va = ts[ti]; ti += 1
        self.w_nas = ts[ti]; ti += 1
        self.b_nas = ts[ti]; ti += 1
        self.w_alt = ts[ti]; ti += 1
        self.b_alt = ts[ti]; ti += 1

    def forward_logits(
        self, char_ids: List[int], feats: List[List[float]]
    ) -> Tuple[List[List[float]], List[List[float]], List[List[float]], List[List[float]]]:
        L = len(char_ids)
        if feats and len(feats[0]) > self.f_in:
            feats = [row[:self.f_in] for row in feats]
        if self._c_handle is not None:
            c_ids = (ctypes.c_int32 * L)(*char_ids)
            flat_f = [v for row in feats for v in row]
            c_feats = (ctypes.c_float * len(flat_f))(*flat_f)
            o_sw = (ctypes.c_float * (L * _pna.NUM_SCHWA_CLASSES))()
            o_va = (ctypes.c_float * (L * _pna.NUM_VA_CLASSES))()
            o_nas = (ctypes.c_float * (L * _pna.NUM_NASAL_CLASSES))()
            o_alt = (ctypes.c_float * (L * _pna.NUM_ALT_CLASSES))()
            rc = _C_LIB.nspc_pn_forward(
                self._c_handle, L, c_ids, c_feats, o_sw, o_va, o_nas, o_alt
            )
            if rc != 0:
                raise RuntimeError(f"nspc_pn_forward failed with code {rc}")
            sw = [list(o_sw[t * 3:(t + 1) * 3]) for t in range(L)]
            va = [list(o_va[t * 2:(t + 1) * 2]) for t in range(L)]
            nas = [list(o_nas[t * 2:(t + 1) * 2]) for t in range(L)]
            alt = [list(o_alt[t * 5:(t + 1) * 5]) for t in range(L)]
            return sw, va, nas, alt
        return self._forward_py(char_ids, feats)

    def _forward_py(
        self, char_ids: List[int], feats: List[List[float]]
    ) -> Tuple[List[List[float]], List[List[float]], List[List[float]], List[List[float]]]:
        L = len(char_ids)
        D, H, DH, DFF, K, PAD = self.D, self.H, self.DH, self.DFF, self.k_conv, self.pad_conv
        inv_sqrt_dh = 1.0 / math.sqrt(DH)

        X = _lin_rows(feats, self.w_feat, self.b_feat, self.f_in, D)
        for t in range(L):
            cid = char_ids[t] if 0 <= char_ids[t] < self.vocab else 1
            ps = min(t, self.max_pos - 1)
            pe = min(L - 1 - t, self.max_pos - 1)
            ec_off, es_off, ee_off = cid * D, ps * D, pe * D
            xt = X[t]
            if self.bi_buckets > 0:
                c_prev = char_ids[t - 1] if t > 0 else 0
                if not (0 <= c_prev < self.vocab): c_prev = 1
                c_next = char_ids[t + 1] if t + 1 < L else 0
                if not (0 <= c_next < self.vocab): c_next = 1
                bl = ((((c_prev * 131 + cid) * 2654435761) & 0xFFFFFFFF) >> 22) & (self.bi_buckets - 1)
                br = ((((cid * 131 + c_next) * 2654435761) & 0xFFFFFFFF) >> 22) & (self.bi_buckets - 1)
                tr = (((((c_prev * 131 + cid) * 131 + c_next) * 2654435761) & 0xFFFFFFFF) >> 21) & (self.tri_buckets - 1)
                bl_off, br_off, tr_off = bl * D, br * D, tr * D
                for c in range(D):
                    xt[c] += (
                        self.e_char[ec_off + c]
                        + 0.5 * (self.e_bi_l[bl_off + c] + self.e_bi_r[br_off + c] + self.e_tri[tr_off + c])
                        + self.e_pos_s[es_off + c]
                        + self.e_pos_e[ee_off + c]
                    )
            else:
                for c in range(D):
                    xt[c] += self.e_char[ec_off + c] + self.e_pos_s[es_off + c] + self.e_pos_e[ee_off + c]

        # Stem conv
        stem_res = []
        for t in range(L):
            y = list(self.b_stem)
            for k in range(K):
                ti = t + k - PAD
                if 0 <= ti < L:
                    xti = X[ti]
                    koff = k * D * D
                    for i in range(D):
                        xi = xti[i]
                        ioff = koff + i * D
                        for o in range(D):
                            y[o] += xi * self.w_stem[ioff + o]
            stem_res.append([X[t][o] + _gelu(y[o]) for o in range(D)])
        X = _ln_rows(stem_res, self.ln0_g, self.ln0_b, D)

        for b in self.blocks:
            ln1 = _ln_rows(X, b["ln1_g"], b["ln1_b"], D)
            Q = _lin_rows(ln1, b["wq"], b["bq"], D, D)
            Km = _lin_rows(ln1, b["wk"], b["bk"], D, D)
            Vm = _lin_rows(ln1, b["wv"], b["bv"], D, D)
            ctx = [[0.0] * D for _ in range(L)]
            for h in range(H):
                hoff = h * DH
                rb_off = h * self.rel_buckets
                for i in range(L):
                    qi = Q[i][hoff:hoff + DH]
                    scores = []
                    for j in range(L):
                        kj = Km[j][hoff:hoff + DH]
                        s = sum(qi[d] * kj[d] for d in range(DH)) * inv_sqrt_dh
                        rel = max(-self.max_rel, min(self.max_rel, j - i)) + self.max_rel
                        scores.append(s + b["rel_bias"][rb_off + rel])
                    mx = max(scores)
                    exps = [math.exp(s - mx) for s in scores]
                    esum = sum(exps)
                    probs = [e / esum for e in exps]
                    ci = ctx[i]
                    for j in range(L):
                        w = probs[j]
                        vj = Vm[j]
                        for d in range(DH):
                            ci[hoff + d] += w * vj[hoff + d]
            mha = _lin_rows(ctx, b["wo"], b["bo"], D, D)
            X = [[X[t][c] + mha[t][c] for c in range(D)] for t in range(L)]

            ln2 = _ln_rows(X, b["ln2_g"], b["ln2_b"], D)
            dw = []
            for t in range(L):
                dp = list(b["b_dw"])
                for k in range(K):
                    ti = t + k - PAD
                    if 0 <= ti < L:
                        xti = ln2[ti]
                        koff = k * D
                        for c in range(D):
                            dp[c] += xti[c] * b["w_dw"][koff + c]
                dw.append([_gelu(v) for v in dp])
            pw = _lin_rows(dw, b["w_pw"], b["b_pw"], D, D)
            X = [[X[t][c] + pw[t][c] for c in range(D)] for t in range(L)]

            ln3 = _ln_rows(X, b["ln3_g"], b["ln3_b"], D)
            f1 = [[_gelu(v) for v in row] for row in _lin_rows(ln3, b["w1"], b["b1"], D, DFF)]
            f2 = _lin_rows(f1, b["w2"], b["b2"], DFF, D)
            X = [[X[t][c] + f2[t][c] for c in range(D)] for t in range(L)]

        yf = _ln_rows(X, self.lnf_g, self.lnf_b, D)
        sw = _lin_rows(yf, self.w_sw, self.b_sw, D, 3)
        va = _lin_rows(yf, self.w_va, self.b_va, D, 2)
        nas = _lin_rows(yf, self.w_nas, self.b_nas, D, 2)
        alt = _lin_rows(yf, self.w_alt, self.b_alt, D, 5)
        return sw, va, nas, alt

    def phonemize_word(self, word: str) -> List[str]:
        return _phonemize_with_predictor(self, word)

    def phonemize_word_ipa(self, word: str) -> str:
        return _inventory.to_ipa(self.phonemize_word(word))


class PureNeuralG2PEnsemble:
    """Logit-averaged ensemble of `NSPC_PN1` Pure Neural Conformer G2P models."""

    def __init__(
        self,
        paths: Sequence[str],
        weights: Optional[Sequence[float]] = None,
        use_c_kernel: bool = True,
        subword_model: Optional[_pns.UnsupervisedSubwordModel] = None,
    ):
        self.paths = tuple(paths)
        self.subword_model = subword_model
        self.models = [
            PureNeuralG2PModel(p, use_c_kernel=use_c_kernel, subword_model=subword_model)
            for p in self.paths
        ]
        if weights is None:
            w = [1.0 / len(self.models)] * len(self.models)
        else:
            s = float(sum(weights))
            w = [float(x) / s for x in weights]
        self.weights = tuple(w)
        self.f_in = max((m.f_in for m in self.models), default=_pna.NUM_FEATURES)
        self.n_params = sum(m.n_params for m in self.models)
        self.backend = "c11" if all(m.backend == "c11" for m in self.models) else "python"

    def forward_logits(
        self, char_ids: List[int], feats: List[List[float]]
    ) -> Tuple[List[List[float]], List[List[float]], List[List[float]], List[List[float]]]:
        L = len(char_ids)
        a_sw = [[0.0] * 3 for _ in range(L)]
        a_va = [[0.0] * 2 for _ in range(L)]
        a_nas = [[0.0] * 2 for _ in range(L)]
        a_alt = [[0.0] * 5 for _ in range(L)]
        for w, m in zip(self.weights, self.models):
            sw, va, nas, alt = m.forward_logits(char_ids, feats)
            for t in range(L):
                for c in range(3): a_sw[t][c] += w * sw[t][c]
                for c in range(2): a_va[t][c] += w * va[t][c]
                for c in range(2): a_nas[t][c] += w * nas[t][c]
                for c in range(5): a_alt[t][c] += w * alt[t][c]
        return a_sw, a_va, a_nas, a_alt

    def phonemize_word(self, word: str) -> List[str]:
        return _phonemize_with_predictor(self, word)

    def phonemize_word_ipa(self, word: str) -> str:
        return _inventory.to_ipa(self.phonemize_word(word))

    def phonemize_word_in_context(
        self,
        word: str,
        prev_word: str = "",
        next_word: str = "",
        context_model: Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]] = None,
    ) -> List[str]:
        return _phonemize_in_context(self, word, prev_word, next_word, context_model)

    def phonemize_sentence(
        self,
        text: str,
        context_model: Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]] = None,
    ) -> List[Tuple[str, List[str]]]:
        return _phonemize_sentence_with_predictor(self, text, context_model)

    def phonemize_sentence_ipa(
        self,
        text: str,
        context_model: Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]] = None,
    ) -> List[Tuple[str, str]]:
        return [(tok, _inventory.to_ipa(ph)) for tok, ph in self.phonemize_sentence(text, context_model)]


def _argmax(vals: Sequence[float]) -> int:
    best_i = 0
    best_v = vals[0]
    for i in range(1, len(vals)):
        if vals[i] > best_v:
            best_v = vals[i]
            best_i = i
    return best_i


_ROMAN_RE = re.compile(r"[A-Za-z]")
_FULLWIDTH_RE = re.compile(r"[\uff01-\uff5e]")
_COMMA_NUM_RE = re.compile(r"[0-9\u0966-\u096f]+(?:,[0-9\u0966-\u096f]{2,3})+")
_URL_RE = re.compile(r"(?i)^(https?)://([^\s/]+)(/.*)?$")
_WWW_URL_RE = re.compile(r"(?i)^(www\.[A-Za-z0-9.\-]+\.[A-Za-z]{2,})(/.*)?$")
_EMAIL_RE = re.compile(r"^([A-Za-z0-9._%+\-]+)@([A-Za-z0-9.\-]+\.[A-Za-z]{2,})$")
_IPV4_RE = re.compile(
    r"(?<![0-9\u0966-\u096f.])([0-9\u0966-\u096f]{1,3})\.([0-9\u0966-\u096f]{1,3})\.([0-9\u0966-\u096f]{1,3})\.([0-9\u0966-\u096f]{1,3})(?![0-9\u0966-\u096f.])"
)
_SEMVER_RE = re.compile(
    r"(?<![0-9\u0966-\u096f.])([0-9\u0966-\u096f]{1,3})\.([0-9\u0966-\u096f]{1,3})\.([0-9\u0966-\u096f]{1,3})(?![0-9\u0966-\u096f.])"
)
_RUPEE_PREFIX_RE = re.compile(r"(?i)(?:रु\.?|रू\.?|₹|NRs\.?|Rs\.?)\s*(?=[0-9\u0966-\u096f])")
_CURRENCY_SYM_MAP: Dict[str, str] = {
    "$": "डलर", "£": "पाउन्ड", "€": "युरो", "¥": "येन", "₩": "वोन", "₹": "रुपैयाँ",
}
_CURRENCY_PRE_RE = re.compile(r"([$£€¥₩₹])\s*(?=[0-9\u0966-\u096f])")
_CURRENCY_SUF_RE = re.compile(r"(?<=[0-9\u0966-\u096f])\s*([$£€¥₩₹])")
_SIGNED_CURR_RE = re.compile(
    r"^([+\-\u2212])\s*(?=[$£€¥₩₹]|(?:रु\.?|रू\.?|NRs\.?|Rs\.?)\s*[0-9\u0966-\u096f])", re.I
)
_CURR_MULT_RE = re.compile(
    r"(?<=[0-9\u0966-\u096f])([KMB])(?![A-Za-z])"
)
_CURR_MULT_MAP: Dict[str, str] = {"K": "हजार", "M": "मिलियन", "B": "बिलियन"}
_TEMP_RE = re.compile(r"([+\-\u2212]?[0-9\u0966-\u096f]+(?:\.[0-9\u0966-\u096f]+)?)\s*°\s*([CcFf])?")
_ORDINAL_EN_RE = re.compile(r"(?i)(?<![0-9A-Za-z])([0-9]+)(st|nd|rd|th)(?![A-Za-z0-9])")
_CC_PHONE_RE = re.compile(
    r"^\+([0-9\u0966-\u096f]{1,3})[-\u2013\u2014]([0-9\u0966-\u096f]+(?:[-\u2013\u2014][0-9\u0966-\u096f]+)*)$"
)
_MULTI_DASH_PHONE_RE = re.compile(
    r"^([0-9\u0966-\u096f]{2,4})[-\u2013\u2014]([0-9\u0966-\u096f]{2,3})[-\u2013\u2014]([0-9\u0966-\u096f]{4,6})$"
)
_SIGNED_LEAD_RE = re.compile(r"^([+\-\u2212])(?=[0-9\u0966-\u096f]|\.[0-9\u0966-\u096f])")
_LANDLINE_RE = re.compile(
    r"(?<![0-9\u0966-\u096f])([0\u0966][0-9\u0966-\u096f]{1,2})[-\u2013\u2014]([0-9\u0966-\u096f]{6,7})(?![0-9\u0966-\u096f])"
)
_MOBILE_RE = re.compile(
    r"(?<![0-9\u0966-\u096f])([9\u096f][0-9\u0966-\u096f]{2,3})[-\u2013\u2014]?([0-9\u0966-\u096f]{6,7})(?![0-9\u0966-\u096f])"
)
_RANGE_RE = re.compile(
    r"(?<![0-9\u0966-\u096f\-\u2013\u2014])([0-9\u0966-\u096f]{1,5})[\-\u2013\u2014]([0-9\u0966-\u096f]{1,5})(?![0-9\u0966-\u096f\-\u2013\u2014])"
)
_SCI_NOTATION_RE = re.compile(
    r"(?<![A-Za-z0-9\u0966-\u096f])([0-9\u0966-\u096f]+(?:\.[0-9\u0966-\u096f]+)?)[eE]([+\-\u2212])?([0-9\u0966-\u096f]+)(?![A-Za-z0-9\u0966-\u096f])"
)
_PM_LEAD_RE = re.compile(r"^±\s*(?=[0-9\u0966-\u096f])")
_CMP_LEAD_RE = re.compile(r"^(≥|≤|≠|>=|<=|!=)\s*(?=[0-9\u0966-\u096fA-Za-z])")
_CMP_WORDS: Dict[str, str] = {
    "≥": "बढी वा बराबर", ">=": "बढी वा बराबर",
    "≤": "कम वा बराबर", "<=": "कम वा बराबर",
    "≠": "बराबर नभएको", "!=": "बराबर नभएको",
}
_SUBSCRIPT_RUN_RE = re.compile(r"[\u2080-\u2089]+")
_CHEM_ELEM_RE = re.compile(r"([A-Z][a-z])(?=[A-Z\u2080-\u2089]|$)")
_SUP_DIGIT_MAP: Dict[str, str] = {
    "\u2070": "0", "\u00b9": "1", "\u00b2": "2", "\u00b3": "3",
    "\u2074": "4", "\u2075": "5", "\u2076": "6", "\u2077": "7", "\u2078": "8", "\u2079": "9",
}
_SUP_POWER_RE = re.compile(r"([\u207b])?([\u2070\u00b9\u00b2\u00b3\u2074-\u2079]+)")
_GRADE_BLOOD_RE = re.compile(r"^(AB|[A-FO])([+\-\u2212])$")
_UNIT_POWER_RE = re.compile(r"(?<![A-Za-z])(km|cm|mm|ft|m)([²³])")
_UNIT_POWER_MAP: Dict[str, str] = {
    "km": "किलोमिटर", "cm": "सेन्टिमिटर", "mm": "मिलिमिटर", "ft": "फिट", "m": "मिटर",
}
_ALG_VAR_POWER_RE = re.compile(r"(?<![A-Za-z])([b-df-hj-np-tv-z]{2})([²³])")
_MICRO_UNIT_RE = re.compile(r"[\u00b5\u03bc](g/m[³3]|g|m|l|L|s)(?![A-Za-z])")
_MICRO_UNIT_MAP: Dict[str, str] = {
    "g/m³": "माइक्रोग्राम प्रति मिटर क्युब",
    "g/m3": "माइक्रोग्राम प्रति मिटर क्युब",
    "g": "माइक्रोग्राम",
    "m": "माइक्रोमिटर",
    "l": "माइक्रोलिटर",
    "L": "माइक्रोलिटर",
    "s": "माइक्रोसेकेन्ड",
}
_NUM_SI_UNIT_RE = re.compile(
    r"(?<=[0-9\u0966-\u096f])(kWh|MWh|GWh|kW|MW|GW|fps|rpm|mph|psi|W|V|A)(?![A-Za-z])"
)
_NUM_SI_UNIT_MAP: Dict[str, str] = {
    "kWh": "किलोवाट आवर", "MWh": "मेगावाट आवर", "GWh": "गीगावाट आवर",
    "kW": "किलोवाट", "MW": "मेगावाट", "GW": "गीगावाट",
    "fps": "एफ पी एस", "rpm": "आर पी एम", "mph": "माइल प्रति घण्टा", "psi": "पी एस आइ",
    "W": "वाट", "V": "भोल्ट", "A": "एम्पियर",
}
_IPV_VER_RE = re.compile(r"\bIPv([46])\b")
_DOT_DATE_RE = re.compile(
    r"(?<![0-9\u0966-\u096f\.])([12\u0967\u0968][0-9\u0966-\u096f]{3})\.([0-9\u0966-\u096f]{1,2})\.([0-9\u0966-\u096f]{1,2})(?![0-9\u0966-\u096f\.])"
)
_NUM_TRAIL_PLUS_RE = re.compile(r"(?<=[0-9\u0966-\u096f])\+(?![0-9\u0966-\u096fA-Za-z+])")
_DEV_SI_ABBR_RE = re.compile(
    r"(कि\.मि\.|मि\.मि\.|से\.मि\.|कि\.ग्रा\.|मि\.लि\.|मो\.नं\.)"
)
_DEV_SI_ABBR_MAP: Dict[str, str] = {
    "कि.मि.": "किलोमिटर", "मि.मि.": "मिलिमिटर", "से.मि.": "सेन्टिमिटर",
    "कि.ग्रा.": "किलोग्राम", "मि.लि.": "मिलिलिटर", "मो.नं.": "मोबाइल नम्बर",
}
_DEV_LITRE_RE = re.compile(r"(?<=[0-9\u0966-\u096f])लि\.")
_DEV_ORD_14_RE = re.compile(r"(?<![0-9\u0966-\u096f])([१२३४])(औं|औँ)(?![\u0900-\u097f])")
_AMP_BETWEEN_RE = re.compile(r"(?<=[A-Za-z0-9\u0900-\u097f])&(?=[A-Za-z0-9\u0900-\u097f])")
_MATH_OP_RE = re.compile(
    r"(?<=[0-9\u0966-\u096fA-Za-z\u2070\u00b9\u00b2\u00b3\u2074-\u2079])\s*([+=×÷*^])\s*(?=[0-9\u0966-\u096fA-Za-z])"
)
_EQ_VAR_PROD_RE = re.compile(r"^([A-Za-z])=([A-Za-z]{2,3})(?=[²³]|$)")
_MATH_MINUS_EQ_RE = re.compile(
    r"(?<=[0-9\u0966-\u096fA-Za-z\u2070\u00b9\u00b2\u00b3\u2074-\u2079])\s*([\-\u2212])\s*(?=[0-9\u0966-\u096fA-Za-z].*=)"
)
_APPROX_LEAD_RE = re.compile(r"^([~≈])\s*(?=[0-9\u0966-\u096f])")
_SLASH_UNIT_RE = re.compile(r"([\u0900-\u0965\u0970-\u097f]+)/([\u0900-\u0965\u0970-\u097f]+)")
_NUM_SLASH_DEV_UNIT_RE = re.compile(r"(?<=[0-9\u0966-\u096f])/([\u0900-\u0965\u0970-\u097f]+)")
_LATIN_RATE_UNIT_MAP: Dict[str, str] = {
    "kg": "किलोग्राम", "g": "ग्राम", "gm": "ग्राम", "mg": "मिलिग्राम",
    "km": "किलोमिटर", "m": "मिटर", "cm": "सेन्टिमिटर", "mm": "मिलिमिटर",
    "l": "लिटर", "L": "लिटर", "ml": "मिलिलिटर", "mL": "मिलिलिटर",
    "hr": "घण्टा", "h": "घण्टा", "min": "मिनेट", "s": "सेकेन्ड", "sec": "सेकेन्ड",
    "day": "दिन", "month": "महिना", "mo": "महिना", "yr": "वर्ष", "year": "वर्ष",
    "sqft": "स्क्वायर फिट", "ft": "फिट", "unit": "युनिट", "pcs": "पिस", "pc": "पिस",
}
_NUM_SLASH_LATIN_UNIT_RE = re.compile(
    r"(?<=[0-9\u0966-\u096f])/(kg|gm|mg|km|cm|mm|mL|ml|hr|min|sec|day|month|mo|year|yr|sqft|ft|unit|pcs|pc|g|m|l|L|h|s)(?![A-Za-z])"
)
_RATE_DENOM_UNITS = frozenset({
    "घण्टा", "घन्टा", "सेकेन्ड", "मिनेट", "लिटर", "केजी", "किलो", "ग्राम",
    "मिटर", "किमी", "किलोमिटर", "हेक्टर", "व्यक्ति", "युनिट", "इकाइ",
    "महिना", "वर्ष", "पटक", "वर्ग", "थान", "दर्जन", "क्विन्टल", "टन", "रोपनी", "बिघा",
})
_RATE_NUM_UNITS = frozenset({
    "रुपैयाँ", "रु", "डलर", "किमी", "किलोमिटर", "मिटर", "केजी", "किलो", "लिटर", "ग्राम", "युनिट", "मेगावाट",
})
_TIME_RANGE_RE = re.compile(
    r"(?<![0-9\u0966-\u096f:])([0-9\u0966-\u096f]{1,2}):([0-9\u0966-\u096f]{2})\s*[\-\u2013\u2014]\s*([0-9\u0966-\u096f]{1,2}):([0-9\u0966-\u096f]{2})(?![0-9\u0966-\u096f:])"
)
_TIME_HMS_RE = re.compile(
    r"(?<![0-9\u0966-\u096f])([0-9\u0966-\u096f]{1,2}):([0-9\u0966-\u096f]{2}):([0-9\u0966-\u096f]{2})(?![0-9\u0966-\u096f:])"
)
_RATIO_RE = re.compile(
    r"(?<![0-9\u0966-\u096f:])([0-9\u0966-\u096f]{1,3}):([0-9\u0966-\u096f]{1})(?![0-9\u0966-\u096f:])"
)
_FRACTION_RE = re.compile(
    r"(?<![0-9\u0966-\u096f/])([0-9\u0966-\u096f]{1,4})/([0-9\u0966-\u096f]{1,4})(?![0-9\u0966-\u096f/])"
)
_PERCENT_RE = re.compile(r"([0-9\u0966-\u096f]+(?:\.[0-9\u0966-\u096f]+)?)%")
_DECIMAL_RE = re.compile(r"([0-9\u0966-\u096f]+)\.([0-9\u0966-\u096f]+)")
_LEAD_DECIMAL_RE = re.compile(r"(?<![0-9\u0966-\u096fA-Za-z])\.([0-9\u0966-\u096f]+)")
_TIME_RE = re.compile(r"(?<![0-9\u0966-\u096f])([0-9\u0966-\u096f]{1,2}):([0-9\u0966-\u096f]{2})(?![0-9\u0966-\u096f:])")
_DIGIT_RUN_RE = re.compile(r"[0-9\u0966-\u096f]+")
_PHONE_NEXT_RE = re.compile(r"^[09\u0966\u096f][0-9\u0966-\u096f\-]{7,12}$")
_TOKEN_SPLIT_RE = re.compile(r"[\s\u200b\-\u2013\u2014./,;:|()\[\]{}‘’'\"?!।॥+%$£€¥₩₹@_=×÷°#&*^~≈±<>≥≤≠²³\u2070\u00b9\u2074-\u2079\u0970]+")
_DEV_COMBINING = frozenset(
    "\u0901\u0902\u0903\u093c\u093e\u093f\u0940\u0941\u0942\u0943\u0944"
    "\u0945\u0947\u0948\u0949\u094b\u094c\u094d"
)
_NEPALI_ORD_WORDS: Dict[int, str] = {
    1: "पहिलो", 2: "दोस्रो", 3: "तेस्रो", 4: "चौथो", 5: "पाँचौँ",
    6: "छैटौँ", 7: "सातौँ", 8: "आठौँ", 9: "नवौँ",
}
_MATH_OP_WORDS: Dict[str, str] = {
    "+": "प्लस", "-": "माइनस", "\u2212": "माइनस", "=": "बराबर",
    "×": "गुणा", "*": "गुणा", "÷": "भाग", "^": "पावर",
}
_STANDALONE_SYM_WORDS: Dict[str, str] = {
    "+": "प्लस", "=": "बराबर", "×": "गुणा", "÷": "भाग", "±": "प्लस माइनस",
    "&": "एन्ड", ">=": "बढी वा बराबर", "<=": "कम वा बराबर",
    "≥": "बढी वा बराबर", "≤": "कम वा बराबर", "≠": "बराबर नभएको", "!=": "बराबर नभएको",
    "≈": "लगभग", "~": "लगभग",
}
_ROMAN_NUM_PREFIXES = frozenset({
    "भाग", "अध्याय", "कक्षा", "खण्ड", "धारा", "अनुसूची", "पृष्ठ", "अङ्क", "अंक",
    "संस्करण", "स्तर", "तह", "चरण", "श्रेणी", "विश्वयुद्ध", "युद्ध", "सत्र", "पर्व", "राजा", "रानी",
})
_ROMAN_NUM_PREV2_TITLES = frozenset({"राजा", "महाराजा", "सम्राट", "रानी", "विश्वयुद्ध"})
_ROMAN_NUM_MAP: Dict[str, str] = {
    "I": "एक", "II": "दुई", "III": "तीन", "IV": "चार", "V": "पाँच",
    "VI": "छ", "VII": "सात", "VIII": "आठ", "IX": "नौ", "X": "दस",
    "XI": "एघार", "XII": "बाह्र", "XIII": "तेह्र", "XIV": "चौध", "XV": "पन्ध्र",
    "XVI": "सोह्र", "XVII": "सत्र", "XVIII": "अठार", "XIX": "उन्नाइस", "XX": "बीस",
}

# Standard Nepali orthographic cardinal number spellings (0..99).
# Pure digit-to-Devanagari text expansion — every word is phonemized by the neural model.
_NEPALI_NUM_WORDS: Tuple[str, ...] = (
    "शून्य", "एक", "दुई", "तीन", "चार", "पाँच", "छ", "सात", "आठ", "नौ",
    "दस", "एघार", "बाह्र", "तेह्र", "चौध", "पन्ध्र", "सोह्र", "सत्र", "अठार", "उन्नाइस",
    "बीस", "एक्काइस", "बाइस", "तेइस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताइस", "अठ्ठाइस", "उनन्तीस",
    "तीस", "एक्त्तीस", "बत्तीस", "तेत्तीस", "चौँतीस", "पैंतीस", "छत्तीस", "सैँतीस", "अठतीस", "उनन्चालीस",
    "चालीस", "एकचालीस", "बयालीस", "त्रियालीस", "चवालीस", "पैँतालीस", "छयालीस", "सच्चालीस", "अठचालीस", "उनन्चास",
    "पचास", "एकाउन्न", "बाउन्न", "त्रिपन्न", "चउन्न", "पचपन्न", "छपन्न", "सन्ताउन्न", "अन्ठाउन्न", "उनन्साठी",
    "साठी", "एकसट्ठी", "बयसट्ठी", "त्रिसट्ठी", "चौँसट्ठी", "पैंसट्ठी", "छयसट्ठी", "सतसट्ठी", "अठसट्ठी", "उनन्सत्तरी",
    "सत्तरी", "एकहत्तर", "बहत्तर", "त्रिहत्तर", "चौहत्तर", "पचहत्तर", "छयहत्तर", "सतहत्तर", "अठहत्तर", "उनासी",
    "असी", "एकासी", "बयासी", "त्रियासी", "चौरासी", "पचासी", "छयासी", "सतासी", "अठासी", "उनान्नब्बे",
    "नब्बे", "एकान्नब्बे", "बयान्नब्बे", "त्रियान्नब्बे", "चौरान्नब्बे", "पन्चानब्बे", "छयान्नब्बे", "सन्तान्नब्बे", "अन्ठान्नब्बे", "उनान्सय",
)


def _digits_to_int(raw: str) -> int:
    val = 0
    for ch in raw:
        o = ord(ch)
        if 0x0966 <= o <= 0x096F:
            val = val * 10 + (o - 0x0966)
        elif 0x30 <= o <= 0x39:
            val = val * 10 + (o - 0x30)
    return val


def _digits_to_single_words(raw: str) -> List[str]:
    out: List[str] = []
    for ch in raw:
        o = ord(ch)
        if 0x0966 <= o <= 0x096F:
            out.append(_NEPALI_NUM_WORDS[o - 0x0966])
        elif 0x30 <= o <= 0x39:
            out.append(_NEPALI_NUM_WORDS[o - 0x30])
    return out


def _nepali_int_to_words(n: int) -> List[str]:
    """Expand a non-negative integer into standard Nepali Devanagari number words."""
    if n < 0:
        return []
    if n < 100:
        return [_NEPALI_NUM_WORDS[n]]
    if n >= 10**13:
        return _digits_to_single_words(str(n))
    out: List[str] = []
    for unit, name in (
        (10**11, "खर्ब"),
        (10**9, "अर्ब"),
        (10**7, "करोड"),
        (10**5, "लाख"),
        (10**3, "हजार"),
        (10**2, "सय"),
    ):
        if n >= unit:
            q, n = divmod(n, unit)
            out.extend(_nepali_int_to_words(q))
            out.append(name)
    if n > 0:
        out.append(_NEPALI_NUM_WORDS[n])
    return out


def _split_long_devanagari(s: str, max_len: int = _pna.MAX_WORD_LEN) -> List[str]:
    """Safely chunk a Devanagari string exceeding `max_len` at akshara boundaries."""
    if len(s) <= max_len:
        return [s]
    chunks: List[str] = []
    pos = 0
    n = len(s)
    while pos < n:
        end = min(n, pos + max_len)
        if end < n:
            cut = end
            while cut > pos + 1 and (s[cut] in _DEV_COMBINING or s[cut - 1] == _pna.VIRAMA):
                cut -= 1
            if cut > pos:
                end = cut
        chunks.append(s[pos:end])
        pos = end
    return chunks


def _expand_structured_numbers(raw: str, followed_by_baje: bool = False) -> str:
    """Normalize currency, temps, signs, phone numbers, times, fractions, ranges, math, percentages, and decimals into Devanagari words."""
    # 0) Dot-separated Nepali BS/AD dates (२०८१.०५.१२, 2026.12.13), IPv4 addresses, and 3-part versions
    def _rep_dot_date(m: re.Match) -> str:
        yy, mm, dd = _digits_to_int(m.group(1)), _digits_to_int(m.group(2)), _digits_to_int(m.group(3))
        if 1 <= mm <= 12 and 1 <= dd <= 32:
            words = _nepali_int_to_words(yy) + _nepali_int_to_words(mm) + _nepali_int_to_words(dd)
            return " " + " ".join(words) + " "
        return m.group(0)

    def _rep_dotted(m: re.Match) -> str:
        parts = [" ".join(_nepali_int_to_words(_digits_to_int(g))) for g in m.groups()]
        return " " + " डट ".join(parts) + " "

    s = _DOT_DATE_RE.sub(_rep_dot_date, raw)
    s = _IPV4_RE.sub(_rep_dotted, s)
    s = _SEMVER_RE.sub(_rep_dotted, s)

    # 1) Strip thousands commas inside Indian/Western formatted numbers (e.g. १,००,००० -> १०००००)
    s = _COMMA_NUM_RE.sub(lambda m: m.group(0).replace(",", ""), s)

    # 2) Temperatures (-5°C -> माइनस ५ डिग्री सेल्सियस, ३७.५°C -> ३७.५ डिग्री सेल्सियस)
    def _rep_temp(m: re.Match) -> str:
        num = m.group(1)
        unit = (m.group(2) or "").upper()
        unit_w = "डिग्री सेल्सियस" if unit == "C" else ("डिग्री फरेनहाइट" if unit == "F" else "डिग्री")
        return f" {num} {unit_w} "

    s = _TEMP_RE.sub(_rep_temp, s)

    # 3) English ordinals (1st -> पहिलो, 2nd -> दोस्रो, 10th -> १० औँ)
    def _rep_ord_en(m: re.Match) -> str:
        val = _digits_to_int(m.group(1))
        if val in _NEPALI_ORD_WORDS:
            return " " + _NEPALI_ORD_WORDS[val] + " "
        return " " + " ".join(_nepali_int_to_words(val)) + " औँ "

    s = _ORDINAL_EN_RE.sub(_rep_ord_en, s)

    # 4) Signed currency (-₹250, -$45.50) & currency prefixes/suffixes + K/M/B multipliers ($1.5M, $2B)
    has_currency = bool(
        _RUPEE_PREFIX_RE.search(s) or _CURRENCY_PRE_RE.search(s) or _CURRENCY_SUF_RE.search(s)
    )
    s = _SIGNED_CURR_RE.sub(
        lambda m: "प्लस " if m.group(1) == "+" else "माइनस ",
        s.lstrip(),
    )
    s = _RUPEE_PREFIX_RE.sub(" रुपैयाँ ", s)
    s = _CURRENCY_PRE_RE.sub(lambda m: " " + _CURRENCY_SYM_MAP[m.group(1)] + " ", s)
    s = _CURRENCY_SUF_RE.sub(lambda m: " " + _CURRENCY_SYM_MAP[m.group(1)] + " ", s)
    if has_currency:
        s = _CURR_MULT_RE.sub(lambda m: " " + _CURR_MULT_MAP[m.group(1)] + " ", s)

    # 5) Country-code phone (+९७७-९८४१२३४५६७, +977-1-4221234) & multi-dash phones (01-422-1234, 984-123-4567, 1660-01-12345)
    m_cc = _CC_PHONE_RE.match(s.strip())
    if m_cc:
        cc_digits = _digits_to_single_words(m_cc.group(1))
        rest_digits = _digits_to_single_words(m_cc.group(2))
        if len(rest_digits) >= 7:
            return " प्लस " + " ".join(cc_digits + rest_digits) + " "

    m_md = _MULTI_DASH_PHONE_RE.match(s.strip())
    if m_md:
        g1, g2, g3 = m_md.group(1), m_md.group(2), m_md.group(3)
        tot_d = len(g1) + len(g2) + len(g3)
        if tot_d >= 9:
            return " " + " ".join(_digits_to_single_words(g1 + g2 + g3)) + " "

    # 6) Leading numeric sign / comparator (≥18, ≤50, ≠0, ±5, ~500 / ≈100, +९७७, -५)
    s = _CMP_LEAD_RE.sub(lambda m: _CMP_WORDS[m.group(1)] + " ", s.lstrip())
    s = _PM_LEAD_RE.sub("प्लस माइनस ", s.lstrip())
    s = _APPROX_LEAD_RE.sub("लगभग ", s.lstrip())
    s = _SIGNED_LEAD_RE.sub(
        lambda m: "प्लस " if m.group(1) == "+" else "माइनस ",
        s.lstrip(),
    )
    # 6b) Scientific notation (1.5e-3 -> 1.5 इ माइनस 3, 3.0E+8 -> 3.0 इ प्लस 8)
    def _rep_sci(m: re.Match) -> str:
        mant, sgn, exp = m.group(1), m.group(2), m.group(3)
        sgn_w = " प्लस " if sgn == "+" else (" माइनस " if sgn in ("-", "\u2212") else " ")
        return f" {mant} इ{sgn_w}{exp} "

    s = _SCI_NOTATION_RE.sub(_rep_sci, s)

    # 7) Landline phone numbers with leading zero (e.g. ०१-४२२१२३४ -> शून्य एक चार दुई ...)
    def _rep_landline(m: re.Match) -> str:
        words = _digits_to_single_words(m.group(1)) + _digits_to_single_words(m.group(2))
        return " " + " ".join(words) + " "

    s = _LANDLINE_RE.sub(_rep_landline, s)

    # 8) 10-digit Nepali mobile numbers starting with ९/9 (९८४१२३४५६७, ९८४१-२३४५६७, ९८४-१२३४५६७)
    def _rep_mobile(m: re.Match) -> str:
        raw_d = _digits_to_single_words(m.group(1)) + _digits_to_single_words(m.group(2))
        if len(raw_d) == 10:
            return " " + " ".join(raw_d) + " "
        return m.group(0)

    s = _MOBILE_RE.sub(_rep_mobile, s)

    # 9) Expand HH:MM:SS times (१०:३०:४५ -> दस बजेर तीस मिनेट पैँतालीस सेकेन्ड)
    def _rep_time_hms(m: re.Match) -> str:
        h = _digits_to_int(m.group(1))
        mn = _digits_to_int(m.group(2))
        sc = _digits_to_int(m.group(3))
        if h <= 24 and mn < 60 and sc < 60:
            words = _nepali_int_to_words(h)
            if not followed_by_baje:
                words.append("बजेर")
            words.extend(_nepali_int_to_words(mn))
            words.append("मिनेट")
            words.extend(_nepali_int_to_words(sc))
            words.append("सेकेन्ड")
            return " " + " ".join(words) + " "
        return m.group(0)

    s = _TIME_HMS_RE.sub(_rep_time_hms, s)

    # 9b) Expand HH:MM-HH:MM time ranges with "देखि" BEFORE single-time expansion
    def _fmt_hm(h: int, mn: int, omit_baje: bool) -> List[str]:
        words = _nepali_int_to_words(h)
        if omit_baje:
            if mn > 0:
                words.extend(_nepali_int_to_words(mn))
        else:
            if mn == 0:
                words.append("बजे")
            else:
                words.append("बजेर")
                words.extend(_nepali_int_to_words(mn))
        return words

    def _rep_time_range(m: re.Match) -> str:
        h1, m1 = _digits_to_int(m.group(1)), _digits_to_int(m.group(2))
        h2, m2 = _digits_to_int(m.group(3)), _digits_to_int(m.group(4))
        if h1 <= 24 and m1 < 60 and h2 <= 24 and m2 < 60:
            w1 = _fmt_hm(h1, m1, False)
            w2 = _fmt_hm(h2, m2, followed_by_baje)
            return " " + " ".join(w1 + ["देखि"] + w2) + " "
        return m.group(0)

    s = _TIME_RANGE_RE.sub(_rep_time_range, s)

    # 10) Expand HH:MM times (avoid duplicate बजे when followed by token "बजे") and 1-digit ratios (2:3, 16:9)
    def _rep_time(m: re.Match) -> str:
        h = _digits_to_int(m.group(1))
        mn = _digits_to_int(m.group(2))
        if h <= 24 and mn < 60:
            return " " + " ".join(_fmt_hm(h, mn, followed_by_baje)) + " "
        return m.group(0)

    s = _TIME_RE.sub(_rep_time, s)
    s = _RATIO_RE.sub(
        lambda m: " " + " ".join(_nepali_int_to_words(_digits_to_int(m.group(1))))
        + " अनुपात "
        + " ".join(_nepali_int_to_words(_digits_to_int(m.group(2)))) + " ",
        s,
    )

    # 11) Inline math operators between numbers/variables (५+३=८, 100-50=50, 2x+3=7, 5*6=30, 10^6) & trailing numeric plus (18+, 100+)
    if "=" in s:
        s = _MATH_MINUS_EQ_RE.sub(" माइनस ", s)
    s = _MATH_OP_RE.sub(lambda m: " " + _MATH_OP_WORDS[m.group(1)] + " ", s)
    s = _NUM_TRAIL_PLUS_RE.sub(" प्लस ", s)

    # 12) Numeric ranges (१०–१५, 10-20%, 1,000-2,000, २०८०-२०८१)
    def _rep_range(m: re.Match) -> str:
        a_v, b_v = _digits_to_int(m.group(1)), _digits_to_int(m.group(2))
        if a_v < b_v:
            return " " + m.group(1) + " देखि " + m.group(2)
        return m.group(0)

    s = _RANGE_RE.sub(_rep_range, s)

    # 13) Fractions (२/३ -> दुई बट्टा तीन) vs consecutive fiscal years (२०८१/८२ -> दुई हजार एकासी बयासी)
    def _rep_fraction(m: re.Match) -> str:
        a_s, b_s = m.group(1), m.group(2)
        a_v, b_v = _digits_to_int(a_s), _digits_to_int(b_s)
        is_fiscal = False
        if len(a_s) in (2, 4) and len(b_s) in (2, 3, 4):
            if len(b_s) in (2, 3):
                is_fiscal = (a_v % 100 + 1) % 100 == b_v % 100
            elif len(a_s) == 4 and len(b_s) == 4:
                is_fiscal = (a_v + 1 == b_v)
        lw = _nepali_int_to_words(a_v)
        rw = _nepali_int_to_words(b_v)
        if is_fiscal:
            return " " + " ".join(lw + rw) + " "
        return " " + " ".join(lw + ["बट्टा"] + rw) + " "

    s = _FRACTION_RE.sub(_rep_fraction, s)

    # 14) Percentages (७५% -> पचहत्तर प्रतिशत, १२.५% -> बाह्र दशमलव पाँच प्रतिशत)
    def _rep_percent(m: re.Match) -> str:
        num = m.group(1)
        if "." in num:
            ip, fp = num.split(".", 1)
            words = _nepali_int_to_words(_digits_to_int(ip)) + ["दशमलव"] + _digits_to_single_words(fp)
        else:
            words = _nepali_int_to_words(_digits_to_int(num))
        words.append("प्रतिशत")
        return " " + " ".join(words) + " "

    s = _PERCENT_RE.sub(_rep_percent, s)

    # 15) Expand decimal numbers (e.g. २.५ -> दुई दशमलव पाँच, .5 -> दशमलव पाँच)
    def _rep_dec(m: re.Match) -> str:
        words = _nepali_int_to_words(_digits_to_int(m.group(1)))
        words.append("दशमलव")
        words.extend(_digits_to_single_words(m.group(2)))
        return " " + " ".join(words) + " "

    s = _DECIMAL_RE.sub(_rep_dec, s)
    s = _LEAD_DECIMAL_RE.sub(
        lambda m: " दशमलव " + " ".join(_digits_to_single_words(m.group(1))) + " ", s
    )
    return s


def _expand_url_or_email(raw: str) -> Optional[str]:
    """Expand URLs (including bare www.* domains) and emails cleanly into spoken Devanagari segments."""
    m_url = _URL_RE.match(raw)
    if m_url:
        proto = m_url.group(1)
        host = m_url.group(2)
        path = m_url.group(3) or ""
        parts = [_mixed_script.transliterate_roman(proto)]
        host_segs = [seg for seg in host.split(".") if seg]
        if host_segs:
            parts.append(" डट ".join(_mixed_script.normalize_mixed_script(seg) for seg in host_segs))
        for seg in [p for p in path.split("/") if p]:
            seg_clean = re.sub(r"[?&=]", " ", seg)
            parts.append("स्ल्यास " + _mixed_script.normalize_mixed_script(seg_clean))
        return " ".join(parts)
    m_www = _WWW_URL_RE.match(raw)
    if m_www:
        host = m_www.group(1)
        path = m_www.group(2) or ""
        host_segs = [seg for seg in host.split(".") if seg]
        parts = [" डट ".join(_mixed_script.normalize_mixed_script(seg) for seg in host_segs)]
        for seg in [p for p in path.split("/") if p]:
            seg_clean = re.sub(r"[?&=]", " ", seg)
            parts.append("स्ल्यास " + _mixed_script.normalize_mixed_script(seg_clean))
        return " ".join(parts)
    m_em = _EMAIL_RE.match(raw)
    if m_em:
        user_s = m_em.group(1).replace(".", " डट ").replace("+", " प्लस ").replace("_", " ")
        dom_segs = [seg for seg in m_em.group(2).split(".") if seg]
        dom_s = " डट ".join(_mixed_script.normalize_mixed_script(seg) for seg in dom_segs)
        return _mixed_script.normalize_mixed_script(user_s) + " एट " + dom_s
    return None


def _preprocess_token_to_words(word: str, followed_by_baje: bool = False) -> List[str]:
    """Expand URLs/emails, structured numbers/temps/phones/times/ordinals, Roman runs, slash units, and chunk >48 chars."""
    raw = word.strip()
    if not raw:
        return []
    # Normalize fullwidth ASCII (e.g. ＮＥＰＡＬ -> NEPAL)
    if _FULLWIDTH_RE.search(raw):
        raw = _FULLWIDTH_RE.sub(lambda m: chr(ord(m.group(0)) - 0xFEE0), raw)
    # URLs and emails first so protocols, @, dots, and slashes are spoken naturally
    url_exp = _expand_url_or_email(raw)
    if url_exp is not None:
        raw = url_exp
    else:
        # Normalize Devanagari abbreviation sign ॰ (U+0970) to '.'
        if "\u0970" in raw:
            raw = raw.replace("\u0970", ".")
        # Micro SI units (µg/m³, µg, μm, µl, µs) before general slash/superscript rules
        if "\u00b5" in raw or "\u03bc" in raw:
            raw = _MICRO_UNIT_RE.sub(lambda m: " " + _MICRO_UNIT_MAP[m.group(1)] + " ", raw)
        # Devanagari SI abbreviations & मो.नं. (५कि.मि., १००मि.मि., २०लि., मो.नं.)
        if "." in raw:
            raw = _DEV_SI_ABBR_RE.sub(lambda m: " " + _DEV_SI_ABBR_MAP[m.group(1)] + " ", raw)
            raw = _DEV_LITRE_RE.sub(" लिटर ", raw)
        # Devanagari ordinals १औं..४औं -> पहिलो..चौथो
        if "औ" in raw:
            raw = _DEV_ORD_14_RE.sub(
                lambda m: " " + _NEPALI_ORD_WORDS[_digits_to_int(m.group(1))] + " ", raw
            )
        # IPv4 / IPv6 versioned protocol names
        if "IPv" in raw:
            raw = _IPV_VER_RE.sub(lambda m: f" आइ पी भी {m.group(1)} ", raw)
        # Number-attached electrical/energy/rate SI units (220V, 50W, 100kW, 500MW, 100kWh, 10A, 120fps)
        if _NUM_SI_UNIT_RE.search(raw):
            raw = _NUM_SI_UNIT_RE.sub(lambda m: " " + _NUM_SI_UNIT_MAP[m.group(1)] + " ", raw)
        # Ampersand between words/initialisms (R&D -> R एन्ड D, Q&A -> Q एन्ड A)
        if "&" in raw:
            raw = _AMP_BETWEEN_RE.sub(" एन्ड ", raw)
        # Unit-aware slash between Devanagari words or after numbers: emit "प्रति" ONLY for rate units
        # (e.g. किमी/घण्टा, ५००/महिना, ₹500/kg, 100/km), NOT for paired words (आमा/बुबा, दिन/रात, हो/होइन).
        if "/" in raw:
            def _rep_dev_slash(m: re.Match) -> str:
                lhs, rhs = m.group(1), m.group(2)
                if rhs in _RATE_DENOM_UNITS or (rhs == "दिन" and lhs in _RATE_NUM_UNITS):
                    return f"{lhs} प्रति {rhs}"
                return f"{lhs} {rhs}"

            raw = _SLASH_UNIT_RE.sub(_rep_dev_slash, raw)
            raw = _NUM_SLASH_DEV_UNIT_RE.sub(
                lambda m: f" प्रति {m.group(1)}" if (m.group(1) in _RATE_DENOM_UNITS or m.group(1) == "दिन") else m.group(0),
                raw,
            )
            raw = _NUM_SLASH_LATIN_UNIT_RE.sub(
                lambda m: " प्रति " + _LATIN_RATE_UNIT_MAP[m.group(1)] + " ",
                raw,
            )
        # Unicode subscript digit runs (CO₂ -> CO दुई, PM₁₀ -> PM दस, Fe₂O₃ -> एफ ई दुई ओ तीन)
        if _SUBSCRIPT_RUN_RE.search(raw):
            raw = _CHEM_ELEM_RE.sub(
                lambda m: " " + " ".join(_mixed_script.transliterate_roman(ch) for ch in m.group(1)) + " ",
                raw,
            )
            def _rep_sub(m: re.Match) -> str:
                val = int("".join(str(ord(c) - 0x2080) for c in m.group(0)))
                return " " + " ".join(_nepali_int_to_words(val)) + " "

            raw = _SUBSCRIPT_RUN_RE.sub(_rep_sub, raw)
        # Single-letter grades / blood types (A+, B-, AB+, O-)
        m_gb = _GRADE_BLOOD_RE.match(raw)
        if m_gb:
            letters = " ".join(_mixed_script.transliterate_roman(ch) for ch in m_gb.group(1))
            sgn_w = "प्लस" if m_gb.group(2) == "+" else "माइनस"
            raw = f"{letters} {sgn_w}"
        # Nepali abbreviation नं. -> नम्बर
        if raw in ("नं.", "न."):
            raw = "नम्बर"
        # Standalone comparison/math operator tokens (+, =, ±, >=, <=, ≥, ≤, ≠, ≈, ~, &)
        if raw in _STANDALONE_SYM_WORDS:
            raw = _STANDALONE_SYM_WORDS[raw]
        # Run inline math operators BEFORE superscripts turn into Devanagari words (so x²+y²=z², 2³=8 keep + and =)
        if "=" in raw:
            m_eq = _EQ_VAR_PROD_RE.match(raw)
            if m_eq:
                lhs_w = _mixed_script.transliterate_roman(m_eq.group(1))
                rhs_w = " ".join(_mixed_script.transliterate_roman(ch) for ch in m_eq.group(2))
                raw = f"{lhs_w} बराबर {rhs_w}" + raw[m_eq.end():]
            raw = _MATH_MINUS_EQ_RE.sub(" माइनस ", raw)
        if _MATH_OP_RE.search(raw):
            raw = _MATH_OP_RE.sub(lambda m: " " + _MATH_OP_WORDS[m.group(1)] + " ", raw)
        # Square/cubic SI units (m² -> मिटर स्क्वायर, km² -> किलोमिटर स्क्वायर, m³ -> मिटर क्युब) & algebraic pairs (mc² -> एम सी स्क्वायर)
        if "²" in raw or "³" in raw:
            raw = _UNIT_POWER_RE.sub(
                lambda m: f" {_UNIT_POWER_MAP[m.group(1)]} " + ("स्क्वायर " if m.group(2) == "²" else "क्युब "),
                raw,
            )
            raw = _ALG_VAR_POWER_RE.sub(
                lambda m: " " + " ".join(_mixed_script.transliterate_roman(ch) for ch in m.group(1))
                + (" स्क्वायर " if m.group(2) == "²" else " क्युब "),
                raw,
            )
        # General Unicode superscript powers (x² -> x स्क्वायर, 2³ -> 2 क्युब, 10⁸ -> 10 पावर आठ)
        if _SUP_POWER_RE.search(raw):
            def _rep_sup(m: re.Match) -> str:
                neg = m.group(1) is not None
                digs = "".join(_SUP_DIGIT_MAP[c] for c in m.group(2))
                if not neg and digs == "2":
                    return " स्क्वायर "
                if not neg and digs == "3":
                    return " क्युब "
                val = int(digs)
                neg_w = "माइनस " if neg else ""
                return " पावर " + neg_w + " ".join(_nepali_int_to_words(val)) + " "

            raw = _SUP_POWER_RE.sub(_rep_sup, raw)
        # Run structured number/symbol/temp/ordinal/currency expansion BEFORE Roman transliteration
        # so °C, 1st/2nd/3rd, Rs.500, NRs.1000, IPv4, 1.5e-3, ±5%, ≥18, .5 etc. are never mangled by English letter rules.
        if _DIGIT_RUN_RE.search(raw):
            raw = _expand_structured_numbers(raw, followed_by_baje=followed_by_baje)
        if _ROMAN_RE.search(raw):
            raw = _mixed_script.normalize_mixed_script(raw)
    out: List[str] = []
    for part in _TOKEN_SPLIT_RE.split(raw):
        if not part:
            continue
        if not _DIGIT_RUN_RE.search(part):
            s = _pna.clean_word(part)
            if s:
                out.extend(_split_long_devanagari(s))
            continue
        pos = 0
        for m in _DIGIT_RUN_RE.finditer(part):
            if m.start() > pos:
                pre = _pna.clean_word(part[pos:m.start()])
                if pre:
                    out.extend(_split_long_devanagari(pre))
            num_val = _digits_to_int(m.group(0))
            out.extend(_nepali_int_to_words(num_val))
            pos = m.end()
        if pos < len(part):
            suf = _pna.clean_word(part[pos:])
            if suf:
                out.extend(_split_long_devanagari(suf))
    return out


def _softmax2(vals: Sequence[float]) -> Tuple[float, float]:
    m = vals[0] if vals[0] >= vals[1] else vals[1]
    e0 = math.exp(vals[0] - m)
    e1 = math.exp(vals[1] - m)
    s = e0 + e1
    return (e0 / s, e1 / s)


def _softmax3(vals: Sequence[float]) -> Tuple[float, float, float]:
    m = max(vals[0], vals[1], vals[2])
    e0 = math.exp(vals[0] - m)
    e1 = math.exp(vals[1] - m)
    e2 = math.exp(vals[2] - m)
    s = e0 + e1 + e2
    return (e0 / s, e1 / s, e2 / s)


def _pack_context_window(
    target_s: str,
    prev1: str = "",
    next1: str = "",
    prev2: str = "",
    next2: str = "",
) -> Optional[Tuple[str, int]]:
    """Pack up to 5 clause words [prev2.prev1.target.next1.next2] within MAX_WORD_LEN."""
    p1 = _pna.clean_word(prev1)[-10:] if prev1 else ""
    n1 = _pna.clean_word(next1)[:10] if next1 else ""
    p2 = _pna.clean_word(prev2)[-8:] if prev2 else ""
    n2 = _pna.clean_word(next2)[:8] if next2 else ""
    budget = _pna.MAX_WORD_LEN - len(target_s) - 2
    if budget < 0:
        return None
    if len(p1) + len(n1) > budget:
        lp = budget // 2
        ln = budget - lp
        p1 = p1[-lp:] if lp > 0 else ""
        n1 = n1[:ln] if ln > 0 else ""
        left, right = p1, n1
    else:
        rem = budget - len(p1) - len(n1)
        left, right = p1, n1
        if p2 and rem >= 3:
            cap_p2 = max(2, rem // 2 - 1) if n2 else (rem - 1)
            use_p2 = p2[-min(len(p2), cap_p2):]
            if len(use_p2) + 1 <= rem:
                left = (use_p2 + "." + left) if left else use_p2
                rem -= len(use_p2) + 1
        if n2 and rem >= 3:
            use_n2 = n2[:min(len(n2), rem - 1)]
            if len(use_n2) + 1 <= rem:
                right = (right + "." + use_n2) if right else use_n2
    win = left + "." + target_s + "." + right
    return win, len(left) + 1


def _context_center_logits(
    ctx_predictor: Union[PureNeuralG2PModel, PureNeuralG2PEnsemble],
    target_s: str,
    prev1: str = "",
    next1: str = "",
    prev2: str = "",
    next2: str = "",
) -> Optional[Tuple[List[List[float]], List[List[float]]]]:
    packed = _pack_context_window(target_s, prev1, next1, prev2, next2)
    if packed is None:
        return None
    win, st = packed
    cids, feats = _pna.build_pure_features(win)
    sw, va, _, _ = ctx_predictor.forward_logits(cids, feats)
    en = st + len(target_s)
    return sw[st:en], va[st:en]


def _phonemize_single_devanagari(
    predictor: Union[PureNeuralG2PModel, PureNeuralG2PEnsemble],
    s: str,
    prev_word: str = "",
    next_word: str = "",
    context_model: Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]] = None,
    prev2_word: str = "",
    next2_word: str = "",
) -> List[str]:
    if not s or len(s) > _pna.MAX_WORD_LEN:
        return []
    char_ids, feats = _pna.build_pure_features(s)
    if getattr(predictor, "f_in", _pna.NUM_FEATURES) > _pna.NUM_FEATURES:
        swm = getattr(predictor, "subword_model", None) or _pns.default_subword_model()
        if swm is not None:
            sw_feats = swm.char_features(s)
            feats = [f + sf for f, sf in zip(feats, sw_feats)]
        else:
            pad = [0.0] * _pns.NUM_SUBWORD_FEATURES
            feats = [f + pad for f in feats]
    l_sw, l_va, l_nas, l_alt = predictor.forward_logits(char_ids, feats)
    has_ctx = bool(prev_word or next_word or prev2_word or next2_word)
    if (
        context_model is not None
        and has_ctx
        and 2 <= len(s) <= 6
        and (s[-1] in _pna.CONS or "व" in s)
    ):
        c_full = _context_center_logits(context_model, s, prev_word, next_word, prev2_word, next2_word)
        c_null = _context_center_logits(context_model, s)
        if c_full is not None and c_null is not None:
            sw_full, va_full = c_full
            sw_null, va_null = c_null
            if s[-1] in _pna.CONS:
                t = len(s) - 1
                pf = _softmax3(sw_full[t])
                pn = _softmax3(sw_null[t])
                shift = max(abs(pf[0] - pn[0]), abs(pf[1] - pn[1]), abs(pf[2] - pn[2]))
                if shift >= 0.35 and max(pf) >= 0.88:
                    l_sw[t] = sw_full[t]
            if "व" in s and len(s) == 2:
                for j, ch in enumerate(s):
                    if ch == "व":
                        pf_v = _softmax2(va_full[j])
                        pn_v = _softmax2(va_null[j])
                        shift_v = abs(pf_v[1] - pn_v[1])
                        if shift_v >= 0.45 and max(pf_v) >= 0.94:
                            l_va[j] = va_full[j]
    sw_p = [_argmax(row) for row in l_sw]
    va_p = [_argmax(row) for row in l_va]
    nas_p = [_argmax(row) for row in l_nas]
    alt_p = [_argmax(row) for row in l_alt]
    return _pna.decode_predictions(s, sw_p, va_p, nas_p, alt_p)


def _phonemize_with_predictor(
    predictor: Union[PureNeuralG2PModel, PureNeuralG2PEnsemble],
    word: str,
) -> List[str]:
    pieces = _preprocess_token_to_words(word)
    if not pieces:
        return []
    if len(pieces) == 1:
        return _phonemize_single_devanagari(predictor, pieces[0])
    out: List[str] = []
    for p in pieces:
        out.extend(_phonemize_single_devanagari(predictor, p))
    return out


def _phonemize_in_context(
    predictor: Union[PureNeuralG2PModel, PureNeuralG2PEnsemble],
    word: str,
    prev_word: str = "",
    next_word: str = "",
    context_model: Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]] = None,
    followed_by_baje: bool = False,
    prev2_word: str = "",
    next2_word: str = "",
) -> List[str]:
    pieces = _preprocess_token_to_words(word, followed_by_baje=followed_by_baje)
    if not pieces:
        return []
    ctx = context_model if context_model is not None else default_pure_neural_context_model()
    if len(pieces) == 1:
        return _phonemize_single_devanagari(
            predictor, pieces[0], prev_word, next_word, ctx, prev2_word=prev2_word, next2_word=next2_word
        )
    out: List[str] = []
    for p in pieces:
        out.extend(_phonemize_single_devanagari(predictor, p))
    return out


_CLAUSE_BREAK_RE = re.compile(r"[।॥,!?;:\n]+")
_STRIP_EDGE_PUNCT = "।॥,‘’'\"“”«»?!;:()[]{}"
_CLOSING_QUOTES = "‘’'\"“”»)]}"
_GLUED_SPLIT_RE = re.compile(r"([?!;।॥])(?=\S)|(?<=\S)([(\[{])|([)\]}])(?=\S)")
_DEV_COLON_SPLIT_RE = re.compile(r"(?<=[\u0900-\u0965\u0970-\u097f]):(?=[\u0900-\u0965\u0970-\u097f])")
_GLUED_COMMA_RE = re.compile(r"(?<=[\u0900-\u0965\u0970-\u097fA-Za-z]),(?=[\u0900-\u0965\u0970-\u097fA-Za-z])")
_GLUED_DASH_ELLIPSIS_RE = re.compile(
    r"(?<=[\u0900-\u0965\u0970-\u097f])(\u2014|\u2013|\.\.\.|…)(?=[\u0900-\u0965\u0970-\u097f])"
)
_SPACED_UNITS_AFTER_NUM = {
    "m": "मिटर", "km": "किलोमिटर", "cm": "सेन्टिमिटर", "mm": "मिलिमिटर",
    "kg": "किलोग्राम", "gm": "ग्राम", "mg": "मिलिग्राम", "ml": "मिलिलिटर",
    "MW": "मेगावाट", "kW": "किलोवाट", "GW": "गिगावाट",
    "GB": "जिबी", "MB": "एमबी", "KB": "केबी", "TB": "टिबी",
    "Hz": "हर्ज", "MHz": "मेगाहर्ज", "GHz": "गिगाहर्ज",
}


def _split_glued_tokens(text: str) -> List[str]:
    """Split whitespace tokens while separating glued interior punctuation (preserving URLs/emails/times/numbers)."""
    out: List[str] = []
    for tok in text.split():
        if _URL_RE.match(tok) or _WWW_URL_RE.match(tok) or _EMAIL_RE.match(tok):
            out.append(tok)
            continue
        s = _GLUED_SPLIT_RE.sub(
            lambda m: (m.group(1) + " ") if m.group(1) else ((" " + m.group(2)) if m.group(2) else (m.group(3) + " ")),
            tok,
        )
        s = _DEV_COLON_SPLIT_RE.sub(": ", s)
        s = _GLUED_COMMA_RE.sub(", ", s)
        s = _GLUED_DASH_ELLIPSIS_RE.sub(r" \1 ", s)
        out.extend(s.split())
    return out


def _phonemize_sentence_with_predictor(
    predictor: Union[PureNeuralG2PModel, PureNeuralG2PEnsemble],
    text: str,
    context_model: Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]] = None,
) -> List[Tuple[str, List[str]]]:
    """Phonemize a Nepali sentence/paragraph using 5-word clause-aware neural context windows."""
    ctx = context_model if context_model is not None else default_pure_neural_context_model()
    results: List[Tuple[str, List[str]]] = []
    raw_tokens = _split_glued_tokens(text)
    # (core, lead_break, trail_break, comma_end, excl_end)
    cleaned_stream: List[Tuple[str, bool, bool, bool, bool]] = []
    for tok in raw_tokens:
        lead_break = bool(tok and tok[0] in "‘’'\"“”([{")
        # Inspect trailing punctuation even when wrapped inside closing quotes (e.g. '"चुपचाप सुन!"', '"यहाँ बस"')
        tok_no_q = tok.rstrip(_CLOSING_QUOTES)
        has_close_q = len(tok_no_q) < len(tok)
        trail_break = bool((tok_no_q and tok_no_q[-1] in "।॥,!?;:") or has_close_q)
        comma_end = bool(tok_no_q and tok_no_q[-1] == ",")
        excl_end = bool(tok_no_q and tok_no_q[-1] == "!")
        core = tok.strip(_STRIP_EDGE_PUNCT)
        if core:
            cleaned_stream.append((core, lead_break, trail_break, comma_end, excl_end))
    n = len(cleaned_stream)
    preprocessed: List[List[str]] = [_preprocess_token_to_words(c[0]) for c in cleaned_stream]
    for i, (core, lead_break, trail_break, comma_end, excl_end) in enumerate(cleaned_stream):
        prev_w = ""
        prev2_w = ""
        prev_raw = cleaned_stream[i - 1][0] if i > 0 else ""
        if i > 0 and not lead_break and not cleaned_stream[i - 1][2]:
            if preprocessed[i - 1]:
                prev_w = preprocessed[i - 1][-1]
            if i > 1 and not cleaned_stream[i - 1][1] and not cleaned_stream[i - 2][2]:
                if preprocessed[i - 2]:
                    prev2_w = preprocessed[i - 2][-1]
        next_w = ""
        next2_w = ""
        next_raw = ""
        if i + 1 < n and not trail_break and not cleaned_stream[i + 1][1]:
            next_raw = cleaned_stream[i + 1][0]
            if preprocessed[i + 1]:
                next_w = preprocessed[i + 1][0]
            if i + 2 < n and not cleaned_stream[i + 1][2] and not cleaned_stream[i + 2][1]:
                if preprocessed[i + 2]:
                    next2_w = preprocessed[i + 2][0]
        # Pure punctuation cues inside the 5-word neural window:
        # - Exclamation ("उठ!", '"चुपचाप सुन!"'): next_w = "-"
        # - Sentence/clause-initial comma ("बस, म..." vs noun list "बस, ट्रक, कार..."):
        #   next_w = "-" AND next2_w = first word after the comma so Context V5 distinguishes lists vs imperatives!
        if excl_end and not next_w:
            next_w = "-"
        elif not next_w and comma_end:
            next_w = "-"
            if i + 1 < n and preprocessed[i + 1]:
                next2_w = preprocessed[i + 1][0]
        # Sentence-level lookahead:
        # 1) Standalone "रु." / "रू." / "Rs." / "NRs." immediately before a number -> "रुपैयाँ"
        eff_core = core
        if core.lower() in ("रु.", "रू.", "रु", "रू", "rs.", "rs", "nrs.", "nrs") and next_raw and _DIGIT_RUN_RE.match(next_raw):
            eff_core = "रुपैयाँ"
        # 2) Country code "+977" / "+९७७" immediately before a phone number -> digit-by-digit ("प्लस नौ सात सात")
        elif core.startswith("+") and len(core) <= 5 and _DIGIT_RUN_RE.fullmatch(core[1:]) and next_raw and _PHONE_NEXT_RE.match(next_raw):
            eff_core = "प्लस " + " ".join(_digits_to_single_words(core[1:]))
        # 3) Standalone metric/power/storage unit immediately after a number (e.g. "500 m", "456 MW", "16 GB")
        elif core in _SPACED_UNITS_AFTER_NUM and prev_raw and _DIGIT_RUN_RE.search(prev_raw):
            eff_core = _SPACED_UNITS_AFTER_NUM[core]
        # 4) Roman numerals (I..XX) immediately after Nepali structural/historical nouns (भाग IV, कक्षा X, विश्वयुद्ध II, राजा वीरेन्द्र II)
        elif core in _ROMAN_NUM_MAP and (
            prev_raw in _ROMAN_NUM_PREFIXES
            or (i >= 2 and cleaned_stream[i - 2][0] in _ROMAN_NUM_PREV2_TITLES)
        ):
            eff_core = _ROMAN_NUM_MAP[core]
        # 5) English "No." immediately before a digit (e.g. "No. 5" -> "नम्बर पाँच")
        elif core in ("No.", "no.") and next_raw and _DIGIT_RUN_RE.match(next_raw):
            eff_core = "नम्बर"
        # 5) HH:MM immediately before "बजे" -> omit redundant "बजे"/"बजेर"
        followed_by_baje = (next_raw == "बजे")
        phones = _phonemize_in_context(
            predictor, eff_core, prev_w, next_w, ctx,
            followed_by_baje=followed_by_baje,
            prev2_word=prev2_w,
            next2_word=next2_w,
        )
        if phones:
            results.append((core, phones))
    return results


_CACHED_PN: Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]] = None
_CACHED_CTX: Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]] = None
_PN_LOCK = threading.Lock()


def default_pure_neural_model(
    bundle_path: Optional[str] = None,
) -> Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]]:
    global _CACHED_PN
    if bundle_path is not None:
        shards = unpack_ensemble_bundle(bundle_path)
        return PureNeuralG2PEnsemble(shards)
    if _CACHED_PN is None:
        with _PN_LOCK:
            if _CACHED_PN is None and os.path.exists(_DEFAULT_BUNDLE_PATH):
                shards = unpack_ensemble_bundle(_DEFAULT_BUNDLE_PATH)
                _CACHED_PN = PureNeuralG2PEnsemble(shards)
    return _CACHED_PN


def default_pure_neural_context_model(
    bundle_path: Optional[str] = None,
) -> Optional[Union[PureNeuralG2PModel, PureNeuralG2PEnsemble]]:
    global _CACHED_CTX
    if bundle_path is not None:
        shards = unpack_ensemble_bundle(bundle_path)
        return PureNeuralG2PEnsemble(shards)
    if _CACHED_CTX is None:
        with _PN_LOCK:
            if _CACHED_CTX is None and os.path.exists(_DEFAULT_CONTEXT_BUNDLE_PATH):
                shards = unpack_ensemble_bundle(_DEFAULT_CONTEXT_BUNDLE_PATH)
                _CACHED_CTX = PureNeuralG2PEnsemble(shards)
    return _CACHED_CTX


def phonemize_sentence_pure_neural(text: str) -> List[Tuple[str, List[str]]]:
    """Convenience entry point: context-aware pure neural G2P for a full Nepali sentence."""
    model = default_pure_neural_model()
    if model is None:
        return []
    return model.phonemize_sentence(text)


def phonemize_sentence_pure_neural_ipa(text: str) -> List[Tuple[str, str]]:
    """Convenience entry point: context-aware pure neural IPA for a full Nepali sentence."""
    model = default_pure_neural_model()
    if model is None:
        return []
    return model.phonemize_sentence_ipa(text)

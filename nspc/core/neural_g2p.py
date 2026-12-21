# -*- coding: utf-8 -*-
"""
nspc/core/neural_g2p.py
=====================================================================
Zero-dependency pure-Python + C11 SIMD inference engine for the NSPC
Tiny Neural Character Transformer (Conformer-Lite G2P, format `NSPC_NT1`).

v3 Production Ensemble (~523K total params, ~546 KB INT8 across 3 models,
persisted as a single ~440 KB UTF-8 ASCII zlib+base64 bundle):
  - M1 (D=64, H=4, DFF=128, L=3, F_IN=40, 148K params): Generalist Conformer
  - M2 (D=80, H=4, DFF=160, L=3, F_IN=40, 226K params): High-Capacity Conformer
  - M3 (D=64, H=4, DFF=128, L=3, F_IN=40, 148K params): Standard Nepali Specialist

Each Conformer-Lite block contains:
  - Char Embedding (96 x D) + Dual Positional Embeddings (start & end, 32 x D)
    + 40-dim structural, phonological, morphological & rule-prior projection
  - Stem Conv1D (k=5, D -> D) + GELU + Residual + LayerNorm
  - 3x Conformer-Lite Transformer Blocks:
      * Pre-LN Multi-Head Self-Attention (4 heads) + Residual
      * Pre-LN Depthwise Conv1D (k=5) + GELU + Pointwise (D -> D) + Residual
      * Pre-LN FFN (D -> DFF -> D, GELU) + Residual
  - Final LayerNorm + Dual Classification Heads (Schwa keep/drop, VA b/w)
    + learned residual rule-prior skip.

Requires ZERO external ML packages (no torch, no numpy, no onnxruntime).
Runs in <0.3 ms/word in C11 SIMD (with automatic pure-Python fallback).
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import math
import os
import struct
import tempfile
import zlib
import sys
from typing import Dict, List, Optional, Sequence, Tuple, Union

from . import neural_align as _na
from . import rules as _rules

_SQRT_2_OVER_PI = 0.7978845608028654
_LN_EPS = 1e-5
_CORE_DIR = os.path.dirname(os.path.abspath(__file__))
_DATA_DIR = os.path.join(os.path.dirname(_CORE_DIR), "data")
_DEFAULT_BUNDLE_PATH = os.path.join(_DATA_DIR, "neural_g2p_v3.b64")
_DEFAULT_ENSEMBLE_PATHS: Tuple[str, ...] = (
    os.path.join(_DATA_DIR, "neural_g2p_v2_m1.bin"),
    os.path.join(_DATA_DIR, "neural_g2p_v2_m2.bin"),
    os.path.join(_DATA_DIR, "neural_g2p_v2_m3.bin"),
)
_DEFAULT_MODEL_PATH = os.path.join(_DATA_DIR, "neural_g2p_v1.bin")
_KERNEL_SO_PATH = os.path.join(_CORE_DIR, "_neural_kernel.so")

# Calibrated asymmetric confidence margins.
# Drops (1->0) are high-consensus across Standard Nepali/loanwords; insertions
# (0->1) require high confidence (3.10, p~0.957) to prevent Sanskritized medial
# schwa over-insertion learned from raw Google Gold in native compounds (e.g.
# protecting हेरफेर=her-pher, फेरबदल=pher-badal, बोलचाल=bol-caal, खानपान=khaan-paan,
# एकदम=ek-dam, मालपोत=maal-pot, मनपर्ने=man-parne), while VA only allows b->w
# flips (margin 1.75) to catch unseen English w-loans without corrupting V9 /w/.
DEFAULT_SCHWA_DROP_MARGIN = 0.25
DEFAULT_SCHWA_INSERT_MARGIN = 3.55
DEFAULT_SCHWA_MARGIN = DEFAULT_SCHWA_INSERT_MARGIN
DEFAULT_VA_MARGIN = 1.75

# Independent vowels other than अ: a consonant immediately before these (e.g.
# सब+इन्जिनियर, एम+ए+एच) is a closed coda unless the rule engine already kept
# its schwa (unlike सह+अध्यक्ष where the following vowel is अ).
_NON_A_INDEP_VOWELS = frozenset("आइईउऊएऐओऔऋ")

# Postpositions, plurals, and closed compound second elements: when the
# deterministic rule engine already closes the host consonant (r_val == 0),
# never allow neural 0->1 schwa insertion across these boundaries (protects
# मेगावाटसम्मका, होटेलसम्मको, आइल्यान्डको, सामानहरूमा, बहादुरसिंह, अमरनाथ, मालसामान).
_NO_INSERT_EXACT_VIB = frozenset((
    "को", "का", "की", "मा", "ले", "लाई", "लाइ", "मै", "कै",
))
_NO_INSERT_PREFIX_TAILS = (
    "नाथ", "सिंह", "सामान", "सम्म", "हरू", "हरु", "भन्दा", "बाट", "देखि",
    "तिर", "तर्फ", "सँग", "संग", "बिना", "विना", "बारे", "बाहेक", "माथि", "भित्र",
    "मात्र", "मुक्त", "युक्त", "रूप", "रुप", "मारा", "क्षेत्र", "पर्ने", "पालुवा", "कोट", "घाटा",
)

# Standard Nepali grammatical verb/participle endings where final inherent /a/
# is ALWAYS retained when the deterministic rule engine keeps it (prevents
# Hindi-biased final-schwa drops like गरेन->garen, हुनेछैन->hunechain, गरेर->garer).
_NEPALI_VERB_FINAL_TAILS = (
    "\u0947\u0928", "एन", "\u0948\u0928", "\u091b",
    "\u093f\u0928", "इन", "\u0947\u0930", "एर", "\u0941\u0928", "उन",
)


def _unpack_bundle_to_cache(bundle_path: str) -> Tuple[str, ...]:
    """Decode UTF-8 ASCII zlib+base64 NSPC_EB3 bundle into a content-addressed
    temp cache directory for fast C11 SIMD loading (atomic write, thread-safe)."""
    with open(bundle_path, "r", encoding="utf-8") as f:
        b64_data = "".join(ln.strip() for ln in f if ln.strip() and not ln.startswith("#"))
    raw = zlib.decompress(base64.b64decode(b64_data))
    if raw[:8] != b"NSPC_EB3":
        raise ValueError(f"Invalid ensemble bundle magic in {bundle_path!r}")
    (n_shards,) = struct.unpack("<I", raw[8:12])
    pos = 12
    blobs: List[bytes] = []
    for _ in range(n_shards):
        (sz,) = struct.unpack("<I", raw[pos:pos + 4])
        pos += 4
        blobs.append(raw[pos:pos + sz])
        pos += sz
    digest = hashlib.sha256(raw).hexdigest()[:12]
    cache_dir = os.path.join(tempfile.gettempdir(), f"nspc_neural_v3_{digest}")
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


def _load_c_kernel():
    """Load optional C11 SIMD accelerator library via ctypes (None if unavailable)."""
    # See pure_neural_g2p: the preserved .so is Linux-only. The Python
    # fallback is portable and must be selected without loading it on Windows.
    if sys.platform != "linux":
        return None
    if not os.path.exists(_KERNEL_SO_PATH):
        return None
    try:
        lib = ctypes.CDLL(_KERNEL_SO_PATH)
        lib.nspc_net_load.argtypes = [ctypes.c_char_p]
        lib.nspc_net_load.restype = ctypes.c_void_p
        lib.nspc_net_free.argtypes = [ctypes.c_void_p]
        lib.nspc_net_free.restype = None
        lib.nspc_net_forward.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int32),
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
        ]
        lib.nspc_net_forward.restype = ctypes.c_int
        return lib
    except OSError:
        return None


_C_LIB = _load_c_kernel()


def _gelu(x: float) -> float:
    u = _SQRT_2_OVER_PI * (x + 0.044715 * x * x * x)
    return 0.5 * x * (1.0 + math.tanh(u))


def _sigmoid(x: float) -> float:
    if x >= 0.0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


def _ln_rows(X: List[List[float]], g: List[float], b: List[float], D: int) -> List[List[float]]:
    out: List[List[float]] = []
    inv_d = 1.0 / D
    for x in X:
        mu = sum(x) * inv_d
        var = sum((v - mu) * (v - mu) for v in x) * inv_d
        inv_std = 1.0 / math.sqrt(var + _LN_EPS)
        out.append([(x[c] - mu) * inv_std * g[c] + b[c] for c in range(D)])
    return out


def _linear_rows(X: List[List[float]], W_cols: List[List[float]], b: List[float]) -> List[List[float]]:
    """Y[t][o] = b[o] + dot(X[t], W_cols[o]) where W_cols[o][i] = W[i, o]."""
    out_d = len(b)
    out: List[List[float]] = []
    for x in X:
        row = [0.0] * out_d
        for o in range(out_d):
            wc = W_cols[o]
            s = b[o]
            for i, xv in enumerate(x):
                s += xv * wc[i]
            row[o] = s
        out.append(row)
    return out


def _transpose_2d(flat: List[float], in_d: int, out_d: int) -> List[List[float]]:
    """Convert row-major W[in_d, out_d] into column-major W_cols[out_d][in_d] for fast inner dots."""
    return [[flat[i * out_d + o] for i in range(in_d)] for o in range(out_d)]


class NeuralG2PModel:
    """Loaded `NSPC_NT1` Tiny Neural Character Transformer model."""

    def __init__(self, path: str = _DEFAULT_MODEL_PATH, use_c_kernel: bool = True):
        self.path = path
        self._c_lib = _C_LIB if use_c_kernel else None
        self._c_handle = None
        if self._c_lib is not None:
            handle = self._c_lib.nspc_net_load(os.fsencode(path))
            if handle:
                self._c_handle = handle
        self.backend = "c11" if self._c_handle else "python"

        with open(path, "rb") as f:
            magic = f.read(8)
            if magic != b"NSPC_NT1":
                raise ValueError(f"Invalid neural model magic in {path!r}: {magic!r}")
            hdr = struct.unpack("<10I", f.read(40))
            (
                self.version, self.D, self.H, self.DFF, self.N_LAYERS,
                self.K_CONV, self.VOCAB, self.MAX_POS, self.F_IN, self.flags,
            ) = hdr
            self.DH = self.D // self.H
            self.use_rule_priors = bool(self.flags & 1)
            self.is_int8 = bool(self.flags & 2)
            self.PAD = self.K_CONV // 2
            self._py_loaded = False
            self.n_params = 0
            (n_tensors,) = struct.unpack("<I", f.read(4))
            for _ in range(n_tensors):
                qflag = struct.unpack("<B", f.read(1))[0]
                (sz,) = struct.unpack("<I", f.read(4))
                self.n_params += sz
                if qflag:
                    f.seek(4 + sz, os.SEEK_CUR)
                else:
                    f.seek(sz * 4, os.SEEK_CUR)

        if self._c_handle is None:
            self._ensure_py_weights()

    def __del__(self):
        handle = getattr(self, "_c_handle", None)
        lib = getattr(self, "_c_lib", None)
        if handle and lib is not None:
            try:
                lib.nspc_net_free(handle)
            except Exception:
                pass
            self._c_handle = None

    def _ensure_py_weights(self):
        """Lazily load pure-Python weight tables (only when C kernel is absent or parity-tested)."""
        if self._py_loaded:
            return
        with open(self.path, "rb") as f:
            f.seek(48)  # skip magic (8) + hdr (40)
            (n_tensors,) = struct.unpack("<I", f.read(4))
            raw_tensors: List[List[float]] = []
            for _ in range(n_tensors):
                qflag = struct.unpack("<B", f.read(1))[0]
                (sz,) = struct.unpack("<I", f.read(4))
                if qflag:
                    (scale,) = struct.unpack("<f", f.read(4))
                    qvals = struct.unpack(f"<{sz}b", f.read(sz))
                    raw_tensors.append([q * scale for q in qvals])
                else:
                    vals = list(struct.unpack(f"<{sz}f", f.read(sz * 4)))
                    raw_tensors.append(vals)

        D, DFF, K, V, MP, FIN = self.D, self.DFF, self.K_CONV, self.VOCAB, self.MAX_POS, self.F_IN
        idx = 0
        def nxt():
            nonlocal idx
            t = raw_tensors[idx]
            idx += 1
            return t

        ec_flat = nxt()
        self.e_char = [ec_flat[i * D:(i + 1) * D] for i in range(V)]
        ps_flat = nxt()
        self.e_pos_s = [ps_flat[i * D:(i + 1) * D] for i in range(MP)]
        pe_flat = nxt()
        self.e_pos_e = [pe_flat[i * D:(i + 1) * D] for i in range(MP)]

        self.w_feat = _transpose_2d(nxt(), FIN, D)
        self.b_feat = nxt()

        ws_flat = nxt()
        self.w_stem = [
            _transpose_2d(ws_flat[ko * D * D:(ko + 1) * D * D], D, D)
            for ko in range(K)
        ]
        self.b_stem = nxt()
        self.ln0_g = nxt()
        self.ln0_b = nxt()

        self.blocks = []
        for _ in range(self.N_LAYERS):
            ln1_g = nxt(); ln1_b = nxt()
            wq = _transpose_2d(nxt(), D, D); bq = nxt()
            wk = _transpose_2d(nxt(), D, D); bk = nxt()
            wv = _transpose_2d(nxt(), D, D); bv = nxt()
            wo = _transpose_2d(nxt(), D, D); bo = nxt()
            ln2_g = nxt(); ln2_b = nxt()
            wdw_flat = nxt()
            w_dw = [wdw_flat[ko * D:(ko + 1) * D] for ko in range(K)]
            b_dw = nxt()
            w_pw = _transpose_2d(nxt(), D, D); b_pw = nxt()
            ln3_g = nxt(); ln3_b = nxt()
            w1 = _transpose_2d(nxt(), D, DFF); b1 = nxt()
            w2 = _transpose_2d(nxt(), DFF, D); b2 = nxt()
            self.blocks.append({
                "ln1_g": ln1_g, "ln1_b": ln1_b,
                "wq": wq, "bq": bq, "wk": wk, "bk": bk, "wv": wv, "bv": bv, "wo": wo, "bo": bo,
                "ln2_g": ln2_g, "ln2_b": ln2_b, "w_dw": w_dw, "b_dw": b_dw, "w_pw": w_pw, "b_pw": b_pw,
                "ln3_g": ln3_g, "ln3_b": ln3_b, "w1": w1, "b1": b1, "w2": w2, "b2": b2,
            })

        self.lnf_g = nxt(); self.lnf_b = nxt()
        self.w_sw = nxt(); self.b_sw = nxt()[0]
        self.w_va = nxt(); self.b_va = nxt()[0]
        self.alpha_sw = nxt()[0]
        self.alpha_va = nxt()[0]
        self._py_loaded = True

    def forward_logits_c(
        self, char_ids: List[int], feats: List[List[float]]
    ) -> Tuple[List[float], List[float]]:
        """Run C11 SIMD Conformer-Lite Transformer forward pass (~0.08 ms/word)."""
        L = len(char_ids)
        FIN = self.F_IN
        c_ids = (ctypes.c_int32 * L)(*char_ids)
        flat_feats = [v for row in feats for v in row]
        c_feats = (ctypes.c_float * (L * FIN))(*flat_feats)
        out_sw = (ctypes.c_float * L)()
        out_va = (ctypes.c_float * L)()
        rc = self._c_lib.nspc_net_forward(
            self._c_handle, L, c_ids, c_feats, out_sw, out_va
        )
        if rc != 0:
            return self.forward_logits_py(char_ids, feats)
        return list(out_sw), list(out_va)

    def forward_logits_py(
        self, char_ids: List[int], feats: List[List[float]]
    ) -> Tuple[List[float], List[float]]:
        """Pure-Python reference forward pass (zero native deps)."""
        self._ensure_py_weights()
        L = len(char_ids)
        D, H, DH, K, PAD = self.D, self.H, self.DH, self.K_CONV, self.PAD
        MP = self.MAX_POS

        if not self.use_rule_priors:
            feats_eff = [row[:12] + [0.0, 0.0] for row in feats]
        else:
            feats_eff = feats

        # 1. Input embeddings + feature linear projection
        x0 = _linear_rows(feats_eff, self.w_feat, self.b_feat)
        for t in range(L):
            cid = char_ids[t] if char_ids[t] < self.VOCAB else 1
            ec = self.e_char[cid]
            eps = self.e_pos_s[t if t < MP else MP - 1]
            epe = self.e_pos_e[(L - 1 - t) if (L - 1 - t) < MP else MP - 1]
            row = x0[t]
            for c in range(D):
                row[c] += ec[c] + eps[c] + epe[c]

        # 2. Stem Conv1D + GELU + Residual + LN0
        stem_sum: List[List[float]] = []
        for t in range(L):
            pre = list(self.b_stem)
            for ko in range(K):
                src = t + ko - PAD
                if 0 <= src < L:
                    xs = x0[src]
                    wk = self.w_stem[ko]
                    for o in range(D):
                        wco = wk[o]
                        s = pre[o]
                        for i in range(D):
                            s += xs[i] * wco[i]
                        pre[o] = s
            xt = x0[t]
            stem_sum.append([xt[o] + _gelu(pre[o]) for o in range(D)])
        h = _ln_rows(stem_sum, self.ln0_g, self.ln0_b, D)

        inv_sqrt_dh = 1.0 / math.sqrt(DH)

        # 3. Conformer-Lite Transformer Blocks
        for blk in self.blocks:
            # 3a. Pre-LN Multi-Head Self-Attention
            u1 = _ln_rows(h, blk["ln1_g"], blk["ln1_b"], D)
            Q = _linear_rows(u1, blk["wq"], blk["bq"])
            K_mat = _linear_rows(u1, blk["wk"], blk["bk"])
            V_mat = _linear_rows(u1, blk["wv"], blk["bv"])

            ctx = [[0.0] * D for _ in range(L)]
            for hd in range(H):
                h_off = hd * DH
                h_end = h_off + DH
                for i in range(L):
                    qi = Q[i][h_off:h_end]
                    scores = []
                    max_s = -1e30
                    for j in range(L):
                        kj = K_mat[j][h_off:h_end]
                        dot = sum(qi[k] * kj[k] for k in range(DH)) * inv_sqrt_dh
                        scores.append(dot)
                        if dot > max_s:
                            max_s = dot
                    exps = [math.exp(sc - max_s) for sc in scores]
                    inv_se = 1.0 / sum(exps)
                    ci = ctx[i]
                    for j in range(L):
                        a = exps[j] * inv_se
                        vj = V_mat[j]
                        for k in range(DH):
                            ci[h_off + k] += a * vj[h_off + k]
            mha_out = _linear_rows(ctx, blk["wo"], blk["bo"])
            h = [[h[t][c] + mha_out[t][c] for c in range(D)] for t in range(L)]

            # 3b. Pre-LN Depthwise Conv1D + GELU + Pointwise
            u2 = _ln_rows(h, blk["ln2_g"], blk["ln2_b"], D)
            w_dw = blk["w_dw"]
            b_dw = blk["b_dw"]
            dw_act: List[List[float]] = []
            for t in range(L):
                pre = list(b_dw)
                for ko in range(K):
                    src = t + ko - PAD
                    if 0 <= src < L:
                        us = u2[src]
                        wk = w_dw[ko]
                        for c in range(D):
                            pre[c] += us[c] * wk[c]
                dw_act.append([_gelu(v) for v in pre])
            pw_out = _linear_rows(dw_act, blk["w_pw"], blk["b_pw"])
            h = [[h[t][c] + pw_out[t][c] for c in range(D)] for t in range(L)]

            # 3c. Pre-LN FFN
            u3 = _ln_rows(h, blk["ln3_g"], blk["ln3_b"], D)
            ff1 = _linear_rows(u3, blk["w1"], blk["b1"])
            ff1_act = [[_gelu(v) for v in row] for row in ff1]
            ff2 = _linear_rows(ff1_act, blk["w2"], blk["b2"])
            h = [[h[t][c] + ff2[t][c] for c in range(D)] for t in range(L)]

        # 4. Final LN + Dual Heads + Residual Rule Skip
        yf = _ln_rows(h, self.lnf_g, self.lnf_b, D)
        a_sw = self.alpha_sw if self.use_rule_priors else 0.0
        a_va = self.alpha_va if self.use_rule_priors else 0.0
        logit_sw: List[float] = []
        logit_va: List[float] = []
        for t in range(L):
            yt = yf[t]
            ls = self.b_sw + sum(yt[c] * self.w_sw[c] for c in range(D))
            lv = self.b_va + sum(yt[c] * self.w_va[c] for c in range(D))
            if self.use_rule_priors:
                ls += a_sw * feats_eff[t][12]
                lv += a_va * feats_eff[t][13]
            logit_sw.append(ls)
            logit_va.append(lv)
        return logit_sw, logit_va

    def forward_logits(
        self, char_ids: List[int], feats: List[List[float]]
    ) -> Tuple[List[float], List[float]]:
        """Run Conformer-Lite Transformer forward pass (C11 if loaded, else pure Python)."""
        if self._c_handle is not None:
            return self.forward_logits_c(char_ids, feats)
        return self.forward_logits_py(char_ids, feats)

    def refine_rule_phones(
        self,
        word: str,
        rule_tokens: List[str],
        schwa_override_margin: Optional[float] = None,
        va_override_margin: float = DEFAULT_VA_MARGIN,
        schwa_drop_margin: float = DEFAULT_SCHWA_DROP_MARGIN,
        schwa_insert_margin: float = DEFAULT_SCHWA_INSERT_MARGIN,
    ) -> Tuple[List[str], Dict[str, object]]:
        """Refine already-computed deterministic rule phones using the Tiny Neural Transformer.

        Guarantees zero consonant hallucination: ONLY inherent schwa keep/drop slots and
        व (b vs w) slots can be flipped, and only when |logit| >= calibrated margin.
        """
        return _refine_with_predictor(
            self,
            word,
            rule_tokens,
            schwa_override_margin=schwa_override_margin,
            va_override_margin=va_override_margin,
            schwa_drop_margin=schwa_drop_margin,
            schwa_insert_margin=schwa_insert_margin,
        )

    def phonemize_word(
        self,
        word: str,
        schwa_override_margin: Optional[float] = None,
        va_override_margin: float = DEFAULT_VA_MARGIN,
        eval_mode: str = "NORMAL",
        schwa_drop_margin: float = DEFAULT_SCHWA_DROP_MARGIN,
        schwa_insert_margin: float = DEFAULT_SCHWA_INSERT_MARGIN,
    ) -> Tuple[List[str], Dict[str, object]]:
        """Run rule skeleton + Tiny Neural Transformer decisions -> canonical phones + metadata."""
        rule_tokens, _tags, _steps = _rules.g2p(word, eval_mode=eval_mode)
        return self.refine_rule_phones(
            word,
            rule_tokens,
            schwa_override_margin=schwa_override_margin,
            va_override_margin=va_override_margin,
            schwa_drop_margin=schwa_drop_margin,
            schwa_insert_margin=schwa_insert_margin,
        )


def _refine_with_predictor(
    predictor: Union["NeuralG2PModel", "NeuralG2PEnsemble"],
    word: str,
    rule_tokens: List[str],
    schwa_override_margin: Optional[float] = None,
    va_override_margin: float = DEFAULT_VA_MARGIN,
    schwa_drop_margin: float = DEFAULT_SCHWA_DROP_MARGIN,
    schwa_insert_margin: float = DEFAULT_SCHWA_INSERT_MARGIN,
) -> Tuple[List[str], Dict[str, object]]:
    """Shared deterministic-aligned neural slot refinement for single models and ensembles."""
    s, units = _na.extract_char_units(word)
    if not s or len(s) > _na.MAX_WORD_LEN or not rule_tokens:
        return rule_tokens, {"used_neural": False, "reason": "len_fallback"}
    r_al = _na.align_units_to_phones(units, rule_tokens)
    if r_al is None:
        return rule_tokens, {"used_neural": False, "reason": "align_fallback"}
    r_sw, r_va = r_al
    if not r_sw and not r_va:
        return rule_tokens, {
            "used_neural": False,
            "reason": "no_decision_slots",
            "flips_schwa": 0,
            "flips_va": 0,
        }
    # Mirror rules.py spelling neutralizations: -लाइ == -लाई and -विना == -बिना
    # so neural features never diverge on orthographic spelling variants.
    feat_word = word
    if len(feat_word) > 3 and feat_word.endswith("लाइ"):
        feat_word = feat_word[:-3] + "लाई"
    elif len(feat_word) > 4 and feat_word.endswith("विना"):
        feat_word = feat_word[:-4] + "बिना"
    s_feat, _ = _na.extract_char_units(feat_word)
    if len(s_feat) != len(s):
        s_feat = s

    char_ids, feats = _na.build_char_features(
        s_feat, r_sw, r_va, use_rule_priors=predictor.use_rule_priors
    )
    logit_sw, logit_va = predictor.forward_logits(char_ids, feats)

    m_drop = schwa_drop_margin if schwa_override_margin is None else schwa_override_margin
    m_ins = schwa_insert_margin if schwa_override_margin is None else schwa_override_margin

    pred_sw: Dict[int, int] = {}
    flips_sw = 0
    last_sw_idx = max(r_sw.keys()) if r_sw else -1
    keep_verb_final = (last_sw_idx >= 0) and s.endswith(_NEPALI_VERB_FINAL_TAILS)
    for cidx, r_val in r_sw.items():
        lg = logit_sw[cidx]
        p_val = 1 if lg >= 0.0 else 0
        # Monosyllable vowel guard: never drop the sole vowel of <=2-char particles (त, न, छ)
        if len(s) <= 2 and r_val == 1 and p_val == 0:
            p_val = 1
        # Standard Nepali verb-final schwa guard (-ेन/-एन/-िन/-इन/-ेर/-एर/-ुन/-उन)
        elif keep_verb_final and cidx == last_sw_idx and r_val == 1 and p_val == 0:
            p_val = 1
        # Conjunct-र guard: never drop schwa on ्+र (राष्ट्रविरोधी, केन्द्रबिन्दु)
        # unless followed by य (ट्रयाक/ग्र्याजुएट), which rules already handle.
        elif (
            r_val == 1
            and p_val == 0
            and cidx >= 2
            and s[cidx] == "र"
            and s[cidx - 1] == "\u094d"
            and not (cidx + 1 < len(s) and s[cidx + 1] == "य")
        ):
            p_val = 1
        elif p_val != r_val:
            marg = m_drop if r_val == 1 else m_ins
            if abs(lg) < marg:
                p_val = r_val
        # Do not insert a new schwa (0 -> 1) immediately before a non-अ
        # independent vowel (protects compounds like सबइन्जिनियर, एमएएच),
        # across postposition/plural/closed-compound boundaries, at the midpoint
        # of an exact reduplication X+X (टोलटोल), or on एक+X compounds other
        # than एकत* (protects एकठाउँ, एकसाता, एकनासे, एकछत्र, एकदम).
        if r_val == 0 and p_val == 1 and (cidx + 1) < len(s):
            rest_tail = s[cidx + 1:]
            is_exact_redup_mid = (
                len(s) >= 4
                and len(s) % 2 == 0
                and cidx == (len(s) // 2) - 1
                and s[:len(s) // 2] == s[len(s) // 2:]
            )
            is_ek_compound = (
                cidx == 1
                and s.startswith("एक")
                and not s.startswith(("एकता", "एकत्व"))
            )
            if (
                s[cidx + 1] in _NON_A_INDEP_VOWELS
                or rest_tail in _NO_INSERT_EXACT_VIB
                or rest_tail.startswith(_NO_INSERT_PREFIX_TAILS)
                or is_exact_redup_mid
                or is_ek_compound
            ):
                p_val = 0
        if p_val != r_val:
            flips_sw += 1
        pred_sw[cidx] = p_val

    pred_va: Dict[int, int] = {}
    flips_va = 0
    for cidx, r_val in r_va.items():
        lg = logit_va[cidx]
        p_val = 1 if lg >= 0.0 else 0
        # Deterministic V9 व (b/w) has 99.87% precision on Gold with zero false /w/s.
        # Block neural w -> b flips (Google Gold artifacts like सेवाहरू->sebaaharu,
        # परेवादिन->parebaadin, अज्ञातवास->agyaatbaas), while keeping b -> w to
        # catch unseen English w-loans.
        if r_val == 1 and p_val == 0:
            p_val = 1
        elif p_val != r_val and abs(lg) < va_override_margin:
            p_val = r_val
        if p_val != r_val:
            flips_va += 1
        pred_va[cidx] = p_val

    if flips_sw == 0 and flips_va == 0:
        return rule_tokens, {
            "used_neural": True,
            "changed": False,
            "rule_phones": rule_tokens,
            "flips_schwa": 0,
            "flips_va": 0,
            "schwa_probs": {cidx: round(_sigmoid(logit_sw[cidx]), 4) for cidx in r_sw},
            "va_probs": {cidx: round(_sigmoid(logit_va[cidx]), 4) for cidx in r_va},
        }

    patched = _na.apply_decisions_to_rule_phones(units, rule_tokens, pred_sw, pred_va)
    if patched is None:
        return rule_tokens, {"used_neural": False, "reason": "patch_fallback"}
    return patched, {
        "used_neural": True,
        "changed": patched != rule_tokens,
        "rule_phones": rule_tokens,
        "flips_schwa": flips_sw,
        "flips_va": flips_va,
        "schwa_probs": {cidx: round(_sigmoid(logit_sw[cidx]), 4) for cidx in r_sw},
        "va_probs": {cidx: round(_sigmoid(logit_va[cidx]), 4) for cidx in r_va},
    }


class NeuralG2PEnsemble:
    """Logit-averaged ensemble of `NSPC_NT1` Conformer-Lite neural G2P models."""

    def __init__(
        self,
        paths: Sequence[str] = _DEFAULT_ENSEMBLE_PATHS,
        weights: Optional[Sequence[float]] = None,
        use_c_kernel: bool = True,
    ):
        self.paths = tuple(paths)
        if not self.paths:
            raise ValueError("NeuralG2PEnsemble requires at least one model path")
        self.models: List[NeuralG2PModel] = [
            NeuralG2PModel(p, use_c_kernel=use_c_kernel) for p in self.paths
        ]
        if weights is None:
            w = [1.0 / len(self.models)] * len(self.models)
        else:
            s = float(sum(weights))
            w = [float(x) / s for x in weights]
        self.weights = tuple(w)
        self.path = self.paths[0]
        self.version = 3
        self.is_int8 = all(m.is_int8 for m in self.models)
        self.use_rule_priors = all(m.use_rule_priors for m in self.models)
        self.n_params = sum(m.n_params for m in self.models)
        self.total_bytes = sum(os.path.getsize(p) for p in self.paths)
        self.backend = "c11" if all(m.backend == "c11" for m in self.models) else "python"

    def forward_logits_c(
        self, char_ids: List[int], feats: List[List[float]]
    ) -> Tuple[List[float], List[float]]:
        L = len(char_ids)
        avg_sw = [0.0] * L
        avg_va = [0.0] * L
        for w, m in zip(self.weights, self.models):
            sw, va = m.forward_logits_c(char_ids, feats)
            for t in range(L):
                avg_sw[t] += w * sw[t]
                avg_va[t] += w * va[t]
        return avg_sw, avg_va

    def forward_logits_py(
        self, char_ids: List[int], feats: List[List[float]]
    ) -> Tuple[List[float], List[float]]:
        L = len(char_ids)
        avg_sw = [0.0] * L
        avg_va = [0.0] * L
        for w, m in zip(self.weights, self.models):
            sw, va = m.forward_logits_py(char_ids, feats)
            for t in range(L):
                avg_sw[t] += w * sw[t]
                avg_va[t] += w * va[t]
        return avg_sw, avg_va

    def forward_logits(
        self, char_ids: List[int], feats: List[List[float]]
    ) -> Tuple[List[float], List[float]]:
        L = len(char_ids)
        avg_sw = [0.0] * L
        avg_va = [0.0] * L
        for w, m in zip(self.weights, self.models):
            sw, va = m.forward_logits(char_ids, feats)
            for t in range(L):
                avg_sw[t] += w * sw[t]
                avg_va[t] += w * va[t]
        return avg_sw, avg_va

    def refine_rule_phones(
        self,
        word: str,
        rule_tokens: List[str],
        schwa_override_margin: Optional[float] = None,
        va_override_margin: float = DEFAULT_VA_MARGIN,
        schwa_drop_margin: float = DEFAULT_SCHWA_DROP_MARGIN,
        schwa_insert_margin: float = DEFAULT_SCHWA_INSERT_MARGIN,
    ) -> Tuple[List[str], Dict[str, object]]:
        return _refine_with_predictor(
            self,
            word,
            rule_tokens,
            schwa_override_margin=schwa_override_margin,
            va_override_margin=va_override_margin,
            schwa_drop_margin=schwa_drop_margin,
            schwa_insert_margin=schwa_insert_margin,
        )

    def phonemize_word(
        self,
        word: str,
        schwa_override_margin: Optional[float] = None,
        va_override_margin: float = DEFAULT_VA_MARGIN,
        eval_mode: str = "NORMAL",
        schwa_drop_margin: float = DEFAULT_SCHWA_DROP_MARGIN,
        schwa_insert_margin: float = DEFAULT_SCHWA_INSERT_MARGIN,
    ) -> Tuple[List[str], Dict[str, object]]:
        rule_tokens, _tags, _steps = _rules.g2p(word, eval_mode=eval_mode)
        return self.refine_rule_phones(
            word,
            rule_tokens,
            schwa_override_margin=schwa_override_margin,
            va_override_margin=va_override_margin,
            schwa_drop_margin=schwa_drop_margin,
            schwa_insert_margin=schwa_insert_margin,
        )


import threading as _threading

_CACHED_MODEL: Optional[Union[NeuralG2PModel, NeuralG2PEnsemble]] = None
_MODEL_LOCK = _threading.Lock()


def default_model(
    path: Optional[str] = None,
) -> Optional[Union[NeuralG2PModel, NeuralG2PEnsemble]]:
    """Return thread-safe cached default neural G2P model/ensemble if present on disk."""
    global _CACHED_MODEL
    if path is not None:
        return NeuralG2PModel(path)
    if _CACHED_MODEL is None:
        with _MODEL_LOCK:
            if _CACHED_MODEL is None:
                if os.path.exists(_DEFAULT_BUNDLE_PATH):
                    shard_paths = _unpack_bundle_to_cache(_DEFAULT_BUNDLE_PATH)
                    _CACHED_MODEL = NeuralG2PEnsemble(shard_paths)
                elif all(os.path.exists(p) for p in _DEFAULT_ENSEMBLE_PATHS):
                    _CACHED_MODEL = NeuralG2PEnsemble(_DEFAULT_ENSEMBLE_PATHS)
                elif os.path.exists(_DEFAULT_MODEL_PATH):
                    _CACHED_MODEL = NeuralG2PModel(_DEFAULT_MODEL_PATH)
    return _CACHED_MODEL


def is_enabled() -> bool:
    """Opt-in only. The ordinary NSPC pipeline is deterministic by default.

    ``use_neural=True`` is a separate direct API selection in lexicon.py.
    NSPC_DISABLE_NEURAL=1 remains a hard disable in both modes.
    """
    disabled = os.environ.get("NSPC_DISABLE_NEURAL", "").strip().lower()
    if disabled in ("1", "true", "yes", "on"):
        return False
    enabled = os.environ.get("NSPC_ENABLE_NEURAL", "").strip().lower()
    return enabled in ("1", "true", "yes", "on")


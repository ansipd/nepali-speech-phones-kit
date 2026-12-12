# -*- coding: utf-8 -*-
"""
nspc/core/pure_neural_subword.py
=====================================================================
Purely unsupervised Unigram-LM subword tokenizer (SentencePiece-style)
for Nepali Devanagari words.

ZERO phonological rules, ZERO pronunciation lexicons, ZERO labeled phones.
Trained exclusively on raw unlabeled Devanagari word strings to discover
recurring orthographic morphemes/stems and provide 8 subword-boundary
geometry features per character to the Pure Neural Conformer G2P.
"""
from __future__ import annotations

import math
import os
import threading
from collections import Counter
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

NUM_SUBWORD_FEATURES = 8
MAX_PIECE_LEN = 12
_DEFAULT_SUBWORD_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "pure_neural_subwords_v1.tsv",
)

# Devanagari combining marks that should not start an independent subword piece
# (matras, virama, anusvara, chandrabindu, visarga, nukta).
_COMBINING = frozenset(
    "\u0901\u0902\u0903\u093c\u093e\u093f\u0940\u0941\u0942\u0943\u0944"
    "\u0945\u0947\u0948\u0949\u094b\u094c\u094d"
)


class UnsupervisedSubwordModel:
    """Compact Unigram-LM Viterbi subword segmenter for Devanagari strings."""

    def __init__(self, piece_logp: Dict[str, float], unk_logp: float = -14.0):
        self.piece_logp = piece_logp
        self.unk_logp = unk_logp
        self.max_len = max((len(k) for k in piece_logp), default=1)
        self.min_logp = min(piece_logp.values(), default=-12.0)
        self.max_logp = max(piece_logp.values(), default=-2.0)

    def segment_spans(self, word: str) -> List[Tuple[int, int, float]]:
        """Viterbi segmentation returning [(start, end, logp), ...].

        Never splits immediately before a Devanagari combining mark (matra/virama/
        anusvara) unless unavoidable, keeping orthographic aksharas intact.
        """
        n = len(word)
        if n == 0:
            return []
        neg_inf = -1e18
        dp = [neg_inf] * (n + 1)
        back: List[Tuple[int, float]] = [(0, self.unk_logp)] * (n + 1)
        dp[0] = 0.0

        plp = self.piece_logp
        mlen = self.max_len
        unk = self.unk_logp

        for i in range(n):
            base = dp[i]
            if base <= neg_inf * 0.5:
                continue
            # Avoid starting a non-initial piece on a combining mark (keeps aksharas valid)
            if i > 0 and word[i] in _COMBINING:
                # Fallback single-char advance only if unreachable otherwise
                cand = base + unk - 4.0
                if cand > dp[i + 1]:
                    dp[i + 1] = cand
                    back[i + 1] = (i, unk)
                continue

            end_lim = min(n, i + mlen)
            # Single character fallback (always allowed)
            ch_lp = plp.get(word[i : i + 1], unk)
            # Penalize splitting right before a virama/matra so akshara stays grouped
            pen1 = -3.0 if (i + 1 < n and word[i + 1] in _COMBINING) else 0.0
            if base + ch_lp + pen1 > dp[i + 1]:
                dp[i + 1] = base + ch_lp + pen1
                back[i + 1] = (i, ch_lp)

            for j in range(i + 2, end_lim + 1):
                # Do not cut right before a combining mark or right after a virama
                if j < n and word[j] in _COMBINING:
                    continue
                if word[j - 1] == "\u094d":
                    continue
                sub = word[i:j]
                lp = plp.get(sub)
                if lp is not None:
                    # Mild length preference against trivial 1-char splits
                    score = base + lp
                    if score > dp[j]:
                        dp[j] = score
                        back[j] = (i, lp)

        # Backtrack
        spans: List[Tuple[int, int, float]] = []
        pos = n
        while pos > 0:
            prev, lp = back[pos]
            if prev >= pos:
                spans.append((pos - 1, pos, unk))
                pos -= 1
            else:
                spans.append((prev, pos, lp))
                pos = prev
        spans.reverse()
        return spans

    def segment(self, word: str) -> List[str]:
        return [word[a:b] for a, b, _ in self.segment_spans(word)]

    def char_features(self, word: str) -> List[List[float]]:
        """Return 8 unsupervised subword-boundary features for each char in `word`."""
        n = len(word)
        if n == 0:
            return []
        spans = self.segment_spans(word)
        num_p = len(spans)
        num_p_norm = min(num_p, 6) / 6.0
        lp_span = max(self.max_logp - self.min_logp, 1.0)

        feats: List[List[float]] = [[0.0] * NUM_SUBWORD_FEATURES for _ in range(n)]
        for pidx, (a, b, lp) in enumerate(spans):
            plen = b - a
            plen_norm = min(plen, 10) / 10.0
            pidx_norm = pidx / max(num_p - 1, 1) if num_p > 1 else 0.0
            lp_norm = max(0.0, min(1.0, (lp - self.min_logp) / lp_span))
            is_multi = 1.0 if num_p > 1 else 0.0
            for pos in range(a, b):
                is_start = 1.0 if pos == a else 0.0
                is_end = 1.0 if pos == b - 1 else 0.0
                # Exact morpheme/compound seam indicators:
                # seam_after = 1 on the last char of a non-final piece (critical for schwa!)
                seam_after = 1.0 if (pos == b - 1 and pidx < num_p - 1) else 0.0
                # seam_before = 1 on the first char of a non-initial piece
                seam_before = 1.0 if (pos == a and pidx > 0) else 0.0
                feats[pos] = [
                    is_start,
                    is_end,
                    seam_after,
                    seam_before,
                    plen_norm,
                    num_p_norm,
                    pidx_norm * is_multi,
                    lp_norm,
                ]
        return feats

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"#NSPC_SUBWORD1\t{self.unk_logp:.6f}\n")
            for piece, lp in sorted(self.piece_logp.items(), key=lambda x: (-x[1], x[0])):
                fh.write(f"{piece}\t{lp:.6f}\n")

    @classmethod
    def load(cls, path: str) -> "UnsupervisedSubwordModel":
        piece_logp: Dict[str, float] = {}
        unk_logp = -14.0
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.rstrip("\n")
                if not line:
                    continue
                if line.startswith("#NSPC_SUBWORD1\t"):
                    unk_logp = float(line.split("\t")[1])
                    continue
                if line.startswith("#"):
                    continue
                parts = line.split("\t")
                if len(parts) >= 2:
                    piece_logp[parts[0]] = float(parts[1])
        return cls(piece_logp, unk_logp=unk_logp)


def train_unsupervised_subwords(
    raw_words: Iterable[str],
    vocab_size: int = 4500,
    min_count: int = 4,
    em_iters: int = 4,
) -> UnsupervisedSubwordModel:
    """Train a purely unsupervised Unigram-LM subword model from raw Devanagari words.

    Uses zero labels and zero rules: only counts valid akshara-aligned substrings,
    runs Viterbi EM re-estimation, and prunes to `vocab_size` highest-utility pieces.
    """
    word_counts: Counter[str] = Counter()
    for w in raw_words:
        w = w.strip()
        if w:
            word_counts[w] += 1

    # 1) Seed candidate pieces: all single chars + frequent akshara-aligned substrings
    sub_counts: Counter[str] = Counter()
    char_counts: Counter[str] = Counter()
    for w, cnt in word_counts.items():
        n = len(w)
        for ch in w:
            char_counts[ch] += cnt
        # Whole word (if reasonable length) is a strong candidate stem when frequent
        for i in range(n):
            if i > 0 and w[i] in _COMBINING:
                continue
            lim = min(n, i + MAX_PIECE_LEN)
            for j in range(i + 2, lim + 1):
                if j < n and w[j] in _COMBINING:
                    continue
                if w[j - 1] == "\u094d":
                    continue
                # Slight bonus for prefix/suffix/whole-word aligned substrings
                bonus = cnt * (2 if (i == 0 or j == n) else 1)
                sub_counts[w[i:j]] += bonus

    # Keep top seed pieces (~2.5x target vocab) + all observed single characters
    seed_limit = int(vocab_size * 2.5)
    kept: Dict[str, float] = {}
    for ch, c in char_counts.items():
        kept[ch] = float(c)
    for sub, c in sub_counts.most_common(seed_limit):
        if c < min_count:
            break
        kept[sub] = float(c)

    def _normalize(counts: Dict[str, float]) -> Dict[str, float]:
        tot = sum(counts.values()) + 1.0
        return {k: math.log((v + 0.5) / tot) for k, v in counts.items()}

    piece_logp = _normalize(kept)
    unk_logp = min(piece_logp.values(), default=-12.0) - 3.0
    model = UnsupervisedSubwordModel(piece_logp, unk_logp=unk_logp)

    # 2) Viterbi EM iterations with gradual pruning down to `vocab_size`
    words_list = list(word_counts.items())
    for it in range(em_iters):
        usage: Counter[str] = Counter()
        for w, cnt in words_list:
            for a, b, _ in model.segment_spans(w):
                usage[w[a:b]] += cnt

        # Keep all single chars + top multi-char pieces by usage * (len - 1)^0.35
        target_sz = vocab_size if it == em_iters - 1 else int(
            vocab_size + (seed_limit - vocab_size) * (1.0 - (it + 1) / em_iters)
        )
        new_counts: Dict[str, float] = {}
        for ch, c in char_counts.items():
            new_counts[ch] = float(max(usage.get(ch, 0), 1))
        multi = [
            (p, float(c) * ((len(p) - 1) ** 0.25))
            for p, c in usage.items()
            if len(p) >= 2 and c >= 2
        ]
        multi.sort(key=lambda x: -x[1])
        for p, _score in multi[: max(0, target_sz - len(new_counts))]:
            new_counts[p] = float(usage[p])

        piece_logp = _normalize(new_counts)
        unk_logp = min(piece_logp.values(), default=-12.0) - 3.0
        model = UnsupervisedSubwordModel(piece_logp, unk_logp=unk_logp)

    return model


_CACHED_SW: Optional[UnsupervisedSubwordModel] = None
_SW_LOCK = threading.Lock()


def default_subword_model(path: Optional[str] = None) -> Optional[UnsupervisedSubwordModel]:
    global _CACHED_SW
    if path is not None:
        return UnsupervisedSubwordModel.load(path)
    if _CACHED_SW is None:
        with _SW_LOCK:
            if _CACHED_SW is None and os.path.exists(_DEFAULT_SUBWORD_PATH):
                _CACHED_SW = UnsupervisedSubwordModel.load(_DEFAULT_SUBWORD_PATH)
    return _CACHED_SW

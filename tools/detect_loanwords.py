# -*- coding: utf-8 -*-
"""Ranked English-loanword DETECTOR — a queue mechanism, never a rule.

Owner doctrine (2026-11-06/07): English loans are transliterated, and loan
material gets **one governed lexicon row per word**. No systemic loan rule.
What *is* needed is a reliable way to FIND loan words so they can be heard and
pinned. This module supplies that; it never changes a pronunciation.

Why a learned detector and not an orthographic rule
--------------------------------------------------
Measured 2026-11-07 over the 5,501 `is_loanword` rows: 120 of 334
(consonant, following-character) Devanagari contexts have BOTH "keep schwa"
and "drop schwa" outcomes, so any spelling-only rule makes >= 415 wrong
decisions (5.6 %). Even a richer feature set (position, length, halant, loan
markers) still leaves 111 ambiguous combinations / 184 errors (2.5 %).
Broad hand-written signals are worse: they flagged 1,372 of 3,684 Gold words
(37 %), mostly ordinary Nepali. Full write-up:
D:\\nspc_output\\20261107_loan_schwa_verdict.md.

Model
-----
Pure-Python character 2/3-gram Bernoulli Naive Bayes, no third-party
dependencies, fully deterministic. Positives = `is_loanword` rows in the
packaged lexicon. Negatives = owner-verified Gold words not tagged as loans.

HONEST CAVEAT: a few Gold words are themselves English loans that were never
tagged `is_loanword` (इन्टरनेट, इन्डेक्स, कन्टेन्ट, ...). They sit in the
negative set, so the reported precision is a LOWER BOUND — most measured
"false positives" are real loans. Nothing here rewrites those labels.

5-fold cross-validation (5,579 positives / 3,681 negatives) at the default
threshold 6.0:
    precision 93.6 %, recall 94.8 %
At threshold 14.0 (precision-first queue):
    precision 95.5 %, recall 83.0 %
(Re-measured 2026-11-08 after 62 owner-ruled loan-join rows were appended to
the lexicon. Earlier: 5,517 positives -> 93.7 % / 94.8 % and 95.5 % / 83.1 %;
5,501 -> 93.5 % / 95.2 % and 95.5 % / 83.1 %; 5,506 -> 93.6 % / 95.0 % and
95.6 % / 83.2 %. The added rows barely move either operating point.)

Usage
-----
    python tools/detect_loanwords.py --self-test
    python tools/detect_loanwords.py --words audit/corpus_latest.txt \
        --threshold 14 --out D:/nspc_output/loan_candidates.tsv --top 500
    python tools/detect_loanwords.py --score सोफ्टबैंक

Output columns: word, score, decision. Scores are log-odds; higher = more
loan-like. A candidate is a WORD TO REVIEW, not a pronunciation verdict.
"""
import argparse
import collections
import io
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

LEXICON = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
HAL = "\u094d"
DEFAULT_THRESHOLD = 6.0
ALPHA = 0.4
SEED = 20261107


def _positives(path=LEXICON):
    out, all_words = set(), set()
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            all_words.add(p[0])
            if len(p) >= 12 and p[4] == "is_loanword":
                out.add(p[0])
    return sorted(out), all_words


def _gold_words(path=GOLD):
    out = set()
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            # col 0 is a DIGIT for data rows; a bare header would over-count by 1
            if p and p[0].isdigit() and len(p) > 2:
                out.add(p[1])
    return out


def feats(word):
    """Deterministic orthographic features. No pronunciation input."""
    s = "#" + word + "#"
    out = []
    for n in (2, 3):
        out.extend(s[i:i + n] for i in range(len(s) - n + 1))
    out.append("HAL:%d" % min(word.count(HAL), 3))
    out.append("LEN:%d" % min(len(word), 12))
    return set(out)


class LoanDetector(object):
    """Fit on packaged evidence, then score arbitrary Devanagari words."""

    def __init__(self, lexicon_path=LEXICON, gold_path=GOLD, alpha=ALPHA):
        self.lexicon_path = lexicon_path
        self.gold_path = gold_path
        self.alpha = alpha
        self.pos, self.all_lexicon_words = _positives(lexicon_path)
        self.neg = sorted(_gold_words(gold_path) - set(self.pos))
        self.model = None

    def fit(self, pairs=None):
        if pairs is None:
            pairs = [(w, 1) for w in self.pos] + [(w, 0) for w in self.neg]
        cp, cn = collections.Counter(), collections.Counter()
        npos = nneg = 0
        for word, label in pairs:
            f = feats(word)
            if label:
                npos += 1
                cp.update(f)
            else:
                nneg += 1
                cn.update(f)
        self.model = (cp, cn, npos, nneg)
        return self

    def score(self, word):
        if self.model is None:
            self.fit()
        cp, cn, npos, nneg = self.model
        a = self.alpha
        f = feats(word)
        lp = math.log(npos + 1) - math.log(npos + nneg + 2)
        ln = math.log(nneg + 1) - math.log(npos + nneg + 2)
        for x in f:
            lp += math.log((cp[x] + a) / (npos + 2 * a))
            ln += math.log((cn[x] + a) / (nneg + 2 * a))
            lp -= math.log((npos - cp[x] + a) / (npos + 2 * a))
            ln -= math.log((nneg - cn[x] + a) / (nneg + 2 * a))
        return lp - ln

    def detect(self, words, threshold=DEFAULT_THRESHOLD):
        """Return [(word, score)] above threshold, highest score first."""
        hits = [(w, self.score(w)) for w in words]
        return sorted((h for h in hits if h[1] >= threshold),
                      key=lambda h: (-h[1], h[0]))

    def cross_validate(self, folds=5, threshold=DEFAULT_THRESHOLD):
        """Deterministic stratified-ish k-fold; returns a metrics dict."""
        pos = list(self.pos)
        neg = list(self.neg)
        random.Random(SEED).shuffle(pos)
        random.Random(SEED).shuffle(neg)
        P = [pos[i::folds] for i in range(folds)]
        N = [neg[i::folds] for i in range(folds)]
        tp = fp = fn = tn = 0
        for k in range(folds):
            pairs = [(w, 1) for i, f in enumerate(P) if i != k for w in f]
            pairs += [(w, 0) for i, f in enumerate(N) if i != k for w in f]
            self.fit(pairs)
            for w in P[k]:
                if self.score(w) >= threshold:
                    tp += 1
                else:
                    fn += 1
            for w in N[k]:
                if self.score(w) >= threshold:
                    fp += 1
                else:
                    tn += 1
        self.fit()  # restore the full-data model
        return {
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / float(max(1, tp + fp)),
            "recall": tp / float(max(1, tp + fn)),
            "threshold": threshold,
        }


def _read_words(path):
    words = []
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            ln = ln.rstrip("\n")
            if not ln or ln.startswith("#"):
                continue
            words.append(ln.split("\t")[0])
    return words


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--words", help="word list (one per line, or word<TAB>count)")
    ap.add_argument("--out", help="write ranked word<TAB>score<TAB>decision TSV")
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    ap.add_argument("--top", type=int, default=0, help="0 = all")
    ap.add_argument("--score", help="score a single word and exit")
    ap.add_argument("--self-test", action="store_true", help="5-fold CV")
    args = ap.parse_args(argv)

    det = LoanDetector().fit()
    if args.score:
        print("%s\t%.2f" % (args.score, det.score(args.score)))
        return 0
    if args.self_test:
        print("positives=%d negatives=%d" % (len(det.pos), len(det.neg)))
        print("thr\tTP\tFP\tFN\tprecision\trecall")
        for thr in (0, 2, 4, 6, 8, 10, 14):
            m = det.cross_validate(threshold=thr)
            print("%d\t%d\t%d\t%d\t%.3f\t%.3f" % (
                thr, m["tp"], m["fp"], m["fn"],
                m["precision"], m["recall"]))
        det.fit()
        return 0
    if not args.words:
        ap.error("--words, --score or --self-test is required")
    words = _read_words(args.words)
    hits = det.detect(words, args.threshold)
    if args.top:
        hits = hits[:args.top]
    lines = ["word\tscore\tdecision"]
    for w, s in hits:
        lines.append("%s\t%.2f\tREVIEW" % (w, s))
    text = "\n".join(lines) + "\n"
    if args.out:
        with io.open(args.out, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        print("wrote %d candidates to %s" % (len(hits), args.out))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

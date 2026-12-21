# -*- coding: utf-8 -*-
"""Build a frozen, *blind* held-out set for honest out-of-sample measurement.

Why this exists
---------------
Gold is 100 % by construction: those words are pinned into the engine. The
"unseen" number is a Silver benchmark and Silver disagrees with itself (see
``audit/loop/HIFREQ_REVIEW_20261205.md``). Neither can tell us how the rules do
on text a human has never touched. The 2026-12-05 external review called a
native-verified held-out set the single highest-value missing instrument.

This tool produces two sheets:

  HELDOUT_WORDS.tsv   High-frequency corpus words that are NOT in Gold and NOT
                      in the governed lexicon. The rules alone decide their
                      reading, so they are a real out-of-sample test. The owner
                      verifies each by ear. They must never be pinned later.

  HELDOUT_AREAS.tsv   Constructed probes for the weak areas named in the
                      review: dates, phone numbers, abbreviations, code
                      switching, colloquial speech and quantities.

Blindness contract
------------------
The ear sheets carry **no engine reading**. Engine readings go to a separate
``<sheet>.engine.tsv`` sidecar that the reviewer does not open while filling
``ear_phones``. Otherwise the reviewer anchors on the engine and the test stops
measuring anything. ``tools/score_heldout.py`` checks this.

Determinism
-----------
A fixed seed, a frozen frequency baseline and stable sorting make the sheets
reproducible. The frozen hash of the ``item`` column is written to
``<sheet>.sha256`` and guarded by ``tests/test_heldout_protocol.py``.
"""
import argparse
import hashlib
import io
import json
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

FREQ = os.path.join(ROOT, "audit", "corpus_freq_baseline_20261106.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
OUT_DIR = os.path.join(ROOT, "audit", "heldout")

DEFAULT_BANDS = (500, 1000, 5000, 10000)
SEED = 20261205

# A leading matra / anusvara / virama means the crawler split a word at a
# sentence boundary; those fragments are noise, not lexical items.
_BAD_START = set(
    "\u0901\u0902\u0903\u093e\u093f\u0940\u0941\u0942\u0943\u0947\u0948"
    "\u094b\u094c\u094d\u090b\u0962\u0963\u200c\u200d"
)
_DEVA = re.compile(r"^[\u0900-\u097F]+$")
_DIGIT = re.compile(r"^[०-९0-9]+$")


def _plausible_word(w):
    """Filter crawler fragments so the ear sheet contains real words only."""
    if not (2 <= len(w) <= 30):
        return False
    if w[0] in _BAD_START:
        return False
    if not _DEVA.match(w):
        return False
    if _DIGIT.match(w):
        return False
    # At least one syllable-bearing character (independent vowel or matra or
    # a consonant that will carry inherent 'a'). Pure virama strings are junk.
    if not any(c in "अआइईउऊऋएऐओऔ" or
               "\u093e" <= c <= "\u094c" or
               "\u0915" <= c <= "\u0939" for c in w):
        return False
    return True


def load_freq(path):
    rows = []
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 2 and p[1].isdigit():
                rows.append((p[0], int(p[1])))
    rows.sort(key=lambda x: (-x[1], x[0]))
    return rows


def load_gold_words(path):
    out = set()
    with io.open(path, encoding="utf-8-sig") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) > 1 and p[0].isdigit():
                out.add(p[1])
    return out


def load_lexicon_words(path):
    out = set()
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            out.add(ln.split("\t")[0])
    return out


def _weighted_sample(pool, k, rng):
    """Deterministic weighted sampling without replacement."""
    bag = list(pool)
    chosen = []
    for _ in range(min(k, len(bag))):
        total = sum(c for _, c in bag)
        if total <= 0:
            chosen.extend(bag)
            break
        r = rng.random() * total
        acc = 0.0
        idx = len(bag) - 1
        for i, (_, c) in enumerate(bag):
            acc += c
            if acc >= r:
                idx = i
                break
        chosen.append(bag.pop(idx))
    return chosen


def draw_words(freq, gold, lex, bands, size, seed=SEED):
    """Token-weighted, stratified sample of unverified high-frequency words."""
    pools = []
    prev = 0
    for n in bands:
        segment = freq[prev:n]
        prev = n
        pools.append([(w, c) for w, c in segment
                      if w not in gold and w not in lex and _plausible_word(w)])

    masses = [sum(c for _, c in p) for p in pools]
    total = sum(masses) or 1
    quotas = [max(1, int(round(size * m / total))) for m in masses]
    # Trim or top up to exactly `size`, largest-pool first.
    while sum(quotas) > size:
        i = max(range(len(quotas)), key=lambda j: quotas[j])
        quotas[i] -= 1
    while sum(quotas) < size:
        i = max(range(len(quotas)), key=lambda j: quotas[j])
        if quotas[i] < len(pools[i]):
            quotas[i] += 1
        else:
            break

    rng = random.Random(seed)
    picked = []
    for pool, q in zip(pools, quotas):
        picked.extend(_weighted_sample(pool, q, rng))

    seen = set()
    out = []
    for w, c in picked:
        if w not in seen:
            seen.add(w)
            out.append((w, c))
    out.sort(key=lambda x: (-x[1], x[0]))
    return out


# Constructed probes for the areas the review flagged. The value is the input;
# the owner supplies the correct reading. These are NOT word-list items.
AREA_PROBES = [
    # dates
    ("date", "२०८२/०५/१९"),
    ("date", "२०८२-०५-१९"),
    ("date", "२०२६.०९.२४"),
    ("date", "२०८२ साल मंसिर १९ गते"),
    # phone / ids
    ("phone", "९८४१२३४५६७"),
    ("phone", "०१-४४४४४४४"),
    ("phone", "+९७७-१-४७९०१७६"),
    ("phone", "9841234567"),
    # abbreviations
    ("abbrev", "कि.मि."),
    ("abbrev", "वि.सं. २०८२"),
    ("abbrev", "रु. ५००"),
    ("abbrev", "डा. साहेब"),
    ("abbrev", "प्रा. दाहाल"),
    # code switching / mixed script
    ("mixed", "नेपाली TTS बनाउँदै"),
    ("mixed", "यो COVID-19 को असर"),
    ("mixed", "facebook मा"),
    ("mixed", "NEPSE बजार"),
    # colloquial / spoken
    ("colloquial", "होइन नि, खै के भन्ने?"),
    ("colloquial", "अँ, ल त!"),
    ("colloquial", "के भन्नु?"),
    ("colloquial", "साढे तीन बजे"),
    ("colloquial", "पौने चार बजे"),
    # quantities
    ("quantity", "रु १,५००"),
    ("quantity", "१०% वृद्धि"),
    ("quantity", "१/२"),
    ("quantity", "२.५"),
    ("quantity", "दुई करोड पचास लाख"),
    # punctuation / quotation
    ("punct", "उहाँले भन्नुभयो कि \u201cम जान्छु\u201d।"),
]


def _sha_items(items):
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()


def _write_sha(path, hexdigest, name):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("%s  %s\n" % (hexdigest, name))


def build(out_dir=OUT_DIR, size=500, bands=DEFAULT_BANDS, seed=SEED):
    os.makedirs(out_dir, exist_ok=True)
    freq = load_freq(FREQ)
    gold = load_gold_words(GOLD)
    lex = load_lexicon_words(LEX)

    words = draw_words(freq, gold, lex, bands, size, seed)

    # --- word sheet (blind) ---
    words_path = os.path.join(out_dir, "HELDOUT_WORDS.tsv")
    with io.open(words_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id\tkind\titem\ttoken_count\tear_verdict\tear_phones\tnotes\n")
        for i, (w, c) in enumerate(words, 1):
            fh.write("%04d\tword\t%s\t%d\t\t\t\n" % (i, w, c))
    _write_sha(words_path + ".sha256", _sha_items([w for w, _ in words]),
               "HELDOUT_WORDS.tsv")

    # --- area sheet (blind) ---
    areas_path = os.path.join(out_dir, "HELDOUT_AREAS.tsv")
    with io.open(areas_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id\tkind\titem\ttoken_count\tear_verdict\tear_phones\tnotes\n")
        for i, (kind, text) in enumerate(AREA_PROBES, 1):
            fh.write("A%03d\t%s\t%s\t1\t\t\t\n" % (i, kind, text))
    _write_sha(areas_path + ".sha256",
               _sha_items([t for _, t in AREA_PROBES]),
               "HELDOUT_AREAS.tsv")

    # --- engine sidecars (sealed; reviewer must not consult while filling) ---
    from nspc.core.text import phonemize_text

    def reading(s):
        return " ".join(" ".join(o["phones"].split())
                        for o in phonemize_text(s))

    with io.open(words_path + ".engine.tsv", "w", encoding="utf-8",
                 newline="\n") as fh:
        fh.write("id\tkind\titem\tengine_phones\n")
        for i, (w, _) in enumerate(words, 1):
            fh.write("%04d\tword\t%s\t%s\n" % (i, w, reading(w)))

    with io.open(areas_path + ".engine.tsv", "w", encoding="utf-8",
                 newline="\n") as fh:
        fh.write("id\tkind\titem\tengine_phones\n")
        for i, (kind, text) in enumerate(AREA_PROBES, 1):
            fh.write("A%03d\t%s\t%s\t%s\n" % (i, kind, text, reading(text)))

    # --- provenance ---
    def sha_file(p):
        h = hashlib.sha256()
        with io.open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    meta = {
        "generated": "2026-12-05",
        "seed": seed,
        "requested_words": size,
        "words": len(words),
        "area_probes": len(AREA_PROBES),
        "bands": list(bands),
        "source_sha256": {
            "freq": sha_file(FREQ),
            "gold": sha_file(GOLD),
            "lexicon": sha_file(LEX),
        },
        "word_sheet_sha256": _sha_items([w for w, _ in words]),
        "area_sheet_sha256": _sha_items([t for _, t in AREA_PROBES]),
    }
    with io.open(os.path.join(out_dir, "HELDOUT_META.json"), "w",
                 encoding="utf-8", newline="\n") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return words_path, areas_path, meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out-dir", default=OUT_DIR)
    ap.add_argument("--size", type=int, default=500)
    ap.add_argument("--bands", default=",".join(str(x) for x in DEFAULT_BANDS))
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)
    bands = tuple(int(x) for x in args.bands.split(",") if x.strip())
    wp, apath, meta = build(args.out_dir, args.size, bands, args.seed)
    print("wrote %s (%d words)" % (wp, meta["words"]))
    print("wrote %s (%d probes)" % (apath, meta["area_probes"]))
    print("word sheet sha256  %s" % meta["word_sheet_sha256"])
    print("area sheet sha256  %s" % meta["area_sheet_sha256"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

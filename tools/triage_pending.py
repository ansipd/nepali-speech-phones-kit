# -*- coding: utf-8 -*-
"""Triage audit/loop/STRICT_PENDING.txt against governed evidence.

The pending queue is where the crawler parks words the extractor could not
resolve. Many of those rows are in fact already governed: they exist in Gold or
in the verified lexicon, belong to an owner-ruled family (-सित, -स्स, शमशेर),
or are a transparent stem+suffix / two-member compound of governed words. This
tool separates those from the rows that genuinely still need a second source.

Usage:
    python tools/triage_pending.py                 # report only
    python tools/triage_pending.py --apply         # rewrite STRICT_PENDING.txt
    python tools/triage_pending.py --input FILE --report FILE --apply

Nothing is closed as KEEP unless the row's reading is fully explained: an exact
Gold/lexicon match, an owner ruling, or an exact composition of governed
readings. Anything else stays UNSURE in the residual file.
"""
import argparse
import collections
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_word  # noqa: E402

DEFAULT_PENDING = os.path.join(ROOT, "audit", "loop", "STRICT_PENDING.txt")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
LEXICON = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")

SUFFIXES = [
    "को", "का", "की", "ले", "लाई", "बाट", "मा", "सँग", "सित", "सम्म", "द्वारा",
    "तिर", "हरू", "हरु", "हरूको", "हरूका", "हरूले", "हरूलाई", "हरूमा", "हरूबाट",
    "हरूसँग", "हरूसम्म", "हरूद्वारा", "बिना", "सहित", "रहित", "जन्य", "युक्त",
    "मुक्त", "प्रति", "बीच", "पछि", "अगाडि", "माथि", "नै", "कै", "पूर्ण",
    "मूलक", "वाला", "वाली",
]

# Orthographic swaps that never change the reading (checked, not assumed:
# a candidate only enters the homophone map if its phones equal the base word's).
HOMOPHONE_PAIRS = [
    ("ी", "ि"), ("ि", "ी"), ("ू", "ु"), ("ु", "ू"), ("श", "ष"), ("ष", "श"),
    ("श", "स"), ("स", "श"), ("ब", "व"), ("व", "ब"), ("ण", "न"), ("न", "ण"),
    ("ं", "ँ"), ("ँ", "ं"),
]


def _load(path, word_col, phone_col, encoding, skip_hash=True):
    out = {}
    for ln in io.open(path, encoding=encoding):
        q = ln.rstrip("\n").split("\t")
        if len(q) <= phone_col:
            continue
        if skip_hash and q[0].startswith("#"):
            continue
        if q[word_col] and q[phone_col].strip():
            out.setdefault(q[word_col], " ".join(q[phone_col].split()))
    return out


class Trie(object):
    def __init__(self):
        self.gold = _load(GOLD, 1, 2, "utf-8-sig")
        self.lex = _load(LEXICON, 0, 1, "utf-8")
        self.src = dict(self.lex)
        self.src.update(self.gold)
        self._phones = {}
        self.homophone = self._build_homophones()

    def phones(self, word):
        if word not in self._phones:
            self._phones[word] = phonemize_word(word)["phones"].strip()
        return self._phones[word]

    def _build_homophones(self):
        hom = {}
        for word, reading in self.src.items():
            for i, ch in enumerate(word):
                for a, b in HOMOPHONE_PAIRS:
                    if ch != a:
                        continue
                    variant = word[:i] + b + word[i + 1:]
                    if variant == word or variant in self.src or variant in hom:
                        continue
                    try:
                        if self.phones(variant) == reading:
                            hom[variant] = (word, reading)
                    except Exception:
                        continue
        return hom

    def lookup(self, word):
        """(source, reading, attested_spelling) or None."""
        if word in self.src:
            return ("Gold" if word in self.gold else "lexicon",
                    self.src[word], word)
        if word in self.homophone:
            base, reading = self.homophone[word]
            return ("Gold-homophone", reading, base)
        return None

    def member_forms(self, word):
        """Possible (reading, description) values for a compound member."""
        out = []
        hit = self.lookup(word)
        if hit:
            out.append((hit[1], "%s(%s)" % (hit[2], hit[0])))
        for suf in SUFFIXES:
            if word.endswith(suf) and len(word) > len(suf) + 1:
                stem = word[: -len(suf)]
                hit = self.lookup(stem)
                if hit:
                    out.append((hit[1] + " " + self.phones(suf),
                                "%s(%s)+%s" % (hit[2], hit[0], suf)))
        return out


def _drop_initial_a(reading):
    return reading[2:] if reading.startswith("a ") else reading


def _drop_final_a(reading):
    return reading[:-2] if reading.endswith(" a") else reading


def triage_row(trie, word, reading):
    """Return (class, verdict, evidence)."""
    if word in trie.gold:
        if trie.gold[word] == reading:
            return "GOLD", "KEEP", "in authoritative Gold"
        return "GOLD_DIFF", "UNSURE", "Gold reading differs: %s" % trie.gold[word]
    if word in trie.lex:
        if trie.lex[word] == reading:
            return "LEXICON", "KEEP", "governed lexicon row"
        return "LEXICON_DIFF", "UNSURE", "lexicon reading differs: %s" % trie.lex[word]

    if word.endswith("सित"):
        return "OWNER_RULE", "KEEP", "-सित 'with' keeps final /a (owner ruling)"
    if word.endswith("स्स"):
        return "OWNER_RULE", "KEEP", "-स्स ideophone keeps final /a (owner ruling)"
    if "शमशेर" in word or "शम्शेर" in word:
        return "OWNER_RULE", "KEEP", "शमशेर name keeps final /a (owner ruling)"

    for suf in SUFFIXES:
        if not (word.endswith(suf) and len(word) > len(suf) + 1):
            continue
        stem = word[: -len(suf)]
        hit = trie.lookup(stem)
        if not hit:
            continue
        for composed in (hit[1] + " " + trie.phones(suf),
                         _drop_final_a(hit[1]) + " " + trie.phones(suf)):
            if composed == reading:
                return ("STEM+SUFFIX", "DERIVED",
                        "%s %s + suffix %s" % (hit[0], hit[2], suf))

    for i in range(2, len(word)):
        left, right = trie.member_forms(word[:i]), trie.member_forms(word[i:])
        if not left or not right:
            continue
        for lr, ld in left:
            for rr, rd in right:
                for a in (lr, _drop_final_a(lr)):
                    for b in (rr, _drop_initial_a(rr)):
                        if a + " " + b == reading:
                            return "COMPOUND", "DERIVED", "%s + %s" % (ld, rd)

    if word in trie.homophone:
        base, base_reading = trie.homophone[word]
        if base_reading == reading:
            return "HOMOPHONE", "KEEP", "same reading as %s" % base
        return "HOMOPHONE_DIFF", "UNSURE", "variant of %s reads %s" % (base, base_reading)

    return "NO_SOURCE", "UNSURE", ""


def bucket(trie, word, reading, reason):
    if len(word) <= 4:
        return "short/garbled token"
    for i in range(len(word)):
        if word[:i] + word[i + 1:] in trie.gold:
            return "one-character typo of a Gold word"
    if word.endswith("एर"):
        return "-एर form (verb status unproven)"
    parts = 0
    for i in range(2, len(word)):
        if word[:i] in trie.src or word[i:] in trie.src:
            parts += 1
    if parts:
        return "compound with one unattested member"
    return "no attested part"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=DEFAULT_PENDING)
    ap.add_argument("--report", default=os.path.join(
        ROOT, "audit", "loop", "PENDING_TRIAGE.tsv"))
    ap.add_argument("--apply", action="store_true",
                    help="rewrite the pending file with the residual only")
    args = ap.parse_args()

    trie = Trie()
    header, rows = [], []
    for ln in io.open(args.input, encoding="utf-8-sig"):
        line = ln.rstrip("\n")
        if " | " in line:
            q = [x.strip() for x in line.split(" | ")]
            rows.append((q[0], q[1] if len(q) > 1 else "",
                         q[2] if len(q) > 2 else ""))
        else:
            header.append(line)

    out = []
    for word, reading, reason in rows:
        cls, verdict, evidence = triage_row(trie, word, reading)
        if not evidence and reason:
            evidence = reason
        if verdict == "UNSURE" and not evidence:
            evidence = "UNSURE: " + bucket(trie, word, reading, reason)
        out.append((word, reading, cls, verdict, evidence))

    with io.open(args.report, "w", encoding="utf-8", newline="") as f:
        f.write("word\tphones\tclass\tverdict\tevidence\n")
        for r in out:
            f.write("%s\t%s\t%s\t%s\t%s\n" % r)

    residual = [r for r in out if r[3] == "UNSURE"]
    print("rows %d -> closed %d, residual %d"
          % (len(out), len(out) - len(residual), len(residual)))
    print("class", dict(collections.Counter(r[2] for r in out)))
    print("verdict", dict(collections.Counter(r[3] for r in out)))
    print("residual class", dict(collections.Counter(r[2] for r in residual)))
    print("residual bucket", dict(collections.Counter(
        r[4].split(": ", 1)[-1] for r in residual if r[2] == "NO_SOURCE")))

    if args.apply:
        head = []
        for line in header:
            if line.startswith("# pending owner review"):
                line = "# pending owner review (%d)" % len(residual)
            head.append(line)
        if not head:
            head = ["# pending owner review (%d)" % len(residual)]
        body = "\n".join("%s | %s | %s" % (w, p, e) for w, p, _, _, e in residual)
        io.open(args.input, "w", encoding="utf-8", newline="").write(
            "\n".join(head) + "\n" + body + "\n")
        print("rewrote", args.input)


if __name__ == "__main__":
    main()

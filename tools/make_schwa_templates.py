# -*- coding: utf-8 -*-
"""
tools/make_schwa_templates.py
=============================
Generate the hand-labeling template for schwa retention/deletion.

For every word in an input list, this script emits one line:

    <word> \t <label_string>

where <label_string> has ONE slot per LIVE consonant (a consonant that
carries an inherent /a/ slot). Slots are rendered as:

    [1]   <- pre-filled: the rule engine predicts retain (spoken /a/)
    [0]   <- pre-filled: the rule engine predicts delete (silent /a/)

The human's job is ONLY to flip the [1]/[0] where the engine is wrong.
The engine finds the candidate positions (the hard part) — you never guess
WHERE schwas are, only WHETHER each is spoken.

Usage:
  python tools/make_schwa_templates.py words.txt > templates.tsv
  python tools/make_schwa_templates.py --example

Then edit templates.tsv by hand (flip wrong [1]/[0]) and save as labels.tsv.
"""
import sys
import os

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import normalize as _nz
from nspc.core import rules as _R
from nspc.core import lexicon as _lex
from nspc.core import mixed_script as _ms


def _cluster_len(cps, i):
    """(consumed_cps, emitted_tokens) if a conjunct cluster starts at i."""
    for length in (5, 4, 3):
        if i + length <= len(cps):
            key = tuple(cps[i:i + length])
            if key in _R.CLUSTER_MAP:
                return length, len(_R.CLUSTER_MAP[key])
    return 1, 1


def _cluster_at(cps, i):
    """Return (cluster_len, tokens) if a conjunct cluster starts at i."""
    for length in (5, 4, 3):
        if i + length <= len(cps):
            key = tuple(cps[i:i + length])
            if key in _R.CLUSTER_MAP:
                return length, list(_R.CLUSTER_MAP[key])
    return None


def live_consonant_slots(cps):
    """Return list of (char_index, char) for every consonant that carries an
    inherent /a/ slot (live consonant). A conjunct cluster (न ् ड) contributes
    ONE slot at its final member (the trailing 'a' decision), since the
    segmenter decides the cluster's schwa as a unit."""
    slots = []
    i = 0
    while i < len(cps):
        c = cps[i]
        if not _R._is_consonant_base(c):
            i += 1
            continue
        cl = _cluster_at(cps, i)
        if cl is not None:
            clen, toks = cl
            # The cluster's LAST CONSONANT BASE is the potential schwa slot,
            # NOT the cluster's final character (a cluster may end in a matra,
            # e.g. प्रे = (प, ्, र, े) — the े supplies the vowel, so no slot).
            last_cons = -1
            for j in range(i, i + clen):
                if _R._is_consonant_base(cps[j]):
                    last_cons = j
            nxt = cps[last_cons + 1] if last_cons + 1 < len(cps) else None
            if nxt is None or (nxt != _R.VI_RAMA and not _R._is_matra(nxt)):
                slots.append((last_cons, cps[last_cons]))
            i += clen
            continue
        nxt = cps[i + 1] if i + 1 < len(cps) else None
        if nxt == _R.VI_RAMA:
            i += 1
            continue
        if nxt is not None and _R._is_matra(nxt):
            i += 1
            continue
        if nxt in ("\u0905", "\u0906", "\u0907", "\u0908",
                   "\u0909", "\u090a", "\u090b"):
            # A consonant directly before an independent vowel is normally
            # NOT a live slot (the vowel replaces its /a/). EXCEPTION
            # (letter acronym, 2026-08-09): in a strict V-C-V-C-V letter
            # sequence (एनआरएनए = N-R-N-A) each consonant is a letter name
            # carrying its own schwa slot (न, र, न -> 3 slots).
            if _R._is_letter_acronym(cps):
                slots.append((i, c))
            i += 1
            continue
        slots.append((i, c))
        i += 1
    return slots


def rule_labels(cps):
    """Per live slot: 1 if the engine's token stream carries 'a' after the
    consonant, else 0. Walks characters in order, matching each consonant's
    base token in the stream (dead/matra/cluster consonants still emit
    tokens, so we must advance past them — not skip to the next consonant).

    Alignment is against the ACTUAL token stream the engine emitted (the
    single source of truth), not a CLUSTER_MAP guess:
      * independent vowels may be preceded by the R7.5 hiatus glide 'y'
        (आए -> a: y e) — consume the glide with the vowel;
      * anusvara ं / chandrabindu ँ emit a nasal / no token respectively;
      * a conjunct cluster emits its CONSONANT-core tokens plus ONE trailing
        'a' IF the engine kept it (the trailing 'a' is dropped for a matra /
        virama / loan final) — decided by peeking at the real stream, so
        loanword conjunct-finals (ग्राउन्ड -> g r au N D) report DELETE.

    RETENTION TOKEN SET (bug fix 2026-10-05)
    ----------------------------------------
    The retained inherent /a/ is NOT always the bare token 'a'. A nasalised
    inherent /a/ is emitted as 'a~' (चन्द्रबिन्दु: सँग -> s a~ g a; अनुनासिक
    ाँ: चिनियाँ -> ... a~). The old code only accepted 'a', so it reported
    DELETE for a plainly RETAINED slot. Gold contradicts it 11 times
    (नँ, सँ, सँगै, गौंथली, रहँदा, रहँदै, सकिनँ, हँसिया, पढाइनँ, निस्कँदा,
    पानीपँधेरो — all `a~`, all Gold `[1]`). Both the bare branch and the
    cluster branch now accept ('a', 'a~'), and the anusvara branch carries the
    same "already nasalised the previous token" guard as
    tools/generate_schwa_categories.derive_labels. With the fix this function
    reproduces 3551/3566 Gold labels — the same 15 residual edge cases as
    derive_labels (acronym slot counts, adjacent independent vowels, ऋ-initial,
    anusvara-as-nasal), i.e. the two derivations now AGREE on all 3566.
    """
    toks = _lex.default().process("".join(cps))[0]
    slots = live_consonant_slots(cps)
    labels = []
    ti = 0          # index into toks
    si = 0          # index into slots
    i = 0
    n = len(cps)
    while i < n:
        c = cps[i]
        if c in _R.INDEP_VOWEL:
            # consume the vowel's own token; an R7.5 glide 'y' inserted
            # before it belongs to this vowel (आए -> a: y e).
            if ti < len(toks) and toks[ti] == "y":
                ti += 1
            ti += 1
            i += 1
            continue
        cl = _cluster_at(cps, i)
        if cl is not None:
            clen, ctoks = cl
            # last consonant base inside the cluster (the potential slot)
            last_cons = -1
            for j in range(i, i + clen):
                if _R._is_consonant_base(cps[j]):
                    last_cons = j
            # The cluster always emits its CONSONANT core; it emits ONE extra
            # trailing 'a' only when the engine actually kept it (peek the
            # real stream). CLUSTER_MAP's static trailing 'a' is NOT trusted
            # — loanword finals and matra/virama-following clusters drop it.
            core = list(ctoks)
            has_ta = bool(core and core[-1] == "a")
            if has_ta:
                core.pop()  # core = the consonant tokens only
            emit = len(core)
            kept_a = False
            if has_ta and ti + emit < len(toks) \
                    and toks[ti + emit] in ("a", "a~"):
                kept_a = True
                emit += 1
            # does a slot point at this cluster's last consonant?
            if si < len(slots) and slots[si][0] == last_cons:
                labels.append("1" if kept_a else "0")
                si += 1
            ti += emit
            i += clen
            continue
        if _R._is_consonant_base(c):
            # this consonant's base token is toks[ti]
            ti += 1
            if si < len(slots) and slots[si][0] == i:
                # live slot: does the inherent 'a' follow?
                # ('a~' = nasalised inherent /a/, still a RETAIN — see the
                #  RETENTION TOKEN SET note in the docstring.)
                if ti < len(toks) and toks[ti] in ("a", "a~"):
                    labels.append("1")
                    ti += 1
                else:
                    labels.append("0")
                si += 1
            # skip a virama that follows
            if i + 1 < n and cps[i + 1] == _R.VI_RAMA:
                i += 2
            else:
                i += 1
            continue
        if _R._is_matra(c):
            ti += 1
            i += 1
            continue
        if c == _R.ANUSVARA:
            # anusvara emits a nasal token (अंशतः -> a n sh ...), UNLESS it
            # nasalised the preceding vowel instead (the token already ends
            # with '~') — same guard as derive_labels.
            if not (ti > 0 and toks[ti - 1].endswith("~")):
                ti += 1
            i += 1
            continue
        i += 1  # chandrabindu (no token), visarga, etc.
    return labels


def make_template(word):
    cps = list(_nz.NFC(word))
    slots = live_consonant_slots(cps)
    labels = rule_labels(cps)
    if len(labels) != len(slots):
        return "%s\t#ERROR(alignment %d!=%d)" % (word, len(labels), len(slots))
    return "%s\t%s" % (word, "".join("[%s]" % x for x in labels))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if "--example" in sys.argv:
        print("# word\t<one [0]/[1] per live consonant, in order>")
        print("# 1 = inherent a IS spoken; 0 = it is silent. Flip wrong ones.")
        words = ["उत्पादनमूलक", "राजनीति", "सरकार", "कमल",
                 "रोगजनक", "शोधकर्ता", "घर", "सुख", "लोकसभा",
                 "Everest", "Demand", "विकासकर्ता"]
        for w in words:
            print(make_template(_ms.normalize_mixed_script(w)))
        return
    if not args:
        print("usage: python tools/make_schwa_templates.py words.txt > templates.tsv")
        print("       python tools/make_schwa_templates.py --example")
        sys.exit(1)
    with open(args[0], encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            print(make_template(_ms.normalize_mixed_script(line)))


if __name__ == "__main__":
    main()

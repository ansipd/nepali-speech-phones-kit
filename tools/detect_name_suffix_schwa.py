# -*- coding: utf-8 -*-
"""Detect extra schwa before KNOWN name suffixes — safe, bounded class.

Owner ruling 2026-11-29: कुल+कर्णी, सागर+मणि, बम+कुमारी drop the join schwa.
कर्णी / मणि / कुमार / कुमारी are NAME SUFFIXES — a bounded, known set. Unlike
the greedy compound detector, the boundary here is KNOWN (right before the
suffix), so this is safe to auto-detect and auto-fix.

For each word ending in a known name suffix:
  - host = word minus suffix (must be >=3 chars and end in a consonant reading)
  - engine reading must be: host_reading + ['a'] + suffix_reading
  - -> extra schwa at join; FIX = host_reading + suffix_reading

Output: TSV of validated fixes. Safe to auto-apply after canonical/Gold checks.
"""
import argparse
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text     # noqa: E402
from nspc.core import inventory as INV        # noqa: E402

VOWELS = {"a", "a:", "i", "i:", "u", "u:", "e", "ai", "o", "au", "~", "a:~", "e~", "ai~"}

# Case markers / inflections. Owner ruling 194140: कुलरत्नको/कुलरत्नलाई must be
# fixed too, so strip these before checking for a name suffix. Longest first.
CASE_MARKERS = ["हरू", "अनुसार", "न्तर्गत", "बारे", "भन्दा", "जस्ता", "जस्तो",
                "लागि", "सम्म", "देखि", "भित्र", "बीच", "नजिक", "सँग", "बाट",
                "लाई", "मध्ये", "पछि", "सहित", "को", "का", "मा", "ले"]

# Known Nepali name suffixes (bounded class) with their readings
NAME_SUFFIXES = {
    "कर्णी": "k a r N i",
    "मणि": "m a N i",
    "मणी": "m a N i",
    "कुमार": "k u m a: r",
    "कुमारी": "k u m a: r i",
    # owner's expanded list (2026-11-29). Screened against Gold: excluded
    # पति/मान/धन/मन — too common as ordinary nouns, would break words like
    # राजनीति/मनखुसी. All below are rare as word endings in Gold.
    "बहादुर": "b a h a: d u r", "वीर": "w i: r", "सिंह": "s i ng h",
    "शमशेर": "s a m s e r", "जंग": "j a ng", "राणा": "r a: N a:",
    "विक्रम": "b i k r a m", "प्रताप": "p r a t a: p", "राज": "r a: j",
    "राजा": "r a: j a:", "ध्वज": "dh w a j", "मर्दन": "m a r d a n",
    "नारायण": "n a: r a: y a N", "काजी": "k a: j i", "सुब्बा": "s u b a:",
    "प्रसाद": "p r a s a: d", "नाथ": "n a: th", "दत्त": "d a t t a",
    "देव": "d e b", "हरि": "h a r i", "शरण": "s a r a N", "भक्त": "bh a k t a",
    "रत्न": "r a t n a", "निधि": "n i dh i", "कान्त": "k a: n t a",
    "चन्द्र": "c a n d r a", "सूर्य": "s u r y a", "इन्द्र": "i n d r a",
    "धर": "dh a r", "बाबु": "b a: b u", "किशोर": "k i s o r",
    "मोहन": "m o h a n", "गोपाल": "g o p a: l", "कृष्ण": "k ri s N a",
    "राम": "r a: m", "सुन्दर": "s u n d a r", "लाल": "l a: l",
    "दास": "d a: s", "हाङ": "h a ng", "दोर्जे": "d o r j e",
    "छिरिङ": "ch i r i ng", "नोर्बु": "n o r b u", "वाङ्चुक": "w a ng c u k",
    "देवी": "d e b i", "लक्ष्मी": "l a k ch m i", "सरस्वती": "s a r a s w a t i",
    "पार्वती": "p a r b a t i", "दुर्गा": "d u r g a:", "भगवती": "bh a g w a t i",
    "माया": "m a: y a", "कला": "k a l a:", "तारा": "t a: r a",
    "गंगा": "g a ng g a:", "सीता": "s i: t a", "राधा": "r a: dh a",
    "शान्ति": "s a: n t i", "मती": "m a t i", "वती": "b a t i",
    "प्रभा": "p r a b h a", "कान्ति": "k a: n t i", "शोभा": "s o b h a",
    "रानी": "r a: n i", "राज्य": "r a: j y a", "बाला": "b a: l a",
    "किशोरी": "k i s o r i", "नानी": "n a: n i", "मैयाँ": "m ai y a:~",
    "छोरी": "c h o r i", "फूल": "ph u: l", "हीरा": "h i: r a",
    "मोती": "m o t i", "सोना": "s o n a",
    "दिल": "d i l", "डोल्मा": "d o l m a", "ल्हामो": "lh a m o",
    "याङ्चेन": "y a ng c e n",
}


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    gold = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]
    lex = {}
    for ln in io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            lex.setdefault(q[0], q[1])

    words = [ln.strip().split("\t")[0] for ln in io.open(args.words, encoding="utf-8")
             if ln.strip() and not ln.startswith("#")]

    def check(w, surface):
        """Check a word (or its stem after stripping a case marker)."""
        suffix = None
        for s in NAME_SUFFIXES:
            if surface.endswith(s) and len(surface) > len(s) + 2:
                suffix = s
                break
        if not suffix:
            return None
        host = surface[:-len(suffix)]
        sr = NAME_SUFFIXES[suffix].split()
        e = rd(w).split()
        mtok = []
        if surface != w:
            marker = w[len(surface):]
            mtok = rd(marker).split()
            if not mtok or e[-len(mtok):] != mtok:
                return UNSURE_HERE("case-marker reading mismatch")
            e = e[:-len(mtok)]
        hr = rd(host).split()
        if not hr or hr[-1] in VOWELS:
            return UNSURE_HERE("host does not end in consonant")
        if e[:len(hr)] == hr and len(e) >= len(hr) + len(sr) + 1 \
                and e[len(hr)] == "a" and e[len(hr) + 1:] == sr:
            target = hr + sr + mtok
            if all(t in INV.VALID for t in target):
                return ("FIX", " ".join(rd(w).split()), " ".join(target),
                        "host %s + suffix %s + marker %s" %
                        (host, suffix, w[len(surface):] or "-"))
            return UNSURE_HERE("non-canonical target")
        return UNSURE_HERE("engine reading does not match host+a+suffix")

    def UNSURE_HERE(reason):
        return ("UNSURE", "", "", reason)

    fixes, unsure = [], []
    for w in words:
        if w in gold or w in lex:
            continue
        # try the whole word, then stems with one case marker stripped
        candidates = [(w, w)]
        for m in CASE_MARKERS:
            if w.endswith(m) and len(w) > len(m) + 3:
                candidates.append((w, w[:-len(m)]))
        found = False
        for orig, surface in candidates:
            res = check(orig, surface)
            if res is None:
                continue
            if res[0] == "FIX":
                fixes.append((w, res[1], res[2], res[3]))
                found = True
                break
            if not found:
                unsure.append((w, res[3]))

    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tengine\ttarget\tstatus\treason\n")
        for w, e, t, why in fixes:
            fh.write("%s\t%s\t%s\tFIX\t%s\n" % (w, e, t, why))
        for w, why in unsure:
            fh.write("%s\t\t\tUNSURE\t%s\n" % (w, why))
    print("name-suffix detection:", len(fixes), "FIX /", len(unsure), "UNSURE ->", out)
    for w, e, t, why in fixes[:30]:
        print("  FIX", w, "->", t, "|", why)
    for w, why in unsure[:10]:
        print("  UNSURE", w, "-", why)


if __name__ == "__main__":
    main()

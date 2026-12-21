# -*- coding: utf-8 -*-
"""Build the reviewed-plus-derived extended training/reference set.

Gold, reviewed annotations and derived candidates are DIFFERENT evidence
tiers. ``gold_extended.tsv`` is not authoritative Gold. Historical
Google/Silver comparisons stay archived and are never read by the active
build. Agreement between an engine and an outside list does not prove truth.

Sources
-------
verified        data/gold/gold.tsv
inflection      Gold/lexicon base + postposition (candidate sheet AND corpus)
composition     Gold head + Gold member (candidate sheet AND corpus)
gold_variant    spelling variant of a Gold word (candidate sheet AND corpus)
converb         corpus-attested -ेर absolutive of a corpus-evidenced verb stem
numeral         cardinal/ordinal expanded through the number pipeline
owner_ruling    verified owner ruling
owner_correction/confirmation  explicit owner review
owner_target    target of an owner-reviewed misspelling (derived, not void)
audit_correction/confirmation  explicitly recorded audit review
audit_target    target of an audit-reviewed misspelling (derived)

Usage:
    python tools/build_gold_extended.py [--root CHECKOUT]
"""
import argparse
import functools
import tempfile
import faulthandler
import glob
import io
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from nspc.core.inventory import to_ipa                 # noqa: E402
from nspc.core.text import phonemize_text, phonemize_word  # noqa: E402
from nspc.core.rules import _letter_name_segmentation, _LETTER_ACRONYM_SET  # noqa: E402
from nspc.core.tatsama import is_tatsama_suffixed      # noqa: E402
from nspc.core.u5_reference import converb_evidence    # noqa: E402
from tools.detect_loanwords import LoanDetector         # noqa: E402

GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
CAND = os.path.join(ROOT, "audit", "loop", "GOLD_CANDIDATES_20261209.tsv")
CORPUS = os.path.join(ROOT, "audit", "corpus_vocabulary.txt")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
OUT = os.path.join(ROOT, "data", "gold", "gold_extended.tsv")
RULINGS = os.path.join(ROOT, "data", "verified", "owner_rulings.tsv")
LEDGER = os.path.join(ROOT, "data", "verified", "review_ledger.tsv")
REVIEWS = sorted(glob.glob(os.path.join(ROOT, "data", "verified", "owner_review_*.tsv")))
CONFLICTS = os.path.join(ROOT, "data", "verified", "owner_conflicts.tsv")

det = LoanDetector()
POS = set(det.pos)
CAT_PROV = {"A": "inflection", "B": "gold_variant", "C": "composition"}

# Postpositions used to harvest attested inflections from the corpus.
POST = ["हरूसँग", "हरूबाट", "हरूलाई", "हरूको", "हरूले", "हरूमा", "हरू",
        "द्वारा", "सँग", "बाट", "देखि", "सम्म", "लाई", "को", "का", "की", "ले", "मा"]
# Productive second elements used to harvest attested compounds from the corpus.
MEMBERS = ["विश्वविद्यालय", "महाविद्यालय", "विद्यालय", "परिषद्", "आयोग", "समिति",
           "मन्त्री", "मन्त्रालय", "विभाग", "क्षेत्र", "नीति", "वाद", "कार",
           "दाता", "पति", "सेना", "सभा", "केन्द्र", "परिवार", "यात्रा", "मार्ग",
           "नगर", "गाउँ", "देश", "भाषा", "संस्कृति", "प्रेस", "टेलिभिजन", "खेल",
           "राज्य", "सरकार", "समाज", "विकास", "प्रमुख", "सचिव", "अधिकारी", "हित"]
# Standard one-grapheme spelling alternations with phone-compatibility rules.
ALT_PAIRS = [("व", "ब"), ("ब", "व"), ("श", "स"), ("स", "श"), ("ी", "ि"),
             ("ि", "ी"), ("ु", "ू"), ("ू", "ु"), ("ं", "ँ"), ("ँ", "ं"),
             ("ज्ञ", "ग्य"), ("ग्य", "ज्ञ"), ("क्ष", "छ्य"), ("छ्य", "क्ष")]
NASAL_ALTS = {("ं", "ँ"), ("ँ", "ं")}
BW_ALTS = {("व", "ब"), ("ब", "व")}
SAME_SOUND_ALTS = {("श", "स"), ("स", "श"), ("ज्ञ", "ग्य"), ("ग्य", "ज्ञ"),
                   ("क्ष", "छ्य"), ("छ्य", "क्ष")}


@functools.lru_cache(maxsize=None)
def phones(w):
    """Engine phones, cached within one immutable-input rebuild."""
    if any(ch.isdigit() for ch in w):
        parts = [t["phones"].strip() for t in phonemize_text(w)]
        parts = [p for p in parts if p]
        return " ".join(" ".join(parts).split())
    return " ".join(phonemize_word(w)["phones"].split())


def atomic_lines(path, lines):
    """Replace one complete dataset only after it has been fully written."""
    temporary = path + ".tmp"
    try:
        with io.open(temporary, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(lines)
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.remove(temporary)
        raise


def strip_a(toks):
    return toks[:-1] if toks and toks[-1] == "a" else toks


def join_ok(full, head, tail):
    """True when full is head+tail with at most one junction /a/ deletion."""
    if not full:
        return False
    h, t = head.split(), tail.split()
    if not h or not t:
        return False
    for hh in (h, strip_a(h)):
        for tt in (t, strip_a(t)):
            if full.split() == hh + tt:
                return True
    return False


def wtype(w, prov):
    if any(ch.isdigit() for ch in w):
        return "numeral"
    if w in _LETTER_ACRONYM_SET:
        return "acronym"
    units = _letter_name_segmentation(w)
    if units is not None and len(units) >= 2:
        return "acronym"
    if w in POS:
        return "loan"
    if is_tatsama_suffixed(w):
        return "tatsama"
    if prov == "composition":
        return "compound"
    if prov == "inflection":
        return "inflection"
    if prov == "converb":
        return "verb"
    if prov in ("gold_variant", "silver_match", "spelling_variant"):
        return "variant"
    return "native"


def _single_alt(gw, v):
    """Grapheme edits that turn the Gold spelling gw into the variant v."""
    import difflib
    sm = difflib.SequenceMatcher(None, gw, v, autojunk=False)
    return [(tag, gw[i1:i2], v[j1:j2])
            for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def variant_same_shape(gw, v, canon_ph, var_ph):
    """A spelling variant may not change the syllable inventory.

    Only standard one-grapheme alternations are accepted, each with its own
    phone rule: nasal ं/ँ may change realisation freely; व/ब may swap b/w;
    ि/ी and ु/ू may change vowel length; श/स, ज्ञ/ग्य and क्ष/छ्य are
    homophones. Anything that adds or drops an inherent vowel (e.g. बिकसित
    b i k s i t a vs विकसित b i k a s i t, or पूनरावलोकन with a spurious final
    /a/) is rejected.
    """
    ops = _single_alt(gw, v)
    if not ops:
        return False
    cats = set()
    for tag, x, y in ops:
        pair = (x, y)
        if pair in NASAL_ALTS:
            cats.add("nasal")
        elif pair in BW_ALTS:
            cats.add("bw")
        elif pair in SAME_SOUND_ALTS:
            cats.add("same")
        elif pair in (("ी", "ि"), ("ि", "ी")):
            cats.add("i")
        elif pair in (("ू", "ु"), ("ु", "ू")):
            cats.add("u")
        else:
            return False
    if len(cats) != 1:
        return False
    cat = cats.pop()
    a, b = canon_ph.split(), var_ph.split()
    if cat == "nasal":
        return bool(a) and bool(b)
    if len(a) != len(b):
        return False
    allowed = {"bw": {"b", "w"}, "i": {"i", "i:"}, "u": {"u", "u:"},
               "same": set()}[cat]
    for x, y in zip(a, b):
        if x != y and {x, y} != allowed:
            return False
    return True


def _corpus_paths():
    """Use the compact public vocabulary; support legacy local archives too."""
    curated = CORPUS
    legacy = os.path.join(ROOT, "audit", "crawl_accumulated.txt")
    paths = [curated] if os.path.isfile(curated) else []
    if not paths and os.path.isfile(legacy):
        paths.append(legacy)
    return paths


def _build_gold_extended():
    profile = tempfile.NamedTemporaryFile(
        prefix="nspc-reference-build-", suffix=".trace.log",
        mode="w", encoding="utf-8", buffering=1, delete=False)
    print("build stage trace:", profile.name, flush=True)
    faulthandler.dump_traceback_later(30, repeat=True, file=profile)
    profile.write("start\n")
    gold_order = []
    gold = {}
    for ln in io.open(GOLD, encoding="utf-8-sig"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 4 and q[1] and q[1] != "word" and q[1] not in gold:
            gold[q[1]] = " ".join(q[2].split())
            gold_order.append((q[0], q[1]))

    lex = set()
    for ln in io.open(LEX, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if q and not q[0].startswith("#"):
            lex.add(q[0])

    corpus = set()
    for path in _corpus_paths():
        for ln in io.open(path, encoding="utf-8"):
            w = ln.strip()
            if w:
                corpus.add(w)

    # Historical Google/Silver is not a truth source. Category D used to
    # include engine/Silver agreement. It is intentionally excluded now.
    stats = Counter()
    stats["excluded:silver_match_and_legacy_external_agreement"] = 0
    rows = {}

    def add(word, prov, source, p=None):
        if not word or word in rows:
            return False
        if p is None:
            p = phones(word)
        if not p:
            stats["skip_empty:" + prov] += 1
            return False
        rows[word] = [word, p, to_ipa(p.split()), wtype(word, prov), prov, source, ""]
        stats["add:" + prov] += 1
        return True

    # 1. authoritative Gold
    profile.write("gold_rows_loaded\n")
    for gid, w in gold_order:
        add(w, "verified", "gold.tsv:%s" % gid, gold[w])

    # 2. candidate sheet, phones regenerated and validated against Gold anchors
    profile.write("gold_rows_complete\n")
    for ln in io.open(CAND, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) < 6 or q[0] == "word":
            continue
        w, cat, freq, old, ev, sil = q[0], q[1], q[2], q[3], q[4], q[5]
        if cat == "D":
            stats["excluded:silver_match_and_legacy_external_agreement"] += 1
            continue
        prov = CAT_PROV.get(cat, "candidate")
        p = phones(w)
        if not p:
            stats["skip_empty:" + prov] += 1
            continue
        ok = True
        source = ev
        if cat == "A":
            m = re.match(r"Gold मूल: (.+?) = (.+?) \+ (.+)$", ev)
            if m:
                base, bp, suf = m.group(1), " ".join(m.group(2).split()), m.group(3)
                ok = (w.endswith(suf) and join_ok(p, bp, phones(suf)))
            source = "Gold base + " + (m.group(3) if m else "?")
        elif cat == "C":
            m = re.match(r"(.+?)\(Gold\) \+ (.+?)\(Gold\)$", ev)
            if m:
                a, b = m.group(1), m.group(2)
                ha = gold.get(a) or phones(a)
                hb = gold.get(b) or phones(b)
                ok = (a in gold or a in lex) and (b in gold or b in lex) and join_ok(p, ha, hb)
                source = "%s(Gold) + %s(Gold)" % (a, b)
        elif cat == "B":
            m = re.match(r"Gold विकल्प: (.+?) = (.+)$", ev)
            if m:
                canon = m.group(1)
                ok = canon in gold and variant_same_shape(canon, w, gold[canon], p)
                source = "spelling variant of Gold " + canon
        if ok:
            add(w, prov, source, p)
        else:
            stats["skip_validate:" + prov] += 1

    # 3. corpus-attested inflections of Gold/lexicon bases
    profile.write("candidate_rows_complete\n")
    for w in corpus:
        if w in rows:
            continue
        for p in POST:
            if w.endswith(p) and len(w) > len(p) + 1:
                base = w[:-len(p)]
                if base in gold or base in lex:
                    bp = gold.get(base) or phones(base)
                    if join_ok(phones(w), bp, phones(p)):
                        add(w, "inflection", "%s + %s (corpus)" % (base, p))
                    break

    # 4. corpus-attested compounds with a productive Gold member
    profile.write("inflections_complete\n")
    mem = [m for m in MEMBERS if m in gold]
    for w in corpus:
        if w in rows:
            continue
        for m in mem:
            if w.endswith(m) and len(w) > len(m) + 1:
                head = w[:-len(m)]
                if (head in gold or head in lex) and join_ok(phones(w), gold.get(head) or phones(head), gold[m]):
                    add(w, "composition", "%s(Gold) + %s(Gold) (corpus)" % (head, m))
                break

    # 5. corpus-attested -ेर absolutive of an evidenced verb stem
    profile.write("compositions_complete\n")
    ev = converb_evidence()
    for w in corpus:
        if w in rows or not (w.endswith("ेर") or w.endswith("एर")) or len(w) < 4:
            continue
        stem = w[:-2]
        p = phones(w)
        if stem in ev and p.endswith("a"):
            add(w, "converb", "corpus -ेर, stem %s evidenced" % stem, p)

    # 6. corpus-attested spelling variants of Gold words
    profile.write("converbs_complete\n")
    def variants_of(w):
        out = set()
        for a, b in ALT_PAIRS:
            i = 0
            while True:
                i = w.find(a, i)
                if i < 0:
                    break
                out.add(w[:i] + b + w[i + len(a):])
                i += 1
        return out

    for gw in list(gold):
        for v in variants_of(gw):
            if v in corpus and v not in rows and v not in gold:
                if variant_same_shape(gw, v, gold[gw], phones(v)):
                    add(v, "spelling_variant", "Gold %s variant (corpus)" % gw)

    # 7. governed lexicon rows (owner rulings, curated/native/audit fixes, व
    profile.write("spelling_variants_complete\n")
    #    exceptions) that are not already covered. Auto-generated OOV rows are
    #    deliberately excluded: the audit has shown they can carry stale readings.
    AUTH_TAGS = ("owner", "gold", "curated", "native", "strict", "audit", "fix",
                 "va_", "kshm", "manual", "vada", "custom", "daily", "group1")
    for ln in io.open(LEX, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) < 6 or q[0].startswith("#"):
            continue
        prov = q[5]
        if q[0] in rows or not any(t in prov for t in AUTH_TAGS):
            continue
        add(q[0], "lexicon", "lexicon:" + prov, " ".join(q[1].split()))

    # 8. numerals: cardinals 1-100 and ordinals 1-31 (both anusvara/chandrabindu)
    profile.write("lexicon_rows_complete\n")
    DEV = "०१२३४५६७८९"
    def dev(n):
        return "".join(DEV[int(d)] for d in str(n))
    num_added = 0
    for n in range(1, 101):
        num_added += add(dev(n), "numeral", "cardinal %d" % n)
    for n in range(1, 32):
        for suf in ("औं", "औँ"):
            num_added += add(dev(n) + suf, "numeral", "ordinal %d" % n)

    # 9. owner rulings and the review ledger (highest precedence). Gold rows
    profile.write("numerals_complete\n")
    #    stay byte-for-byte (guarded by test_every_gold_row_is_present_exactly);
    #    an owner reading that contradicts Gold is written to owner_conflicts.tsv
    #    instead of silently overwriting the authoritative file.
    from nspc.core import inventory as INV
    conflicts = []

    def _owner_set(word, reading, prov, source):
        p = " ".join((reading or "").split())
        if not p:
            stats["skip_owner:empty"] += 1
            return False
        bad = [t for t in p.split() if t not in INV.VALID]
        if bad:
            stats["skip_owner:invalid_token"] += 1
            conflicts.append([word, p, "invalid-token:" + ",".join(bad), source])
            return False
        if word in gold:
            if p != gold[word]:
                conflicts.append([word, p, "gold=" + gold[word], source])
            return False
        cur = rows.get(word)
        if cur is not None and " ".join(cur[1].split()) == p:
            return False
        rows[word] = [word, p, to_ipa(p.split()), wtype(word, prov), prov, source, ""]
        stats["add:" + prov] += 1
        return True

    def _field(q, h, col):
        i = h.get(col)
        return q[i].strip() if i is not None and len(q) > i else ""

    # 9a. explicit owner rulings: VERIFIED rows are authoritative; CORRUPT rows
    #     are removed because the spelling itself is invalid.
    owner_corrupt = set()
    with io.open(RULINGS, encoding="utf-8-sig") as f:
        rs = [ln.rstrip("\n").split("\t") for ln in f]
    h = {c: i for i, c in enumerate(rs[0])}
    for q in rs[1:]:
        w = _field(q, h, "word")
        if not w or w == "word":
            continue
        if _field(q, h, "status").upper() == "CORRUPT":
            owner_corrupt.add(w)
        elif _field(q, h, "status").upper() == "VERIFIED":
            src = "owner_rulings.tsv:" + (_field(q, h, "batch") or "verified")
            _owner_set(w, _field(q, h, "phones"), "owner_ruling", src)
    for w in owner_corrupt:
        if w in gold:
            conflicts.append([w, "", "gold-row-cannot-be-removed", "owner_rulings.tsv:CORRUPT"])
        else:
            rows.pop(w, None)
            stats["remove:owner_corrupt"] += 1

    # 9b. owner_review_*.tsv and review_ledger.tsv. KEEP/CORRECT/FIX readings
    #     are admitted; HOLD/CORRUPT are removed; a misspelling's correction
    #     target is made present so the trained model sees the real word.
    reviews = []
    for path in REVIEWS + ([LEDGER] if os.path.exists(LEDGER) else []) + sorted(
            glob.glob(os.path.join(ROOT, "data", "verified", "automatic_reviews*.tsv"))):
        with io.open(path, encoding="utf-8-sig") as f:
            rs = [ln.rstrip("\n").split("\t") for ln in f]
        if not rs:
            continue
        h = {c: i for i, c in enumerate(rs[0])}
        for q in rs[1:]:
            w = _field(q, h, "word")
            if not w or w == "word":
                continue
            reviews.append((w, _field(q, h, "verdict").upper(),
                            _field(q, h, "reading"),
                            _field(q, h, "correction_of"),
                            os.path.basename(path),
                            _field(q, h, "ruled_by") or "owner"))
    for w, verdict, reading, target, src, by in reviews:
        by_lower = by.strip().lower()
        if by_lower == "automatic_rule_review":
            if verdict == "KEEP":
                # A structural observation is useful only if still reproducible.
                # It is NOT equivalent to a native/owner listening judgment.
                if reading and reading == phones(w):
                    _owner_set(w, reading, "auto_rule_confirmation", src + ":KEEP")
                else:
                    stats["skip_auto:stale_or_changed"] += 1
            elif verdict in ("HOLD", "CORRUPT"):
                rows.pop(w, None)
            # The coordinator deliberately never creates CORRECT for this class.
            continue
        agent = by_lower == "agent"
        if verdict in ("CORRUPT", "HOLD"):
            if w in gold:
                conflicts.append([w, reading, "gold-row-cannot-be-removed", src + ":" + verdict])
            else:
                rows.pop(w, None)
                stats["remove:" + verdict.lower()] += 1
        elif verdict in ("CORRECT", "FIX"):
            _owner_set(w, reading, "audit_correction" if agent else "owner_correction",
                       src + ":" + verdict)
        elif verdict == "KEEP":
            # A confirmation must reproduce the current engine. Only explicit
            # corrections may intentionally differ in the training export.
            fresh = phones(w)
            if not reading or " ".join(reading.split()) != fresh:
                if w not in gold:
                    rows.pop(w, None)
                conflicts.append([w, reading, "KEEP needs re-review (current=" + fresh + ")",
                                  src + ":KEEP"])
                stats["hold_inconsistent_keep"] += 1
            elif w in rows:
                if " ".join(rows[w][1].split()) != " ".join(reading.split()):
                    conflicts.append([w, " ".join(reading.split()), "kept=" + rows[w][1], src + ":KEEP"])
            else:
                _owner_set(w, reading,
                           "audit_confirmation" if agent else "owner_confirmation",
                           src + ":KEEP")
        if target and " " not in target and target not in rows and target not in gold:
            _owner_set(target, phones(target),
                       "audit_target" if agent else "owner_target",
                       "correction target of " + w)

    order = {"verified": 0, "owner_ruling": 1, "owner_correction": 2,
             "owner_confirmation": 3, "owner_target": 4,
             "audit_correction": 2.5, "audit_confirmation": 3.5, "audit_target": 4.5,
             "inflection": 5, "composition": 6, "gold_variant": 7,
             "silver_match": 8, "converb": 9, "spelling_variant": 10,
             "lexicon": 11, "numeral": 12, "auto_rule_confirmation": 12.5}
    out_rows = sorted(rows.values(), key=lambda r: (order.get(r[4], 13), r[0]))
    profile.write("review_rows_complete\n")
    atomic_lines(OUT, ["word\tphones\tipa\tword_type\tprovenance\tsource\tfreq\n"] +
                 ["\t".join(r) + "\n" for r in out_rows])

    atomic_lines(CONFLICTS, ["word\towner_reading\treason\tsource\n"] +
                 ["\t".join(c) + "\n" for c in conflicts])

    print("total", len(out_rows))
    print("provenance", dict(Counter(r[4] for r in out_rows)))
    print("word_type", dict(Counter(r[3] for r in out_rows)))
    print("numerals added", num_added)
    print("owner stats", {k: v for k, v in stats.items() if "owner" in k})
    print("conflicts", len(conflicts), "->", CONFLICTS)
    print("file", OUT)
    print("no automatic Google/Silver reference rows")
    print("excluded legacy agreement candidates", stats["excluded:silver_match_and_legacy_external_agreement"])
    faulthandler.cancel_dump_traceback_later()
    profile.close()


def main():
    parser = argparse.ArgumentParser(description="Rebuild reviewed + derived reference data, never Google-as-Gold")
    parser.add_argument("--root", default=ROOT, help="checkout containing data/ and audit/ inputs")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    for name, relative in {
        "GOLD": "data/gold/gold.tsv",
        "CAND": "audit/loop/GOLD_CANDIDATES_20261209.tsv",
        "CORPUS": "audit/corpus_vocabulary.txt",
        "LEX": "nspc/data/verified_lexicon.tsv",
        "OUT": "data/gold/gold_extended.tsv",
        "RULINGS": "data/verified/owner_rulings.tsv",
        "LEDGER": "data/verified/review_ledger.tsv",
        "CONFLICTS": "data/verified/owner_conflicts.tsv",
    }.items():
        globals()[name] = os.path.join(root, *relative.split("/"))
    globals()["REVIEWS"] = sorted(glob.glob(os.path.join(root, "data", "verified", "owner_review_*.tsv")))
    _build_gold_extended()


if __name__ == "__main__":
    main()


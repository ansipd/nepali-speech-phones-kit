# -*- coding: utf-8 -*-
"""
tools/lex_host_shadow_lib.py
=====================================================================
LEXICAL HOST COMPOSITION AUDIT — SHADOW library (AUDIT ONLY).

Nothing here is imported by nspc/; production behavior is untouched.
The library exists to (a) inventory lexical hosts that participate in
morphological composition, (b) measure the LEX-HOST divergence gap,
and (c) evaluate a PROPOSED relational composition architecture in
shadow:

    1. validate the morphological boundary  (UNCHANGED production gates)
    2. identify the host                    (exact morphological parse)
    3. pronounce the host through the permitted host pipeline
       (lexicon.process under the evaluation-mode predicate)
    4. preserve the legitimate lexical host identity
    5. explicit boundary transformation     (relational: none beyond
       host-state preservation; attachment phones appended as-is)
    6. append the attachment pronunciation

Evaluation-mode safety mirrors tools/evaluate_gold_leakage.py exactly:
a TOKEN_OVERRIDE that is bypassed standalone in a mode is ALSO bypassed
when the word is used as a morphological host in that mode. A test pins
this equivalence against LeakageAwareLexicon for every entry.
"""
import os
import sys
import csv
import glob
import unicodedata
from collections import Counter

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.join(_here, "..")
if _root not in sys.path:
    sys.path.insert(0, _root)

from nspc.core import lexicon as _lex            # noqa: E402
from nspc.core import normalize as _nz           # noqa: E402
from nspc.core import rules as _rules            # noqa: E402
from nspc.core import boundary as _boundary      # noqa: E402
from nspc import phonemize_word                  # noqa: E402

VERIFIED_LEXICON_PATH = os.path.join(_root, "nspc", "data", "verified_lexicon.tsv")
CORPUS_GLOB = os.path.join(_root, "data", "eval", "iriis", "batches", "batch_*.tsv")
from nspc.core import resources as _res           # noqa: E402
GOLD_PATH = _res.gold_path()

MODES = ("NORMAL", "NO_GOLD_DERIVED", "RULE_GENERALIZATION")


def norm(w):
    return unicodedata.normalize("NFC", w.strip())


def load_provenance():
    """word -> {phones_source, entry_kind, exception_type, verification_scope}."""
    prov = {}
    with open(VERIFIED_LEXICON_PATH, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) < 11:
                continue
            prov[p[0]] = {
                "phones_source": p[10].strip(),
                "entry_kind": p[8].strip(),
                "exception_type": p[3].strip(),
                "verification_scope": p[9].strip(),
            }
    return prov


# ---------------------------------------------------------------------------
# Evaluation-mode override predicate.
# MUST stay behaviorally identical to
# evaluate_gold_leakage.LeakageAwareLexicon._should_skip_override
# (equivalence pinned by tests/test_lex_host_composition_audit.py).
# ---------------------------------------------------------------------------
_GENUINE_EXCEPTION_TYPES = {
    "LEXICAL_PRONUNCIATION",
    "VA_EXCEPTION",
    "LOANWORD_PRONUNCIATION",
}


def should_skip_override(word, entry, mode, prov=None):
    """True when `mode` bypasses this word's whole-word override."""
    if mode == "NORMAL":
        return False
    if entry is None or entry.get("tokens") is None:
        return False
    prov = prov or load_provenance()
    meta = prov.get(word)
    if meta is None:
        # unknown provenance: behave like NORMAL (no skip). Production
        # entries always carry provenance; this is a fail-open guard only.
        return False
    phones_source = meta.get("phones_source", "")
    entry_kind = meta.get("entry_kind", "")
    exception_type = meta.get("exception_type", "")
    if mode == "NO_GOLD_DERIVED":
        return phones_source == "GOLD_DERIVED" and entry_kind == "TOKEN_OVERRIDE"
    if mode == "RULE_GENERALIZATION":
        if entry_kind == "TOKEN_OVERRIDE":
            if exception_type in _GENUINE_EXCEPTION_TYPES:
                return False
            if phones_source == "NATIVE":
                return False
            return True
        return False
    return False


def process_mode(word, mode="NORMAL", lx=None, prov=None):
    """Public-pipeline word processing under an evaluation mode.

    Returns (tokens, branch, source) where source is the underlying
    pipeline's source, or 'rule' when the override was bypassed.

    Promotion 2026-08-25 (N1 fix): the mode is threaded into the engine
    itself (lexicon.process eval_mode), so internal compositions honor it
    too; the external skip below remains for byte-parity with the original
    harness semantics."""
    lx = lx or _lex.default()
    s = _nz.canonicalize(word)
    entry = lx._entries.get(s)
    prov = prov or load_provenance()
    key = norm(word)
    skip = should_skip_override(key, entry, mode, prov)
    tokens, _tags, branch, _retain, source = lx.process(
        word, eval_mode=mode if mode in ("NORMAL", "NO_GOLD_DERIVED",
                                         "RULE_GENERALIZATION") else "NORMAL")
    if skip:
        return tokens, branch if source != "rule" else "rule-bypassed", \
            "rule" if source == "rule" else "rule-bypassed"
    return tokens, branch, source


# ---------------------------------------------------------------------------
# Lexical-host inventory
# ---------------------------------------------------------------------------
def token_override_words():
    """All TOKEN_OVERRIDE words whose phones are compiled (NATIVE/GOLD_DERIVED)."""
    out = []
    for w, meta in load_provenance().items():
        if meta["entry_kind"] == "TOKEN_OVERRIDE" and \
                meta["phones_source"] in ("NATIVE", "GOLD_DERIVED"):
            out.append(w)
    return sorted(out)


def compile_scoped_flags(lx=None):
    """Force lazy SCHWA_EXCEPTION compilation so entries expose scoped flags."""
    lx = lx or _lex.default()
    for w, meta in load_provenance().items():
        if meta["exception_type"] != "SCHWA_EXCEPTION":
            continue
        e = lx._entries.get(_nz.canonicalize(w))
        if e is not None and e.get("needs_scoping"):
            lx.process(w)
    return lx


def host_inventory(lx=None):
    """host -> inventory record for every word carrying active lexical
    pronunciation information (full-LEX overrides, scoped LEX-SCHWA
    overrides, and verified /w/ MORPH stems)."""
    lx = compile_scoped_flags(lx or _lex.default())
    prov = load_provenance()
    inv = {}
    for w in token_override_words():
        s = _nz.canonicalize(w)
        e = lx._entries.get(s)
        if e is None:
            continue
        scoped = bool(e.get("scoped"))
        meta = prov.get(w, {})
        try:
            toks, _t, _tg, _r, src = lx.process(w)
            branch = None
        except Exception:
            toks, src = [], "?"
        rule_toks, _steps = _rules.segment(s, _nz.auto_tag(s))
        kind = "LEX-SCHWA" if scoped else "FULL_LEX"
        inv[w] = {
            "kind": kind,
            "phones_source": meta.get("phones_source", ""),
            "exception_type": meta.get("exception_type", ""),
            "verification_scope": meta.get("verification_scope", ""),
            "standalone_tokens": list(toks),
            "standalone_branch": "LEX-SCHWA" if scoped else "LEX",
            "rule_tokens": list(rule_toks),
        }
    # verified /w/ stems (MORPH path already preserves these)
    for w in sorted(_rules._MORPH_STEMS):
        s = _nz.canonicalize(w)
        if s in inv:
            inv[s]["also_morph_stem"] = True
            continue
        try:
            toks, _t, br, _r, src = lx.process(w)
        except Exception:
            continue
        rule_toks, _steps = _rules.segment(s, _nz.auto_tag(s))
        inv[w] = {
            "kind": "MORPH_STEM",
            "phones_source": "",
            "exception_type": "",
            "verification_scope": "",
            "standalone_tokens": list(toks),
            "standalone_branch": br,
            "rule_tokens": list(rule_toks),
        }
    return inv


def delta_class(a, b):
    """Classify the phone delta between two token lists (schwa-only vs
    segmental subclasses). Returns (cls, detail)."""
    if a == b:
        return "SAME", ""
    import difflib
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    schwa_only = True
    details = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        ra, rb = a[i1:i2], b[j1:j2]
        if all(t == "a" for t in ra + rb):
            continue
        schwa_only = False
        details.append("%s:%s>%s" % (tag, ",".join(ra), ",".join(rb)))
    if schwa_only:
        return "SCHWA_STATE_DELTA", ";".join(details)
    txt = ";".join(details)
    if any(v in txt.split(",") for v in ("w", "v")) and \
            all(d in ("w", "v", "b") for d in
                [t for d_ in details for t in d_.split(":")[-1].split(",")]):
        pass
    # finer classes
    va_like = any(("w" in rb or "v" in rb or "b" in rb) and
                  all(x in ("w", "v", "b") for x in rb)
                  for tag, i1, i2, j1, j2 in sm.get_opcodes()
                  for rb in [b[j1:j2]] if tag != "equal")
    if va_like and len(details) <= 2:
        return "VA_MAPPING_DELTA", txt
    nasal_like = any("~" in x for x in txt.replace(">", ",").split(","))
    if nasal_like:
        return "NASAL_STATE_DELTA", txt
    vowel_like = all(all(x in ("a", "e", "i", "o", "u", "ai", "au")
                         for x in d_.split(":")[-1].split(",")) for d_ in details)
    if vowel_like:
        return "VOWEL_QUALITY_DELTA", txt
    return "SEGMENTAL_DELTA", txt


# ---------------------------------------------------------------------------
# Attachment classification
# ---------------------------------------------------------------------------
_PLURAL = {"हरू", "हरु"}


def classify_remainder(rest):
    """Classify a productive attachment remainder (boundary viramas already
    stripped). Returns (class, detail) or None if not recognized morphology."""
    if not rest:
        return None
    rels = sorted(_rules._RELATIONAL_ELEMENTS, key=len, reverse=True)
    vibh = _boundary.VIBHAKTI
    post = set(_rules._POSTPOS_SET)
    if rest in rels:
        return "RELATIONAL", rest
    if rest in vibh:
        return "VIBHAKTI", rest
    if rest in _PLURAL:
        return "PLURAL", rest
    for pl in sorted(_PLURAL, key=len, reverse=True):
        if rest.startswith(pl):
            tail = rest[len(pl):]
            if tail in vibh:
                return "PLURAL_VIBHAKTI", pl + "+" + tail
            if tail in post:
                return "PLURAL_POSTPOS", pl + "+" + tail
    # longest relational element suffix inside a chain (अनुसारको etc.)
    for rel in rels:
        if rest.endswith(rel) and len(rest) > len(rel):
            head = rest[:len(rest) - len(rel)]
            if head in vibh or head in post or head in _PLURAL:
                return "RELATIONAL_CHAIN", head + "+" + rel
    for v in sorted(vibh | post, key=len, reverse=True):
        if rest.startswith(v):
            tail = rest[len(v):]
            sub = classify_remainder(tail)
            if sub:
                return "VIBHAKTI_" + sub[0], v + "+" + str(sub[1])
    derivs = sorted(_rules._MORPH_DERIVATIVES, key=len, reverse=True)
    for d in derivs:
        if rest.startswith(d):
            tail = rest[len(d):]
            if not tail:
                return "DERIVATIONAL", d
            sub = classify_remainder(tail)
            if sub:
                return "DERIVATIONAL_" + sub[0], d + "+" + str(sub[1])
    comp_sufs = sorted(getattr(_rules, "_COMPOUND_SUFFIXES", set()),
                       key=len, reverse=True)
    for c in comp_sufs:
        if rest.endswith(c) and len(rest) > len(c):
            return "COMPOUND_SUFFIX", c
    conts = sorted(_rules._COMPOUND_CONTINUATIONS, key=len, reverse=True)
    for c in conts:
        if rest.startswith(c):
            tail = rest[len(c):]
            if not tail or _rules._is_productive_attachment(
                    _rules._strip_boundary_viramas(tail)):
                return "COMPOUND_CONTINUATION", c
    if _rules._is_productive_attachment(rest):
        return "OTHER_ATTACHMENT", rest
    return None


def strip_boundary_viramas(rest):
    return _rules._strip_boundary_viramas(rest)


# ---------------------------------------------------------------------------
# Production-faithful morphology recognition (mirror of rules.segment loops)
# ---------------------------------------------------------------------------
def production_morphology(s, tags=None):
    """Mirror the production recognition order of rules.segment():

      1. relational splitter (_find_relational_boundary + gate +
         already-handled exclusion)
      2. R7 join loops (postposition -> number-compound -> compound-suffix)
         with IDENTICAL guards (consonant-base join search, matra/nasal
         interlude allowance, virama-chain blocks, curated negative sets)

    Returns list of records: {'class': ..., 'element': ..., 'host': ...}
    for every boundary production recognizes. Used ONLY to keep this audit's
    inventory free of raw-suffix coincidences that production itself rejects.
    """
    from nspc.core import normalize as nz
    s2 = nz.canonicalize("".join(s)) if not isinstance(s, str) else \
        nz.canonicalize(s)
    recs = []
    # 1) relational splitter -------------------------------------------------
    bl = _rules._find_relational_boundary(list(s2))
    if bl is not None:
        host_len, rel_len = bl
        host_w, rel_w = s2[:host_len], s2[host_len:]
        rel_canon = nz.canonicalize(rel_w)
        gated_ok = True
        if rel_canon in _boundary.NEW_GATED_RELATIONAL:
            gated_ok = _boundary.classify(s2) == "relational"
        already = any(rel_canon.endswith(nz.canonicalize(p))
                      for p in _rules._POSTPOS_SET) or \
            any(rel_canon.endswith(nz.canonicalize(c))
                for c in _rules._COMPOUND_SUFFIXES)
        if gated_ok and not already:
            recs.append({"class": "RELATIONAL", "element": rel_w,
                         "host": host_w})
            return recs
    # 2) R7 join loops --------------------------------------------------------
    VI_RAMA = getattr(_rules, "VI_RAMA", "\u094d")
    matra_nasal = _rules._MATRA_NASAL_SET

    def _find_join(host):
        j = -1
        for k in range(len(host) - 1, -1, -1):
            if _rules._is_consonant_base(host[k]) and \
                    (k + 1 >= len(host) or host[k + 1] != VI_RAMA):
                j = k
                break
        if j < 0:
            return None
        start = len(host)
        for m in range(j + 1, start):
            if host[m] not in matra_nasal:
                return None
        return j

    remaining = s2
    while True:
        matched = None
        for suf in sorted(_rules._POSTPOS_SET, key=len, reverse=True):
            if remaining.endswith(suf) and len(remaining) > len(suf):
                host = remaining[:len(remaining) - len(suf)]
                if _find_join(host) is not None:
                    matched = ("POSTPOSITION", suf, host)
                    break
                break  # production breaks the for-loop on first candidate
        if matched is None:
            for suf in sorted(_rules._NUM_COMPOUND_SUFFIXES,
                              key=len, reverse=True):
                if remaining.endswith(suf) and len(remaining) > len(suf):
                    host = remaining[:len(remaining) - len(suf)]
                    if _find_join(host) is not None:
                        matched = ("NUMBER_COMPOUND", suf, host)
                        break
        if matched is None:
            for suf in sorted(_rules._COMPOUND_SUFFIXES, key=len, reverse=True):
                if remaining.endswith(suf) and len(remaining) > len(suf):
                    if suf == "रत" and remaining in _rules._RAT_NOT_COMPOUND:
                        continue
                    if suf in ("वाद", "वादी") and \
                            remaining in _rules._VAD_NOT_COMPOUND:
                        continue
                    if suf == "माथि" and \
                            remaining in _rules._MATHI_NOT_COMPOUND:
                        continue
                    if suf == "ता" and remaining in _rules._TAA_NOT_COMPOUND:
                        continue
                    host = remaining[:len(remaining) - len(suf)]
                    if _find_join(host) is not None:
                        matched = ("COMPOUND_SUFFIX", suf, host)
                        break
        if matched is None:
            break
        cls, suf, host = matched
        recs.append({"class": cls, "element": suf, "host": host})
        remaining = host
    recs.reverse()
    return recs


def production_recognizes_pair(host, word, cls):
    """True when production morphology actually recognizes the outermost
    boundary of `word` consistent with attachment class `cls`."""
    s = _nz.canonicalize(word)
    h = _nz.canonicalize(host)
    recs = production_morphology(s)
    if not recs:
        return False
    outer = recs[0]
    # the recognized host must be compatible with the claimed split point;
    # allow chained recognitions (e.g. हरूले -> POSTPOSITION after COMPOUND)
    chain_hosts = {r["host"] for r in recs} | {s}
    if h not in chain_hosts:
        return False
    c = outer["class"]
    if cls.startswith("RELATIONAL"):
        return any(r["class"] == "RELATIONAL" for r in recs)
    if cls.startswith("VIBHAKTI"):
        return any(r["class"] == "POSTPOSITION" and
                   _boundary.is_vibhakti(r["element"]) for r in recs)
    if cls == "COMPOUND_SUFFIX":
        return any(r["class"] in ("COMPOUND_SUFFIX", "NUMBER_COMPOUND")
                   for r in recs)
    # Registry-exact classes (PLURAL / DERIVATIONAL / OTHER_ATTACHMENT /
    # CONTINUATION): production has no dedicated join loop for these
    # registries, so acceptance requires only that production's recognized
    # boundaries do not CONTRADICT the claimed split (i.e. every recognized
    # boundary consumes a region that starts at or after our split point,
    # or there is no boundary at all).
    for r in recs:
        if len(_nz.canonicalize(r["host"])) < len(h):
            return False
    return True


# ---------------------------------------------------------------------------
# Corpus loading
# ---------------------------------------------------------------------------
def load_corpus():
    words = Counter()
    n_sent = 0
    for p in sorted(glob.glob(CORPUS_GLOB)):
        with open(p, encoding="utf-8") as fh:
            reader = csv.DictReader(fh, delimiter="\t")
            for row in reader:
                sent = row.get("sentence", "")
                if not sent:
                    continue
                n_sent += 1
                for tok in sent.split():
                    w = norm(tok)
                    if w:
                        words[w] += 1
    return words, n_sent


def load_gold():
    gold = {}
    with open(GOLD_PATH, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            w = norm(row.get("word", ""))
            ph = row.get("phones", "").strip()
            if w and ph:
                gold[w] = ph
    return gold


# ---------------------------------------------------------------------------
# Proposed shadow composition (RELATIONAL first)
# ---------------------------------------------------------------------------
def shadow_relational_compose(word, mode="NORMAL", lx=None, prov=None, inv=None,
                              composition_safe=None):
    """Proposed architecture, RELATIONAL class only.

    composition_safe:
        None        -> P1 propagate-all: host realized through the
                       mode-permitted public pipeline (lexical identity
                       preserved whenever the mode allows the override).
        set()/other -> P2 policy-gated: hosts NOT in the set are realized
                       with the plain rule segmenter (STANDALONE_ONLY
                       default), making the layer byte-inert vs today.

    Returns (tokens, meta) or (None, reason).
    meta: {host, rel, host_tokens, host_pipeline, host_kind}
    """
    s = _nz.canonicalize(word)
    lx = lx or _lex.default()
    prov = prov or load_provenance()
    # --- upstream layers own these words; the splitter is unreachable ----
    entry = lx._entries.get(s)
    if entry is not None and entry.get("tokens") is not None and \
            not should_skip_override(norm(word), entry, mode, prov):
        return None, "unreachable-whole-word-override"
    if _rules._verified_stem_attachment(s) is not None:
        return None, "unreachable-morph-stem"
    bl = _rules._find_relational_boundary(list(s))
    if bl is None:
        return None, "no-relational-boundary"
    host_len, rel_len = bl
    host_w, rel_w = s[:host_len], s[host_len:]
    rel_canon = _nz.canonicalize(rel_w)
    # identical gate semantics as production segment(): only NEW gated
    # elements are boundary-checked; legacy members keep validated behavior.
    if rel_canon in _boundary.NEW_GATED_RELATIONAL and \
            _boundary.classify(s) != "relational":
        return None, "gate-rejected"
    _already = any(rel_canon.endswith(_nz.canonicalize(p))
                   for p in _rules._POSTPOS_SET) or \
        any(rel_canon.endswith(_nz.canonicalize(c))
            for c in _rules._COMPOUND_SUFFIXES)
    if _already:
        return None, "already-handled"
    host_key = norm(host_w)
    hentry = lx._entries.get(host_w)
    policy_allows_lexical = (composition_safe is None or
                             host_key in composition_safe)
    if should_skip_override(host_key, hentry, mode, prov) or \
            not policy_allows_lexical:
        host_tokens, _steps = _rules.segment(host_w, _nz.auto_tag(host_w))
        host_pipeline = ("rule(mode-bypassed)" if
                         should_skip_override(host_key, hentry, mode, prov)
                         else "rule(policy-standalone-only)")
    else:
        host_tokens, _t, _br, _r, _src = lx.process(host_w, eval_mode=mode)
        host_pipeline = "lexicon"
    rel_tokens, _steps = _rules.segment(rel_w, _nz.auto_tag(rel_w))
    return host_tokens + rel_tokens, {
        "host": host_w, "rel": rel_w,
        "host_tokens": host_tokens, "rel_tokens": rel_tokens,
        "host_pipeline": host_pipeline,
        "host_kind": (inv or {}).get(host_key, {}).get("kind", ""),
    }


def current_production_tokens(word):
    toks, _t, _tg, _r, _src = _lex.default().process(word)
    return toks

# -*- coding: utf-8 -*-
"""
nspc/core/lexicon.py
=====================================================================
Seed lexicon + OOV rule fallback (the Ampixa-beating design point).

  - LOAD the 7282-row Academy-consistent seed from the packaged compact TSV
    (exported once from data/lexicon_seed_source.xlsx by
    tools/export_runtime_data.py; sheets: Nouns, Verbs, O1_Tadbhava,
    O2_Conjunction, O3_pan, Summary).
  - LOOKUP a word -> its pre-validated (tokens, tags, branch, retain).
  - OOV FALLBACK: if a word is NOT in the lexicon, run U5 rules (the same
    engine validated 100% on the regression + held-out), never a blind
    letter fallback. This is the structural fix for Ampixa's ~5% OOV errors.

The lexicon stores the FINAL-SCHWA decision + etymology tags. The actual
segmental tokens are recomputed by rules.py (single source of truth) so the
lexicon and rules never diverge.

RESOURCES (production-readiness §2): runtime lexical data ships inside the
installable package (nspc/data/*.tsv) and is located via importlib.resources
(nspc.core.resources). No openpyxl is required at runtime: the research
seed xlsx is exported once to a compact TSV by tools/export_runtime_data.py.
"""
from . import normalize as _nz
from . import rules as _rules
from . import resources as _res
from . import schwa_scope as _schwa_scope
from . import composition as _composition
from . import neural_g2p as _neural
# (2026-09-15, audit 3.3) u5 is now a single module-level import. It used to
# be re-imported lazily at five call sites for no reason: lexicon -> u5_reference
# -> rules is acyclic (rules does NOT import lexicon or u5_reference), so there
# is no circular-import pressure here. (rules.py must still import u5 lazily —
# u5_reference imports rules at module scope, so hoisting there would cycle.)
from .u5_reference import u5

import os
import threading
import warnings

# ---------------------------------------------------------------------------
# OWNER RULING 2026-11-08 - visarga (ः, U+0903) is ORTHOGRAPHICALLY SILENT.
#
# "ः visarga just ignore it ... it should not make any differences." It must
# contribute no phone AND must not change the final-schwa decision: WORDः has
# to read exactly like WORD. The old engine already emitted no H token, but it
# still used a word-final ः to decide whether the preceding consonant kept its
# schwa (Tatsama तः/शः/नः/यः RETAIN vs "decorative" DROP). Depending on the
# word shape that made ः ADD, DELETE or MOVE an /a/ - three different
# directions for one silent character.
#
# FROZEN LEXICAL EVIDENCE is not a visarga effect. Some ः-words are Gold-
# attested standalone lexemes whose final /a/ belongs to the WORD, not to the
# character. Owner's explicit example: पुन has two meanings - the caste /
# surname deletes the last schwa (pun), while the "again / repeat" homograph
# retains it (puna), and पुनः is that second word. Those readings are Gold /
# governed-lexicon evidence and must not be re-derived. A homograph contrast
# is a lexical fact, NOT a reason to keep a visarga-driven schwa rule.
#
# Resolution order: (1) an exact governed lexicon row always wins; (2) a
# Gold-attested standalone ः-word keeps its frozen surface reading; (3) a
# productively derived TATSAMA adverb in -तः keeps its suffix, because its
# final /a/ belongs to the SUFFIX (owner 2026-11-08: "retains schwa
# automatically, not by visarga"); (4) a single TRAILING ः on any other word
# is dropped BEFORE lookup, auto_tag, U5 and segmentation - so WORD and
# WORDः are literally the same input and must produce the same phones.
#
# MEDIAL ः is NOT touched. In live text it occurs inside frozen lexical
# compounds where the /a/ belongs to the MORPHEME, not to the character:
#   पुनःस्थापना / पुनःसंरचना / पुनःपुनः  - "repeat" पुन = puna
#   सुखदुःख / दुःखद / निःशुल्क         - Gold-attested tatsama
# Stripping there would erase the /a/ of the "repeat" homograph, which the
# owner explicitly said is a property of the WORD ("पुन is puna, retains
# schwa automatically, not by visarga").
#
# Numeric guard: news text also uses ः as a time/score colon (१ः१, ६ः०३,
# मितिः२०७६, २८ः). Stripping it would turn १ः१ into ११ ("eleven"), so a
# token containing any digit is left untouched - punctuation, not a word
# visarga.
#
# NOTE: the -तः guard is a LEXICAL class, not a visarga effect. The other
# Tatsama endings (शः/नः/यः) are all frozen Gold words already covered by
# (2); in live text they are decorative colons and are stripped by (4).
# ---------------------------------------------------------------------------
_VISARGA = "\u0903"
_TATSAMA_TAH = "\u0924\u0903"          # तः
_DIGIT_CHARS = frozenset("0123456789\u0966\u0967\u0968\u0969"
                         "\u096a\u096b\u096c\u096d\u096e\u096f")


def _visarga_variant_form(s, standalone):
    """Return the spelling the engine should actually phonemise.

    `standalone` is the Gold-attested standalone vocabulary. Frozen evidence
    is returned unchanged; a decorative trailing ः collapses to the bare
    spelling; a medial ः (frozen compound) is left alone.
    """
    if not s.endswith(_VISARGA):
        return s
    if any(ch in _DIGIT_CHARS for ch in s):
        return s
    bare = s[:-1]
    if _VISARGA in bare:            # medial visarga: frozen lexical compound
        return s
    if s in standalone:
        return s
    if s.endswith(_TATSAMA_TAH):
        return s
    return bare


# Visible diagnostics for scoped-schwa anchor failures (Phase N contract:
# fail safe, never silently fall back to the frozen historical phones).
#
# BOUNDED: ANCHOR_FAILURES retains only the first _ANCHOR_FAILURE_SAMPLE
# occurrences for inspection, while ANCHOR_FAILURE_COUNT counts every
# occurrence. A pathological input (or a long batch run) therefore cannot grow
# this list without limit, and the total is still fully accounted for - a
# plain unbounded list would leak memory and hide how often this actually
# fires.
_ANCHOR_FAILURE_SAMPLE = 100
ANCHOR_FAILURES = []          # bounded sample of (word, [failures])
ANCHOR_FAILURE_COUNT = 0      # total occurrences (O(1) memory)

# (2026-09-15, audit P2-4 d/e) Silent-data-loss diagnostics. The loaders used
# to skip malformed rows and duplicate seed words with no signal, so a broken
# data file would silently drop entries. These bounded samples + totals make
# that visible without spamming (mirrors ANCHOR_FAILURES).
_MALFORMED_LEXICON_SAMPLE = []
_MALFORMED_LEXICON_COUNT = 0
_DUPLICATE_SEED_SAMPLE = []
_DUPLICATE_SEED_COUNT = 0
# warn at most once per process for each diagnostic (a singleton Lexicon would
# otherwise warn on every construction, which is noise).
_LOAD_DIAG_WARNED = set()


def record_anchor_failure(word, failures):
    """Record a scoped-schwa anchor failure: bounded sample + total count."""
    global ANCHOR_FAILURE_COUNT
    ANCHOR_FAILURE_COUNT += 1
    if len(ANCHOR_FAILURES) < _ANCHOR_FAILURE_SAMPLE:
        ANCHOR_FAILURES.append((word, list(failures)))


def record_malformed_lexicon_row(line_no, ncols):
    """(audit P2-4d) bounded sample + total for <11-column lexicon rows."""
    global _MALFORMED_LEXICON_COUNT
    _MALFORMED_LEXICON_COUNT += 1
    if len(_MALFORMED_LEXICON_SAMPLE) < 25:
        _MALFORMED_LEXICON_SAMPLE.append((line_no, ncols))


def record_duplicate_seed(word):
    """(audit P2-4e) bounded sample + total for duplicate seed words (the
    FIRST binding is kept; a later correction would otherwise be lost)."""
    global _DUPLICATE_SEED_COUNT
    _DUPLICATE_SEED_COUNT += 1
    if len(_DUPLICATE_SEED_SAMPLE) < 25:
        _DUPLICATE_SEED_SAMPLE.append(word)


def _phonetic(tokens, mode):
    """(2026-09-15, audit 3.5) The single definition of the phonetic-mode
    post-cleanup condition. `Lexicon.process` had this spelled out ten times as
    `if mode == 'phonetic': x = _rules._apply_phonetic_cleanup(x)`; a missed
    site would silently skip cleanup. All return paths now funnel through here."""
    if mode == 'phonetic':
        return _rules._apply_phonetic_cleanup(tokens)
    return tokens


from .numbers import CARDINALS_0_99 as _CARDINALS_0_99

_CLOSED_CARDINAL_WORDS = frozenset(_CARDINALS_0_99.values())


def _maybe_neural_refine(s, tokens, tags, eval_mode, override, use_neural,
                         steps=None):
    """Optionally refine rule-path phones using the NSPC Tiny Neural Transformer.

    Only fires on normal production rule-fallback paths (never overrides CLR
    sentence-context heteronyms, verified lexicon entries, closed-class Nepali
    cardinal number words, lexical/relational host compositions, or non-NORMAL
    leakage-free rule-evaluation modes).
    Returns (tokens, tags).
    """
    if eval_mode != "NORMAL" or override is not None:
        return tokens, tags
    if s in _CLOSED_CARDINAL_WORDS:
        return tokens, tags
    if steps and any(
        st.startswith(("lexical_host", "relational_boundary:"))
        for st in steps
    ):
        return tokens, tags
    enabled = _neural.is_enabled() if use_neural is None else bool(use_neural)
    # Rule-based by default: optional refinement requires explicit True or
    # NSPC_ENABLE_NEURAL=1. Corpus labeling must not silently select a model.
    if not enabled:
        return tokens, tags
    model = _neural.default_model()
    if model is None:
        return tokens, tags
    ntoks, meta = model.refine_rule_phones(s, tokens)
    if meta.get("changed"):
        tags = dict(tags)
        tags["neural_refined"] = True
        return ntoks, tags
    return tokens, tags

# Seed runtime resource name (exported from data/lexicon_seed_source.xlsx).
_SEED_RESOURCE = "seed_lexicon.tsv"
_LEXICON_RESOURCE = "verified_lexicon.tsv"
# Hand-curated entries (2026-09-15, audit 3.4): moved to a packaged TSV.
_CURATED_RESOURCE = "curated_lexicon.tsv"

# Map origin string -> etym tag kwargs for auto_tag
_ORIGIN_TAGS = {
    "native": {},
    "tadbhava": {},            # native derivative -> default C6
    "persian": {"foreign": True, "donor_schwa": False},
    "english": {"foreign": True, "donor_schwa": False},
}

# Terminal grammatical suffixes whose standalone form deletes the final
# inherent schwa (C6). When a compound ends in one of these, the final
# consonant's schwa is deleted REGARDLESS of any stored branch on the whole
# word — the stored branch reflects the head/stem, not the suffix. This is a
# principled, auditable rule (these suffixes have fixed schwa behavior), NOT a
# heuristic. It prevents the Kala-class "trailing ax" defect on compounds.
#
# Sourced from rules._SUFFIX_BEHAVIORS (Fix 4 of linguistic audit, 2026-07-24)
# so the lexicon, segmenter, and U5 all read the SAME suffix dictionary:
# ONE source of truth.
from .tables import _SUFFIX_BEHAVIORS as _SB
_TRAILING_DELETE_SUFFIXES = tuple(
    k for k, v in _SB.items() if v.get("retain_schwa") is False
)


def _origin_to_tags(origin):
    if origin is None:
        return {}
    o = str(origin).strip().lower()
    for key, tags in _ORIGIN_TAGS.items():
        if key in o:
            return dict(tags)
    return {}


class Lexicon:
    def __init__(self, path=None):
        self.path = path or _res.resource_path(_SEED_RESOURCE)
        self._entries = {}     # word -> {tags, branch, retain, origin, pos}
        self._scoped_ops = {}
        self._scoped_ops_lock = threading.Lock()
        self._load()

    def _scoped_ops_for(self, s, entry):
        """Thread-safe memoised compile of anchored schwa ops for a SCHWA_EXCEPTION entry."""
        if s in self._scoped_ops:
            return self._scoped_ops[s]
        ops = _schwa_scope.build_scoped_ops_for(s, entry["tokens"])
        with self._scoped_ops_lock:
            return self._scoped_ops.setdefault(s, ops)

    def _load(self):
        path = self.path
        if path is None or not os.path.exists(path):
            raise FileNotFoundError(
                "REQUIRED runtime seed resource %r not found at %s. "
                "Reinstall nspc or run tools/export_runtime_data.py."
                % (_SEED_RESOURCE, path))
        with open(path, encoding="utf-8") as fh:
            header = fh.readline()  # word,pos,origin,branch,pred
            for _lineno, line in enumerate(fh, start=2):
                line = line.rstrip("\n")
                if not line.strip():
                    continue
                parts = line.split("\t")
                if not parts or not parts[0].strip():
                    continue
                word = parts[0].strip()
                if not word or word == "Orthography":
                    continue
                pos = parts[1] if len(parts) > 1 and parts[1] else None
                origin = parts[2] if len(parts) > 2 and parts[2] else None
                branch = parts[3] if len(parts) > 3 and parts[3] else None
                pred = parts[4] if len(parts) > 4 and parts[4] else None
                if word in self._entries:
                    # (audit P2-4e) first-wins: a duplicate seed row is ignored.
                    # Record it instead of silently dropping the later row.
                    record_duplicate_seed(word)
                    continue
                tags = _origin_to_tags(origin)
                if str(pos).strip().lower() == "verb":
                    tags["verb"] = True
                if branch == "C3":
                    tags["func"] = True
                retain = (str(pred).strip().upper() == "Y")
                self._entries[word] = {
                    "tags": tags, "branch": branch, "retain": retain,
                    "origin": origin, "pos": pos, "seed": True,
                }
        if _DUPLICATE_SEED_COUNT and "dup" not in _LOAD_DIAG_WARNED:
            # (audit P2-4e) surface silent first-wins drops (once per process).
            _LOAD_DIAG_WARNED.add("dup")
            warnings.warn(
                "seed lexicon: %d duplicate word row(s) ignored (first wins); "
                "sample: %s" % (_DUPLICATE_SEED_COUNT,
                                _DUPLICATE_SEED_SAMPLE[:5]),
                RuntimeWarning, stacklevel=2)
        self._load_curated()
        self._load_gold_overrides()

    def _load_gold_overrides(self):
        """Compile token-based pronunciation overrides from the AUTHORITATIVE
        labeled lexicon (the packaged verified_lexicon.tsv, single
        source-of-truth for verified exceptions), located via importlib.resources.

        Schema columns (index):
          0 word, 1 verified_phones, 2 engine_phones, 3 exception_type,
          4 phenomenon, 5 source_batch, 6 native_verified, 7 retain,
          8 entry_kind, 9 verification_scope, 10 phones_source, 11 notes

        Only rows with entry_kind=TOKEN_OVERRIDE and phones_source in
        {NATIVE, GOLD_DERIVED} become token overrides. TAG_EXCEPTION rows
        (legacy loans with no verified phones) are NOT compiled here — their
        production behavior comes from their tags as before. This guarantees
        engine output is never silently promoted to verified pronunciation.

        Etymology tags are derived from exception_type so that process()
        returns accurate metadata (foreign/tatsama/etc.) rather than just
        {"native": True}."""
        # Map exception_type to etymology tags for accurate metadata return
        _EXCEPTION_TO_ETYM = {
            "LOANWORD_PRONUNCIATION": {"foreign": True, "donor_schwa": False},
            "VA_EXCEPTION": {},  # व→b/w is handled by rules, not etymology
            "SCHWA_EXCEPTION": {},
            "LEXICAL_PRONUNCIATION": {},
            "OTHER_VERIFIED": {},
        }
        path = _res.resource_path(_LEXICON_RESOURCE)
        with open(path, encoding="utf-8") as fh:
            for _lineno, line in enumerate(fh, start=1):
                if line.startswith("#") or not line.strip():
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 11:
                    # (audit P2-4d) a short row used to vanish silently.
                    record_malformed_lexicon_row(_lineno, len(parts))
                    continue
                w = parts[0]
                kind = parts[8].strip()
                psrc = parts[10].strip()
                if kind != "TOKEN_OVERRIDE":
                    continue
                if psrc not in ("NATIVE", "GOLD_DERIVED"):
                    continue  # do not invent verified phones from engine
                phones = parts[1]
                if not phones or phones.startswith("(tag"):
                    continue
                tokens = phones.split()
                if not tokens:
                    continue
                retain = (parts[7].strip().upper() == "TRUE")
                exc_type = parts[3].strip()
                etym_tags = _EXCEPTION_TO_ETYM.get(exc_type, {})
                tags = dict(etym_tags)
                tags["native"] = True
                self._entries[w] = {
                    "tags": tags, "tokens": tokens,
                    "branch": "LEX", "retain": retain,
                    # Provenance fields (promotion 2026-08-25): required by
                    # nspc.core.composition.override_disabled_in_mode so the
                    # evaluation-mode contract (N1 fix) can gate this entry
                    # identically standalone and inside composition.
                    "phones_source": psrc,
                    "exception_type": exc_type,
                    "note": "labeled-lexicon override: %s / %s / %s" % (
                        parts[3], parts[4], parts[9]),
                    "gold_verified": True,
                }
                # SCHWA_ONLY promotion (2026-08-25): a SCHWA_EXCEPTION entry
                # that differs from the current rule pipeline ONLY by inherent
                # schwa slots will be compiled into anchored schwa operations;
                # the frozen token sequence is no longer returned at process
                # time. Compilation is LAZY (first process() call) because the
                # rule pipeline itself consults the default lexicon.
                # Entries with segmental residue (true lexical/loan/policy
                # behavior) keep the historical full-override path unchanged.
                if exc_type == "SCHWA_EXCEPTION":
                    self._entries[w]["needs_scoping"] = True
        if _MALFORMED_LEXICON_COUNT and "malformed" not in _LOAD_DIAG_WARNED:
            # (audit P2-4d) surface silently-skipped short rows (once).
            _LOAD_DIAG_WARNED.add("malformed")
            warnings.warn(
                "verified_lexicon.tsv: %d row(s) skipped for having fewer "
                "than 11 columns; sample (line, ncols): %s"
                % (_MALFORMED_LEXICON_COUNT, _MALFORMED_LEXICON_SAMPLE[:5]),
                RuntimeWarning, stacklevel=2)

    def __len__(self):
        return len(self._entries)

    def _load_curated(self):
        """Curated entries whose orthography-only auto-tag would misclassify
        (foreign loans ending in a conjunct/cluster, words absent from the
        seed, bare-stem heteronym nouns). Each entry carries its validated
        (GT-aligned) tags so the lexicon is authoritative.

        (2026-09-15, audit 3.4) The data lives in the packaged TSV
        `nspc/data/curated_lexicon.tsv` (schema: word, branch, retain, tags,
        note) rather than a Python dict, so changes are reviewable in a diff.
        The TSV is the single source of truth (hand-edited); validate it with
        tools/export_curated_lexicon.py."""
        path = _res.resource_path(_CURATED_RESOURCE)
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("#") or not line.strip():
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 4:
                    continue
                w = parts[0].strip()
                if not w:
                    continue
                tags = {}
                for kv in parts[3].split(","):
                    kv = kv.strip()
                    if not kv:
                        continue
                    k, _, v = kv.partition("=")
                    tags[k.strip()] = (v.strip() == "1")
                e = {
                    "tags": tags,
                    "branch": parts[1].strip() or None,
                    "retain": (parts[2].strip().upper() == "TRUE"),
                }
                if len(parts) > 4 and parts[4]:
                    e["note"] = parts[4]
                # Override any seed entry: the curated set captures corrections
                # to the seed GT and words absent from the seed xlsx. The
                # lexicon remains authoritative.
                self._entries[w] = e

    def lookup(self, word):
        """Return cached entry dict or None."""
        s = _nz.canonicalize(word)
        entry = self._entries.get(s)
        if entry is None and _VISARGA in s:
            bare = _visarga_variant_form(s, _rules._standalone_vocab())
            if bare != s:
                entry = self._entries.get(bare)
        return entry

    def process(self, word, mode='default', prev=None, nxt=None,
                eval_mode="NORMAL", window=None, use_neural=None):
        """Return (tokens, tags, branch, retain, source).

        source = 'lexicon' if found, else 'rule' (U5 fallback).

        mode='phonetic' applies post-processing cleanup: strips Sanskrit
        orthographic vowel length (a: -> a, a:~ -> a~). Default mode preserves
        canonical form. It does NOT neutralize retroflex nasals: ण stays a
        distinct /N/ by owner ruling (2026-09-14), so a written न is always /n/
        and a written ण is always /N/. (The old docstring here claimed an
        n->N neutralization - that rule was retired and must not be
        reintroduced.) i:/u: never reach this point: the segmenter does not
        emit them.

        prev/nxt: optional bigram context window (neighbor token surfaces).
        For the known bare-stem heteronyms this resolves the final-schwa
        decision contextually (see rules.bigram_context_override); for all
        other words it is ignored and processing stays purely per-token.

        window: optional wider clause window (§26, 2026-09-03) — the ordered
        same-clause pre-context surfaces from text.phonemize_text. Consumed
        ONLY by CLR construction-recognition predicates (e.g. the mid-polite
        subject scan for clause-final bare imperatives); standalone callers
        that omit it keep the exact per-token bigram behavior.

        eval_mode (promotion 2026-08-25, N1 evaluation-integrity fix): one
        of NORMAL | NO_GOLD_DERIVED | RULE_GENERALIZATION. An override the
        mode disables is bypassed HERE - exactly like the external
        evaluation harness - so internal compositions (morph-stem hosts,
        relational hosts) cannot resurrect it either. Invariant:
        evaluation-mode lexical permissions are identical standalone and
        embedded. Production behavior (eval_mode=NORMAL) is untouched.
        """
        s = _nz.canonicalize(word)
        entry = self._entries.get(s)
        # OWNER RULING 2026-11-08: an ungoverned ः-spelling is the SAME WORD
        # as its bare spelling. Resolve it here, BEFORE any downstream path
        # (tagging / U5 / composition / segmentation) can see the character.
        # Exact governed rows and Gold-attested standalone ः-words are frozen
        # evidence and are left completely untouched (see module header).
        if entry is None and _VISARGA in s:
            bare = _visarga_variant_form(s, _rules._standalone_vocab())
            if bare != s:
                s = bare
                entry = self._entries.get(s)
        # N1 fix: a whole-word override disabled by the evaluation mode is
        # bypassed before ANY path that could reuse its phones (including
        # morphological composition of derived/attached forms).
        if entry is not None and \
                _composition.override_disabled_in_mode(entry, eval_mode):
            tags = _nz.auto_tag(s, **entry.get("tags", {}))
            tokens, steps = _rules.segment(s, tags, eval_mode=eval_mode)
            branch, retain, _note = u5(s, tags)
            tokens = _phonetic(tokens, mode)
            return (tokens, tags, branch, retain, "rule")
        # Morphological composition (post-red-team repair 2026-08-12): a
        # verified /w/ stem + productive attachment (पावरमा, आवश्यकताभन्दा,
        # सम्भावनामा, रावलले, भगवान्को ...) is rebuilt from the AUTHORITATIVE
        # stem phones + the in-context attachment, preserving the FULL stem
        # pronunciation (no व -> b loss, no stem schwa drift, halant boundary
        # inert). An exact token override (verified lexicon row) ALWAYS wins,
        # so authoritative entries are never shadowed.
        if not (entry is not None and entry.get("tokens")):
            composed = _rules._compose_verified_stem(s, lx=self,
                                                     eval_mode=eval_mode)
            if composed is not None:
                composed = _phonetic(composed, mode)
                return (composed, {"native": True, "morph": True}, "MORPH",
                        True, "morph")
            # Composition-host path (C1/C3 host propagation, activation
            # 2026-08-30): an activated COMPOSITION_SAFE host (from the
            # frozen 57-host registry + native-ruled compound families)
            # under a validated productive attachment is rebuilt from the
            # host's authoritative (lexicon) realization + the engine's
            # own attachment tail. Inert for every word whose host is
            # not in the registry: compose_attached_host returns None
            # and the pipeline continues unchanged.
            composed, _cmeta = _composition.compose_attached_host(
                s, lx=self, eval_mode=eval_mode)
            if composed is not None:
                composed = _phonetic(composed, mode)
                return (composed, {"native": True, "morph": True}, "MORPH",
                        True, "morph")
            # R3 - SCHWA INHERITANCE (owner-authorised 2026-10-03): a derived
            # form inherits its PINNED ROOT's schwa pattern instead of
            # re-deriving it by rule (the rule over-deletes it). Deliberately
            # LAST, so the /w/ stem path and the composition-host path keep
            # priority and their behaviour is unchanged. Measured basis:
            # rules._compose_schwa_inherit_stem -> 47.0 % (rule) vs 95.6 %
            # (inheritance) on a 1,395-word held-out decomposition.
            composed = _rules._compose_schwa_inherit_stem(
                s, lx=self, eval_mode=eval_mode)
            if composed is not None:
                composed = _phonetic(composed, mode)
                return (composed, {"native": True, "morph": True}, "MORPH",
                        True, "morph")
        override = _rules.bigram_context_override(s, prev=prev, nxt=nxt,
                                                   window=window)
        if entry is not None:
            if entry.get("seed") and entry.get("tokens") is None:
                tags = _nz.auto_tag(s)
                tokens, steps = _rules.segment(s, tags, override=override,
                                               eval_mode=eval_mode)
                if override is not None:
                    branch, retain, _ = override
                else:
                    branch, retain, note = u5(s, tags)
                tokens, tags = _maybe_neural_refine(
                    s, tokens, tags, eval_mode, override, use_neural,
                    steps=steps,
                )
                tokens = _phonetic(tokens, mode)
                return (tokens, tags, branch, retain, "rule")
            if entry.get("tokens") is not None:
                # Phase 0 Gold overrides: explicit verified tokens. Context
                # resolution (CLR / R8) still wins for heteronyms, BUT only
                # when there is a REAL detected context (prev/nxt present).
                # A "bare sentence-final imperative" that fires with NO context
                # must not override the verified common-use default reading
                # (e.g. bare जित = jit "victory", not the imperative jita).
                if override is not None and entry.get("gold_verified") \
                        and (prev is not None or nxt is not None):
                    tags = _nz.auto_tag(s)
                    tokens, steps = _rules.segment(s, tags, override=override,
                    eval_mode=eval_mode)
                    branch, retain, _ = override
                    tokens = _phonetic(tokens, mode)
                    return (tokens, tags, branch, retain, "rule")
                # SCHWA_ONLY scoped path: full normal pipeline FIRST, then
                # anchored inherent-schwa insert/delete only. Anchor failure
                # => visible diagnostic + unmodified rule output (never the
                # historical frozen sequence).
                if entry.get("needs_scoping"):
                    # Compiled ops come from a private memo, NOT from a write
                    # onto `entry` — process() must not mutate the shared
                    # load-time cache (it is read concurrently).
                    ops = self._scoped_ops_for(s, entry)
                    if ops is not None:
                        # representable ([] == clean no-delta); scoped path
                        tags0 = _nz.auto_tag(s)
                        rtoks, _st = _rules.segment(s, tags0,
                                                    eval_mode=eval_mode)
                        ntoks, fails = _schwa_scope.apply_ops(rtoks, ops)
                        if fails:
                            record_anchor_failure(s, fails)
                            warnings.warn(
                                "schwa-scope anchor failure for %r: %s; "
                                "returning rule output" % (s, fails),
                                RuntimeWarning, stacklevel=2)
                            branch, retain, _note = u5(s, tags0)
                            rtoks = _phonetic(rtoks, mode)
                            return (rtoks, tags0, branch, retain, "rule")
                        retain = entry.get("retain", False)
                        ntoks = _phonetic(ntoks, mode)
                        return (ntoks, tags0, "LEX-SCHWA", retain, "lexicon")
                    # ops is None -> segmental residue: fall through to the
                    # historical full-override path below (no cache write).
                tags = _nz.auto_tag(s, **entry.get("tags", {}))
                tokens = list(entry["tokens"])
                tokens = _phonetic(tokens, mode)
                return (tokens, tags, entry["branch"],
                        entry["retain"], "lexicon")
            stored_branch = entry["branch"]
            stored_retain = entry["retain"]
            tags = _nz.auto_tag(s, **entry["tags"])
            is_verb_live = _nz.verb_final_live(s)
            force_delete = ((not stored_retain)
                            or (_nz.ends_in_verb_suffix(s) and not is_verb_live))
            branch = stored_branch
            retain = stored_retain
            if force_delete:
                tags = dict(tags)
                tags["conjunct"] = False
                tags["lneg"] = False
                tags["func"] = False
                tags["verb"] = tags.get("verb", False)
                if _nz.ends_in_verb_suffix(s) and not is_verb_live:
                    tags["dead"] = True
                    tags["verb"] = True
                else:
                    tags["dead"] = _nz._word_ends_in_dead(s)
                branch, retain, _ = u5(s, tags)
            elif is_verb_live:
                tags = dict(tags)
                tags["verb_final_live"] = True
                tags["verb"] = True
                tags["conjunct"] = False
                tags["dead"] = False
                branch, retain, _ = u5(s, tags)
            if s.endswith(_TRAILING_DELETE_SUFFIXES):
                tags = dict(tags)
                tags["conjunct"] = False
                tags["verb"] = False
                tags["func"] = False
                branch, retain, _ = u5(s, tags)
            tokens, steps = _rules.segment(s, tags, eval_mode=eval_mode)
            if not stored_retain and tokens and tokens[-1] == "a":
                tokens = tokens[:-1]
            tokens = _phonetic(tokens, mode)
            return (tokens, tags, branch, retain, "lexicon")
        # OOV: rule fallback (the guarantee)
        tags = _nz.auto_tag(s)
        tokens, steps = _rules.segment(s, tags, override=override,
            eval_mode=eval_mode)
        if override is not None:
            branch, retain, _ = override
        else:
            branch, retain, note = u5(s, tags)
        tokens, tags = _maybe_neural_refine(
            s, tokens, tags, eval_mode, override, use_neural,
            steps=steps,
        )
        tokens = _phonetic(tokens, mode)
        return (tokens, tags, branch, retain, "rule")


# Module-level default instance (lazy, thread-safe)
_DEFAULT = None
_DEFAULT_LOCK = threading.Lock()


def default():
    global _DEFAULT
    if _DEFAULT is None:
        with _DEFAULT_LOCK:
            if _DEFAULT is None:
                _DEFAULT = Lexicon()
    return _DEFAULT


def process(word, mode='default', prev=None, nxt=None, eval_mode="NORMAL",
            window=None, use_neural=None):
    """Module-level convenience for lexicon.process. Accepts the same optional
    prev/nxt context arguments as the instance method so a single word can be
    resolved with CLR context exactly like an occurrence inside a sentence.
    eval_mode threads the leakage-free evaluation contract (N1 fix)."""
    return default().process(word, mode=mode, prev=prev, nxt=nxt,
                             eval_mode=eval_mode, window=window,
                             use_neural=use_neural)
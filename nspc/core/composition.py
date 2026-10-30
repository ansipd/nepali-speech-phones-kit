# -*- coding: utf-8 -*-
"""
nspc/core/composition.py
=====================================================================
Lexical-host composition layer (P2 INERT promotion, 2026-08-25).

Owns two decisions that previously lived implicitly inside
lexicon/rules internals:

1. EVALUATION-MODE OVERRIDE PERMISSIONS (N1 integrity fix)

   A whole-word TOKEN_OVERRIDE disabled by the active evaluation mode
   (NO_GOLD_DERIVED / RULE_GENERALIZATION) is disabled EVERYWHERE:
   standalone AND when the word acts as a morphological host/stem
   inside a composition. Invariant:

       evaluation-mode lexical permissions are identical
       standalone and embedded.

   The predicate below is the single production authority; the
   evaluation harness (tools/evaluate_gold_leakage.py) applies the
   same rule externally and threads the mode into the engine so
   internal compositions honor it too.

2. HOST REALIZATION FOR PRODUCTIVE COMPOSITION (P2 architecture)

   When productive morphology splits a word (currently the gated
   relational splitter in rules.segment), the host may be realized
   through the permitted public pipeline (preserving legitimate
   lexical identity) instead of raw grapheme re-segmentation.

   DEFAULT IS INERT (P2): the explicit policy registry is EMPTY, so
   every host realizes exactly as before this promotion (rule
   segmentation) and production phones are byte-stable. Activation of
   any policy requires a separately approved, natively-reviewed phase
   (pattern classes, never phone-diff inference).

Policy classes (conceptual; docs/LEXICAL_HOST_COMPOSITION_AUDIT_2026-08-25.md):

   STANDALONE_ONLY            standalone lexical realization does NOT
                              propagate (Gold-backed: e.g. the
                              audited 57-host registry's reduced-citation
                              stems). NOTE 2026-09-14: यस is NOT an
                              exemplar of this class any more — it was
                              promoted to _RULED_PROPAGATION_HOSTS on
                              2026-09-01, and its override was corrected
                              y u s -> y a s on 2026-09-14, which removed
                              the last yus/yas discrepancy that made it
                              look standalone-only in the first place.
   COMPOSITION_SAFE           realization MAY propagate through an
                              independently valid boundary (candidate: ऐन;
                              pending linguistic review)
   MORPH_STEM                 an explicitly established productive stem
                              governs (the _MORPH_STEMS mechanism)
   SCOPED_SCHWA_COMPOSITION   anchored scoped-schwa host information may
                              apply before boundary transformation
   POLICY_VARIANT             requires an explicit pronunciation policy
   UNKNOWN                    default -> current production behavior

Every composition decision is representable via explain_host():
host identity, host lexical provenance, standalone pronunciation source,
compositional policy, boundary-transformation context, evaluation mode.
"""
# Policy classes -----------------------------------------------------------
STANDALONE_ONLY = "STANDALONE_ONLY"
COMPOSITION_SAFE = "COMPOSITION_SAFE"
MORPH_STEM = "MORPH_STEM"
SCOPED_SCHWA_COMPOSITION = "SCOPED_SCHWA_COMPOSITION"
POLICY_VARIANT = "POLICY_VARIANT"
UNKNOWN = "UNKNOWN"

# Policy classes whose host realization may go through the public pipeline
# when activated (never active while the registry is empty).
_PIPELINE_CLASSES = frozenset({COMPOSITION_SAFE, SCOPED_SCHWA_COMPOSITION})

EVAL_MODES = ("NORMAL", "NO_GOLD_DERIVED", "RULE_GENERALIZATION")

# Override exception types considered GENUINE lexical/policy exceptions by
# the leakage-free evaluation contract (mirrors
# tools/evaluate_gold_leakage.py exactly; equivalence pinned by tests).
GENUINE_EXCEPTION_TYPES = frozenset({
    "LEXICAL_PRONUNCIATION",
    "VA_EXCEPTION",
    "LOANWORD_PRONUNCIATION",
})

# Explicit composition-semantics registry. DELIBERATELY EMPTY at promotion:
# population happens only via approved native review of the five pattern
# classes (docs/LEXICAL_HOST_COMPOSITION_AUDIT_2026-08-25.md §20), never by
# automatic inference from phone differences.
# ---------------------------------------------------------------------------
# ACTIVATED MORPH_STEM TABLE (owner approval, 2026-08-26)
# ---------------------------------------------------------------------------
# 57 hosts. Generated mechanically from
#   audit/morphstem_57_classification.tsv
# (docs/MORPH_STEM_DESIGN_AND_SHADOW_2026-08-26.md,
#  docs/POST_MORPH_STEM_PROMOTION_2026-08-26.md).
#
# Each entry: (host, stem_class, stem_source)
#   stem_source "rule"     -> productive stem = rules.segment(host)
#                             (fuller form; citation reduction is
#                              word-edge-conditioned)
#   stem_source "pipeline" -> productive stem = public-pipeline
#                             realization (master/Gold-backed identity:
#                             VA/w, master full form, closed coda,
#                             stable inflectional stem)
#   stem_source "current"  -> VARIABLE_REGISTER: keep current promoted
#                             behavior pending native ruling (व्यवहार)
#
# Standalone/citation pronunciation is NEVER affected: the stem is used
# only after a validated morphological boundary, and boundary phonology
# remains owned by the attachment layer.
# ---------------------------------------------------------------------------
# ACTIVATED MORPH_STEM TABLE (owner approval, 2026-08-26)
# ---------------------------------------------------------------------------
# 57 hosts. Generated mechanically from
#   audit/morphstem_57_classification.tsv
# (docs/MORPH_STEM_DESIGN_AND_SHADOW_2026-08-26.md,
#  docs/POST_MORPH_STEM_PROMOTION_2026-08-26.md).
#
# Each entry: (host, stem_class, stem_source)
#   stem_source "rule"     -> productive stem = rules.segment(host)
#                             (fuller form; citation reduction is
#                              word-edge-conditioned)
#   stem_source "pipeline" -> productive stem = public-pipeline
#                             realization (master/Gold-backed identity:
#                             VA/w, master full form, closed coda,
#                             stable inflectional stem)
#   stem_source "current"  -> VARIABLE_REGISTER: keep current promoted
#                             behavior pending native ruling (व्यवहार)
#
# Standalone/citation pronunciation is NEVER affected: the stem is used
# only after a validated morphological boundary, and boundary phonology
# remains owned by the attachment layer.
_MORPH_STEM_TABLE = (
    ("अगष्ट", "CITATION_CODA", "pipeline"),
    ("अनारमनी", "REDUCED_CITATION_STEM", "rule"),
    ("अलपत्र", "MASTER_FULL_FORM_STEM", "pipeline"),
    ("अलमल", "REDUCED_CITATION_STEM", "rule"),
    ("अवसर", "PRESERVE_VA", "pipeline"),
    ("आठवटा", "PRESERVE_VA", "pipeline"),
    ("इन्डेक्स", "CITATION_CODA", "pipeline"),
    ("उम्मेदवार", "PRESERVE_VA", "pipeline"),
    ("एक्सपर्ट", "REDUCED_CITATION_STEM", "rule"),
    ("एभरेस्ट", "REDUCED_CITATION_STEM", "rule"),
    ("ऐन", "CITATION_CODA", "pipeline"),
    ("कलावती", "PRESERVE_VA", "pipeline"),
    ("केन", "CITATION_CODA", "pipeline"),
    ("गमगढी", "REDUCED_CITATION_STEM", "rule"),
    ("गहतराज", "REDUCED_CITATION_STEM", "rule"),
    ("गुणस्तर", "MASTER_FULL_FORM_STEM", "pipeline"),
    ("ग्रिजमन", "REDUCED_CITATION_STEM", "rule"),
    ("घटना", "REDUCED_CITATION_STEM", "rule"),
    ("चेतसहित", "REDUCED_CITATION_STEM", "rule"),
    ("छलफल", "REDUCED_CITATION_STEM", "rule"),
    ("छेतेन", "CITATION_CODA", "pipeline"),
    ("जाँचपास", "REDUCED_CITATION_STEM", "rule"),
    ("टावर", "PRESERVE_VA", "pipeline"),
    ("तापमान", "REDUCED_CITATION_STEM", "rule"),
    ("त्यसयता", "REDUCED_CITATION_STEM", "rule"),
    ("थिएटर", "REDUCED_CITATION_STEM", "rule"),
    ("थुनछेक", "REDUCED_CITATION_STEM", "rule"),
    ("दिनचर्या", "REDUCED_CITATION_STEM", "rule"),
    ("दुर्घटना", "REDUCED_CITATION_STEM", "rule"),
    ("दौडधुप", "REDUCED_CITATION_STEM", "rule"),
    ("नभएसम्म", "REDUCED_CITATION_STEM", "rule"),
    ("निरपेक्ष", "MASTER_FULL_FORM_STEM", "pipeline"),
    ("पडकास्ट", "REDUCED_CITATION_STEM", "rule"),
    ("परराष्ट्र", "MASTER_FULL_FORM_STEM", "pipeline"),
    ("परिवार", "PRESERVE_VA", "pipeline"),
    ("परोपकार", "REDUCED_CITATION_STEM", "rule"),
    ("पावर", "PRESERVE_VA", "pipeline"),
    ("फुङलिङ", "REDUCED_CITATION_STEM", "rule"),
    ("बंगलादेश", "REDUCED_CITATION_STEM", "rule"),
    ("बुधबार", "REDUCED_CITATION_STEM", "rule"),
    ("भवन", "PRESERVE_VA", "pipeline"),
    ("भावना", "MASTER_FULL_FORM_STEM", "pipeline"),
    ("मिलियन", "REDUCED_CITATION_STEM", "rule"),
    ("मुभमेन्ट", "REDUCED_CITATION_STEM", "rule"),
    ("यसबाहेक", "REDUCED_CITATION_STEM", "rule"),
    ("यसबीच", "REDUCED_CITATION_STEM", "rule"),
    ("योगदान", "REDUCED_CITATION_STEM", "rule"),
    ("रणनीति", "MASTER_FULL_FORM_STEM", "pipeline"),
    ("विवेकशील", "REDUCED_CITATION_STEM", "rule"),
    ("व्यवसाय", "MASTER_FULL_FORM_STEM", "pipeline"),
    ("व्यवसायी", "STABLE_INFLECTIONAL_STEM", "pipeline"),
    ("व्यवहार", "VARIABLE_REGISTER", "current"),
    ("सङ्घबीच", "REDUCED_CITATION_STEM", "rule"),
    ("समूहबीच", "MASTER_FULL_FORM_STEM", "pipeline"),
    ("सुदूरपश्चिम", "REDUCED_CITATION_STEM", "rule"),
    ("सुनचाँदी", "REDUCED_CITATION_STEM", "rule"),
    ("हासिल", "MASTER_FULL_FORM_STEM", "pipeline")
)

_MORPH_STEM_INDEX = None


def _ensure_morph_stem_index():
    global _MORPH_STEM_INDEX
    if _MORPH_STEM_INDEX is not None:
        return
    from . import normalize as _nz
    idx = {}
    for host, stem_class, stem_source in _MORPH_STEM_TABLE:
        idx[_nz.canonicalize(host)] = (stem_class, stem_source)
    _MORPH_STEM_INDEX = idx


def morph_stem_entry(host_word):
    """(stem_class, stem_source) for an activated host, else None."""
    _ensure_morph_stem_index()
    return _MORPH_STEM_INDEX.get(_nz_canon_safe(host_word))


def _nz_canon_safe(s):
    from . import normalize as _nz
    return _nz.canonicalize(s)


def morph_stem_tokens(host_word, lx=None, eval_mode="NORMAL"):
    """Mode-permitted productive stem tokens for an activated host.

    Returns (tokens, stem_class, stem_source) or None when the host has
    no stem entry. Provenance/evaluation-mode aware: a 'pipeline' stem
    falls back to the rule realization whenever the evaluation mode
    disables the underlying override."""
    _ensure_morph_stem_index()
    entry = morph_stem_entry(host_word)
    if entry is None:
        return None
    from . import normalize as _nz
    from . import rules as _rules
    s = _nz_canon_safe(host_word)
    lx = lx or _lx_default()
    stem_class, stem_source = entry
    rule_toks, _st = _rules.segment(s, _nz.auto_tag(s))
    if stem_source == "rule":
        return list(rule_toks), stem_class, stem_source
    # pipeline/master source: honor evaluation-mode permissions
    hentry = lx._entries.get(s)
    if override_disabled_in_mode(hentry, eval_mode):
        return list(rule_toks), stem_class, "pipeline(mode-disabled)"
    toks, _t, _br, _r, _src = lx.process(host_word,
                                         eval_mode=eval_mode)
    return list(toks), stem_class, stem_source


# ---------------------------------------------------------------------------
# ACTIVATED COMPOSITION POLICY (owner approval, 2026-08-25)
# ---------------------------------------------------------------------------
# 57 hosts = 52 RULE-C GOLD_SUPPORTED_COMPOSITION_SAFE + 5 RULE-B-NOUN
# Gold-supported citation-coda nouns.
# Generated mechanically from the audited artifacts:
#   audit/activation_hosts.json
#   audit/pattern_review2_policy_classes.tsv     (RULE-C five-way)
#   audit/pattern_review2_hidden_divergences.tsv (prefix-masked recovery)
#
# Deliberately EXCLUDED:
#   एनआरएन            RULE-B-ACRONYM -> POLICY_VARIANT
#   सङ्घ               RULE-B-NOUN without a direct Gold row -> pending
#   7 REFERENCE_ONLY   boundary-contested mixed-zone hosts
#   4 RULE-D hosts     subclasses complete, activation deferred
#   वा                 FALSE_HOST / INVALID_BOUNDARY
#   अर्डर              data-quality queue
# (यस moved to _RULED_PROPAGATION_HOSTS on 2026-09-01 by the native
#  यस-family ruling — it is no longer the STANDALONE_ONLY exclusion
#  exemplar.)
#
# COMPOSITION_SAFE semantics: preserve approved word-internal host
# identity through the public pipeline while existing boundary phonology,
# attachment realization and evaluation-mode restrictions remain fully in
# force. It is NOT frozen-phone concatenation.
_ACTIVATED_COMPOSITION_SAFE_HOSTS = frozenset({
    "अगष्ट",
    "अनारमनी",
    "अलपत्र",
    "अलमल",
    "अवसर",
    "आठवटा",
    "इन्डेक्स",
    "उम्मेदवार",
    "एक्सपर्ट",
    "एभरेस्ट",
    "ऐन",
    "कलावती",
    "केन",
    "गमगढी",
    "गहतराज",
    "गुणस्तर",
    "ग्रिजमन",
    "घटना",
    "चेतसहित",
    "छलफल",
    "छेतेन",
    "जाँचपास",
    "टावर",
    "तापमान",
    "त्यसयता",
    "थिएटर",
    "थुनछेक",
    "दिनचर्या",
    "दुर्घटना",
    "दौडधुप",
    "नभएसम्म",
    "निरपेक्ष",
    "पडकास्ट",
    "परराष्ट्र",
    "परिवार",
    "परोपकार",
    "पावर",
    "फुङलिङ",
    "बंगलादेश",
    "बुधबार",
    "भवन",
    "भावना",
    "मिलियन",
    "मुभमेन्ट",
    "यसबाहेक",
    "यसबीच",
    "योगदान",
    "रणनीति",
    "विवेकशील",
    "व्यवसाय",
    "व्यवसायी",
    "व्यवहार",
    "सङ्घबीच",
    "समूहबीच",
    "सुदूरपश्चिम",
    "सुनचाँदी",
    "हासिल"
})

# Native-ruled compound hosts (user ruling 2026-08-30): C1/C3 words
# with TOKEN_OVERRIDEs whose ruled phones MUST propagate into attached
# forms (कमजोरीको -> kamjorīko, तापक्रममा, गडबडी, झरनाको, धारणामा,
# बदलाको). Kept SEPARATE from the audited 57-host registry (that set
# is byte-stable by contract: its reduced-citation stems do NOT
# propagate). Registered hosts bypass the _MORPH_STEM_TABLE guard in
# compose_attached_host because their lexicon override IS their
# authoritative stem realization by explicit native ruling.
# 2026-09-01 (native ruling, यस-family): यस added. The NATIVE host's
# ruled phones propagate into attachments (यसको -> y a s k o,
# यसअघि -> y a s a gh i); standalone/embedded identity now consistent
# with test_yas_embedded_preserves_override_identity's desired state.
# 2026-09-14 (owner ruling, PHASE2C): the propagated phones were corrected
# y u s -> y a s. Note that with the corrected value the propagation is a
# no-op — the plain rule path now yields the same result (verified: removing
# this entry from verified_lexicon.tsv changes 0 of 3568 Gold rows), so the
# override is a retirement candidate. It is kept for now because the
# 2026-09-01 native ruling explicitly established यस as a propagation host,
# and retiring it would reclassify यस from branch LEX to C6, which two
# architecture tests pin.
_RULED_PROPAGATION_HOSTS = frozenset({
    "यस",
    "कमजोरी",
    "तापक्रम",
    "दूरसञ्चार",
    "हातहतियार",
    "दिनरात",
    "अपनत्व",
    "चुनढुङ्गा",
    "रमझम",
    "चालचलन",
    "भटमास",
    "सागपात",
    "घामपानी",
    "बिहानबेलुका",
    "दनदनी",
    "जातपात",
    "मनपर्दो",
    "सखरखण्ड",
    "देशविदेश",
    "वनजङ्गल",
    "भातभान्सा",
    "गडबड",
    "किशमिश",
    "सलगम",
    "लरबर",
    "नुनतेल",
    "चनाचटपटे",
    "झरना",
    "धारणा",
    "बदला",
    "वेबपेज",
})

_REGISTRY_BUILT = False


def _ensure_registry():
    global _REGISTRY_BUILT
    if _REGISTRY_BUILT and _POLICY_REGISTRY:
        return
    from . import normalize as _nz
    for _h in _ACTIVATED_COMPOSITION_SAFE_HOSTS:
        _POLICY_REGISTRY[_nz.canonicalize(_h)] = COMPOSITION_SAFE
    _REGISTRY_BUILT = True


_POLICY_REGISTRY = {}


def register_policy(word, policy):
    """Explicitly classify a word's composition semantics (future approved
    phases / tests only). Validates the class name."""
    _ensure_registry()
    allowed = {STANDALONE_ONLY, COMPOSITION_SAFE, MORPH_STEM,
               SCOPED_SCHWA_COMPOSITION, POLICY_VARIANT, UNKNOWN}
    if policy not in allowed:
        raise ValueError("unknown composition policy: %r" % (policy,))
    from . import normalize as _nz
    _POLICY_REGISTRY[_nz.canonicalize(word)] = policy


def registered_policies():
    _ensure_registry()
    return dict(_POLICY_REGISTRY)


def activated_hosts():
    """Sorted list of production-activated COMPOSITION_SAFE hosts."""
    return sorted(_ACTIVATED_COMPOSITION_SAFE_HOSTS)


def resolve_policy(host_word):
    _ensure_registry()
    from . import normalize as _nz
    c = _nz.canonicalize(host_word)
    if c in _RULED_PROPAGATION_HOSTS:
        return COMPOSITION_SAFE
    return _POLICY_REGISTRY.get(c, UNKNOWN)


def override_disabled_in_mode(entry, eval_mode):
    """True when `eval_mode` disables this entry's whole-word override.

    Mirrors tools/evaluate_gold_leakage.LeakageAwareLexicon
    ._should_skip_override semantics exactly (test-pinned):
      NORMAL              -> nothing disabled
      NO_GOLD_DERIVED     -> GOLD_DERIVED TOKEN_OVERRIDEs disabled
      RULE_GENERALIZATION -> everything disabled except genuine exception
                             types and NATIVE sources
    """
    if eval_mode in (None, "", "NORMAL"):
        return False
    if entry is None or entry.get("tokens") is None:
        return False
    phones_source = entry.get("phones_source", "")
    exception_type = entry.get("exception_type", "")
    if eval_mode == "NO_GOLD_DERIVED":
        return phones_source == "GOLD_DERIVED"
    if eval_mode == "RULE_GENERALIZATION":
        if exception_type in GENUINE_EXCEPTION_TYPES:
            return False
        if phones_source == "NATIVE":
            return False
        return True
    return False


def explain_host(host_word, eval_mode="NORMAL"):
    """Representation snapshot for a prospective morphological host.

    Returns a dict with: host identity, lexical provenance, standalone
    pronunciation sources (pipeline vs rule), compositional policy, and
    the effective realization decision under `eval_mode`. Diagnostics
    only - never consumed by phone production."""
    from . import lexicon as _lx
    from . import normalize as _nz
    from . import rules as _rules
    s = _nz.canonicalize(host_word)
    lx = _lx.default()
    entry = lx._entries.get(s)
    policy = resolve_policy(s)
    disabled = override_disabled_in_mode(entry, eval_mode)
    try:
        pipe_tokens, _t, branch, _r, source = lx.process(host_word)
    except Exception:
        pipe_tokens, branch, source = [], "?", "?"
    rule_tokens, _steps = _rules.segment(s, _nz.auto_tag(s))
    if policy in _PIPELINE_CLASSES and not disabled:
        realization = "pipeline"
        tokens = list(pipe_tokens)
    else:
        realization = "rule"
        tokens = list(rule_tokens)
    return {
        "host": s,
        "policy": policy,
        "eval_mode": eval_mode,
        "override_disabled": disabled,
        "phones_source": entry.get("phones_source", "") if entry else "",
        "exception_type": entry.get("exception_type", "") if entry else "",
        "verification_scope": (entry.get("verification_scope", "")
                               if entry else ""),
        "has_token_override": bool(entry and entry.get("tokens")),
        "standalone_pipeline_branch": branch,
        "standalone_pipeline_source": source,
        "pipeline_phones": " ".join(pipe_tokens),
        "rule_phones": " ".join(rule_tokens),
        "realization": realization,
        "composed_host_phones": " ".join(tokens),
    }


def identify_attachment(word):
    """Classify the productive attachment chain on `word` (word = host +
    peeled tokens) using the engine's own registries, peeling from the
    right. Returns (outer_class, host_word, peeled_string) or None;
    outer_class == 'RELATIONAL' defers to the promoted splitter path."""
    from . import normalize as _nz
    from . import rules as _rules
    from . import boundary as _boundary
    s = _nz.canonicalize(word)
    toks = sorted(
        list(_rules_postpos_union()) +
        list(_PLURAL_SET) +
        [c for c in _rules_compound_suffixes()] +
        list(_rules._MORPH_DERIVATIVES),
        key=len, reverse=True)
    rel_els = sorted(_rules._RELATIONAL_ELEMENTS, key=len, reverse=True)
    cur = s
    peeled = []
    outer_class = None
    while cur:
        hit = None
        for el in rel_els:
            if cur.endswith(el) and len(cur) > len(el):
                hit = ("RELATIONAL", el)
                break
        if hit is None:
            for tok in toks:
                if not cur.endswith(tok) or len(cur) <= len(tok):
                    continue
                if tok in _rules._COMPOUND_SUFFIXES:
                    if tok == "रत" and s in _rules._RAT_NOT_COMPOUND:
                        continue
                    if tok in ("वाद", "वादी") and \
                            s in _rules._VAD_NOT_COMPOUND:
                        continue
                    if tok == "माथि" and s in _rules._MATHI_NOT_COMPOUND:
                        continue
                    if tok == "ता" and s in _rules._TAA_NOT_COMPOUND:
                        continue
                if tok in _boundary.VIBHAKTI:
                    cls = "VIBHAKTI"
                elif tok in _PLURAL_SET:
                    cls = "PLURAL"
                elif tok in _rules._COMPOUND_SUFFIXES:
                    cls = "COMPOUND_SUFFIX"
                elif tok in _rules._MORPH_POSTPOSITIONS:
                    cls = "LEGACY_POSTPOS"
                else:
                    cls = "DERIVATIONAL"
                hit = (cls, tok)
                break
        if hit is None:
            break
        cls, tok = hit
        if cls == "RELATIONAL":
            if not peeled:
                return ("RELATIONAL", cur[:len(cur) - len(tok)],
                        cur[len(cur) - len(tok):])
            break                       # relational after other peels: stop
        if outer_class is None:
            outer_class = cls
        peeled.append(tok)
        cur = cur[:len(cur) - len(tok)]
    if not peeled:
        return None
    return (outer_class, cur, "".join(reversed(peeled)))


def attachment_peel_chain(word):
    """Purely morphological right-to-left peel (no policy consulted).
    Returns (hosts, [token outermost-first]) where hosts[j] is the
    remaining string after j peels (hosts[0] == canonical word), or None.

    2026-09-02 (C6-P stacked-attachment fix): _RELATIONAL_ELEMENTS join
    the peel vocabulary so host+RELATIONAL+postposition stacks can
    reach their inner host (यसअन्तर्गतको -> hosts [..., यसअन्तर्गत, यस]).
    Safe because (a) words ENDING in a pure relational element are
    deferred to the relational splitter path BEFORE this chain runs,
    and (b) every composition guard (host approval, stem-table freeze,
    prefix invariant, eval-mode) still applies unchanged."""
    from . import normalize as _nz
    from . import rules as _rules
    s = _nz.canonicalize(word)
    toks = sorted(
        set(list(_rules_postpos_union()) +
            list(_PLURAL_SET) +
            [c for c in _rules_compound_suffixes()] +
            list(_rules._MORPH_DERIVATIVES) +
            [_nz.canonicalize(r) for r in _rules._RELATIONAL_ELEMENTS]),
        key=len, reverse=True)
    cur = s
    hosts = [s]
    peeled = []
    while cur:
        hit = None
        for tok in toks:
            if not cur.endswith(tok) or len(cur) <= len(tok):
                continue
            if tok in _rules._COMPOUND_SUFFIXES:
                if tok == "रत" and s in _rules._RAT_NOT_COMPOUND:
                    continue
                if tok in ("वाद", "वादी") and \
                        s in _rules._VAD_NOT_COMPOUND:
                    continue
                if tok == "माथि" and s in _rules._MATHI_NOT_COMPOUND:
                    continue
                if tok == "ता" and s in _rules._TAA_NOT_COMPOUND:
                    continue
            hit = tok
            break
        if hit is None:
            break
        peeled.append(hit)
        cur = cur[:len(cur) - len(hit)]
        hosts.append(cur)
    return (hosts, peeled) if peeled else None


def attachment_class_of(token):
    from . import rules as _rules
    from . import boundary as _boundary
    if token in _boundary.VIBHAKTI:
        return "VIBHAKTI"
    if token in _PLURAL_SET:
        return "PLURAL"
    if token in _rules._COMPOUND_SUFFIXES:
        return "COMPOUND_SUFFIX"
    if token in _rules._MORPH_POSTPOSITIONS:
        return "LEGACY_POSTPOS"
    return "DERIVATIONAL"


def _rules_rel_boundary(s):
    from . import rules as _rules
    return _rules._find_relational_boundary(list(s)) is not None


def _rel_len_of(s):
    from . import rules as _rules
    bl = _rules._find_relational_boundary(list(s))
    return bl[0] if bl else len(s)


def _rules_postpos_union():
    # (2026-09-15, audit 3.7) RECOMPUTED, not memoised. The previous
    # memo-on-the-function froze this union after the first call, so a later
    # registry edit was invisible to `attachment_peel_chain` and appeared to
    # come from an unlocatable "sixth source". The union is tiny (~60 entries);
    # recomputing keeps `_POSTPOS_SET` / `_MORPH_POSTPOSITIONS` the single
    # source of truth. Behaviour is unchanged while the registries are static.
    from . import rules as _rules
    return set(_rules._POSTPOS_SET) | set(_rules._MORPH_POSTPOSITIONS)


def _rules_compound_suffixes():
    from . import rules as _rules
    return _rules._COMPOUND_SUFFIXES


_PLURAL_SET = {"हरू", "हरु"}


def _strip_lead_virama(s):
    j = 0
    while j < len(s) and s[j] == "\u094d":
        j += 1
    return s[j:] if j else s


def norm_len(s):
    return len(_nz_canon(s))


def _nz_canon(s):
    from . import normalize as _nz
    return _nz.canonicalize(s)


def compose_attached_host(word, lx=None, eval_mode="NORMAL"):
    """Shared attachment-class host-realization entry point.

    For an ALREADY-ACTIVATED COMPOSITION_SAFE host under a validated
    productive attachment (any class except RELATIONAL, which owns its
    promoted path), rebuild the word as:

        permitted host realization + existing rule-composed tail

    The tail is taken from the CURRENT production segmentation of the
    whole word, so every attachment-specific boundary transformation is
    preserved verbatim. If the boundary layer edited anything INSIDE the
    host span (live-final drop contests), the prefix invariant fails and
    the word is left untouched: BLOCKED_BY_BOUNDARY_POLICY.

    Inert unless the host is in the approved registry AND its evaluation-
    mode permissions allow the override. Never bypasses boundary
    phonology; never decides a contested FINAL schwa.
    """
    _ensure_registry()
    from . import normalize as _nz
    from . import rules as _rules
    lx = lx or _lx_default()
    s = _nz.canonicalize(word)
    # upstream layers own these words (exact override / MORPH stems):
    if (lx._entries.get(s) or {}).get("tokens") is not None:
        return None, "word-has-own-override"
    if _rules._verified_stem_attachment(s) is not None:
        return None, "morph-stem-owned"
    # relational outermost? -> defer to the promoted splitter path — BUT
    # only when the relational splitter would actually take the word.
    # rules.segment's splitter skips relational elements that are already
    # handled by the postposition/compound-suffix join mechanisms
    # (_already_handled), e.g. अघि/पछि/सँग/तिर/भित्र/सम्म (postpositions)
    # and माथि (compound suffix). Deferring those words here dead-locked
    # them out of BOTH paths (यसअघि stayed rule-realized). Mirroring the
    # same predicate keeps exactly one owner per word (2026-09-01,
    # यस-family ruling).
    for el in sorted(_rules._RELATIONAL_ELEMENTS, key=len, reverse=True):
        if s.endswith(el) and len(s) > len(el):
            el_canon = _nz.canonicalize(el)
            already = any(el_canon.endswith(_nz.canonicalize(p))
                          for p in _rules._POSTPOS_SET) or any(
                el_canon.endswith(_nz.canonicalize(c))
                for c in _rules._COMPOUND_SUFFIXES)
            if not already:
                return None, "relational-owned-path"
            break
    chain = attachment_peel_chain(s)
    if chain is None:
        return None, "no-attachment"
    hosts, peeled = chain
    # Candidate parses: keep the outermost j tokens as the attachment
    # (j = 1..len(peeled)); LONGEST host (fewest peels) preferred first.
    reasons = []
    for j in range(1, len(peeled) + 1):
        att_tokens = peeled[:j]
        host_w = hosts[j]
        hc = _nz.canonicalize(host_w)
        if len(hc) < 2:
            reasons.append("host-too-short")
            continue
        # Frozen 57-host architecture: audited _MORPH_STEM_TABLE hosts
        # are byte-stable by contract — their reduced-citation stems do
        # NOT propagate into attachments (7 reverts were made for
        # exactly this principle). Native-ruled propagation hosts
        # (2026-08-30) are the sanctioned exception: their lexicon
        # override IS the ruled stem.
        if hc not in _RULED_PROPAGATION_HOSTS and \
                morph_stem_entry(hc) is not None:
            reasons.append("stem-table-host(frozen)")
            continue
        if resolve_policy(hc) != COMPOSITION_SAFE:
            reasons.append("host-not-approved")
            continue
        host_entry = lx._entries.get(hc)
        if override_disabled_in_mode(host_entry, eval_mode):
            return None, "mode-disabled"
        host_lex, _t, _br, _r, _src = lx.process(host_w)
        host_rule, _st2 = _rules.segment(hc, _nz.auto_tag(hc),
                                         eval_mode=eval_mode)
        if list(host_lex) == list(host_rule):
            reasons.append("already-equivalent")
            continue
        whole, _wst = _rules.segment(s, _nz.auto_tag(s),
                                     eval_mode=eval_mode)
        hr = list(host_rule)
        if list(whole)[:len(hr)] != hr:
            reasons.append("blocked-by-boundary-policy")
            continue
        tail = list(whole)[len(hr):]
        meta = {
            "attachment_class": "/".join(attachment_class_of(t)
                                         for t in att_tokens) or "NONE",
            "host": hc,
            "remainder": "".join(att_tokens),
            "policy": COMPOSITION_SAFE,
            "eval_mode": eval_mode,
            "boundary_status": "UNCHANGED",
            "mechanism": "internal-host-identity",
        }
        return list(host_lex) + tail, meta
    return None, (reasons[-1] if reasons else "no-valid-parse")


def _lx_default():
    from . import lexicon as _lx
    return _lx.default()


def relational_host_realization(host_word, override=None,
                                eval_mode="NORMAL"):
    """P2 decision point wired into rules.segment's relational splitter.

    Returns (tokens, steps, meta):

    * Default (registry empty / STANDALONE_ONLY / POLICY_VARIANT /
      MORPH_STEM / mode-disabled host): EXACTLY the legacy call
      ``rules.segment(host_word, tags=None, override=override)`` -
      byte-stable phones AND traces. This is the inert contract.
    * Activated policy classes (COMPOSITION_SAFE /
      SCOPED_SCHWA_COMPOSITION): realize the host through the public
      pipeline (lexicon.process, honoring evaluation-mode permissions),
      then append the attachment as before. Adds one trace marker line.
    """
    from . import rules as _rules
    policy = resolve_policy(host_word)
    tokens, steps = _rules.segment(host_word, tags=None, override=override)
    meta = {
        "host": host_word,
        "policy": policy,
        "eval_mode": eval_mode,
        "realization": "rule",
        "boundary_transform": "append-relational-element",
    }
    # F-1 fix (2026-09-15, exhaustive audit): an EXACT lexicon TOKEN_OVERRIDE
    # must realize the host embedded in a relational compound EXACTLY as it
    # does standalone (the standalone == embedded invariant). Previously only
    # activated-policy hosts went through lexicon.process, so an override on a
    # plain host (e.g. जनता = janata:) was silently bypassed inside जनताप्रति
    # (which used the rule path jan-ta:). Applies unless the caller passed a
    # context override, the host is explicitly STANDALONE_ONLY, or the
    # evaluation mode disables the entry.
    if override is None and policy != STANDALONE_ONLY:
        from . import lexicon as _lx
        from . import normalize as _nz
        lx = _lx.default()
        entry = lx._entries.get(_nz.canonicalize(host_word))
        if entry is not None and entry.get("tokens") is not None \
                and not override_disabled_in_mode(entry, eval_mode):
            pipe_tokens = lx.process(host_word, eval_mode=eval_mode)[0]
            meta["realization"] = "pipeline"
            steps.append("lexical_host(exact-override): %s -> %s" % (
                host_word, " ".join(pipe_tokens)))
            return list(pipe_tokens), steps, meta
    # MORPH_STEM promotion (2026-08-26): an explicit productive stem,
    # mode/provenance-permitted, takes precedence for activated hosts.
    ms = morph_stem_tokens(host_word, eval_mode=eval_mode)
    if ms is not None:
        mtoks, stem_class, stem_source = ms
        meta["realization"] = "morph-stem"
        meta["stem_class"] = stem_class
        meta["stem_source"] = stem_source
        steps.append("morph_stem(%s/%s): %s -> %s" % (
            stem_class, stem_source, host_word, " ".join(mtoks)))
        return mtoks, steps, meta
    if policy in _PIPELINE_CLASSES:
        from . import lexicon as _lx
        from . import normalize as _nz
        lx = _lx.default()
        entry = lx._entries.get(_nz.canonicalize(host_word))
        if not override_disabled_in_mode(entry, eval_mode):
            pipe_tokens, _t, _br, _r, _src = lx.process(host_word)
            meta["realization"] = "pipeline"
            steps.append("lexical_host(%s): %s -> %s" % (
                policy, host_word, " ".join(pipe_tokens)))
            return list(pipe_tokens), steps, meta
        meta["realization"] = "rule(mode-disabled)"
        steps.append("lexical_host(%s) DISABLED in %s; rule realization"
                     % (policy, eval_mode))
    return tokens, steps, meta


def relational_guest_realization(guest_word, eval_mode="NORMAL"):
    """F-1 GUEST fix (2026-10-04) - the guest-side mirror of
    `relational_host_realization`'s exact-override branch (2026-09-15).

    The relational splitter realizes the HOST through this module (which
    honours an exact lexicon TOKEN_OVERRIDE) but realized the GUEST with a
    raw `rules.segment()` call, so an override on a guest was silently
    bypassed. The 2026-09-15 F-1 audit fixed the host half only.

    Live surface today is exactly ONE guest: `बाहिर`.
      * standalone  -> `b a: h i r a`  (Gold 674 + TOKEN_OVERRIDE row)
      * raw segment -> `b a: h i r`    (final /a/ dropped)
    so `यसबाहिर` read `y a s b a: h i r` against Gold's `b a: h i r a` -
    an F-1 break (standalone != embedded). The owner confirmed 2026-10-04
    that `बाहिर` is always `bahira`.

    Returns (tokens, steps). Falls back to the raw rule path whenever the
    guest carries no exact override, the override is mode-disabled, or the
    pipeline realization is byte-identical - so the change surface is
    exactly the guests that carry an override AND whose standalone differs
    from the rule path (measured: 1 of 39 relational elements).
    """
    from . import rules as _rules
    tokens, steps = _rules.segment(guest_word, tags=None, override=None,
                                   eval_mode=eval_mode)
    from . import lexicon as _lx
    from . import normalize as _nz
    lx = _lx.default()
    entry = lx._entries.get(_nz.canonicalize(guest_word))
    if entry is not None and entry.get("tokens") is not None \
            and not override_disabled_in_mode(entry, eval_mode):
        pipe_tokens = list(lx.process(guest_word, eval_mode=eval_mode)[0])
        if pipe_tokens != list(tokens):
            steps = list(steps) + [
                "lexical_guest(exact-override): %s -> %s"
                % (guest_word, " ".join(pipe_tokens))]
        return pipe_tokens, steps
    return tokens, steps

# -*- coding: utf-8 -*-
"""
nspc/core/boundary.py
=====================
Class-aware morphology boundary gate (promotion 2026-08-25).

Design (docs/MORPHOLOGY_OWNERSHIP_AUDIT_2026-08-25.md §4):

    VIBHAKTI (ले लाई को का की कै मा मै बाट देखि)
        raw productive matching is PRESERVED — unseen/low-frequency hosts
        must keep working. Only an explicit tiny lexical-blocker list
        applies (नासिका-class integral-matra words).

    RELATIONAL / NAMAYOGI (everything else in the postposition registry)
        requires HOST_EVIDENCE: the host must be a standalone corpus type
        with frequency >= 20, OR a seed/verified-lexicon member.
        Evidence set ships as nspc/data/relational_hosts.tsv
        (NOTE: tools/build_relational_hosts.py does not exist; the file is
        maintained by hand. Do not claim it is generated without also
        committing the generator — see audit item 3.6).

Gate decisions are counted for diagnostics; nothing here changes phones
directly — it only decides whether a boundary may be treated as
morphological.
"""
from . import resources as _res

VIBHAKTI = frozenset({
    "ले", "लाई", "को", "का", "की", "कै", "मा", "मै", "बाट", "देखि",
})

# Integral-matra lexical words that coincidentally end in a VIBHAKTI string.
# Deliberately TINY (audited cases only); extend only via native review.
VIBHAKTI_LEXICAL_BLOCKERS = frozenset({"नासिका"})

# The single NEW gated relational element admitted by the 2026-08-25
# promotion. Legacy members of rules._RELATIONAL_ELEMENTS keep their
# historically-validated ungated behavior byte-for-byte.
NEW_GATED_RELATIONAL = frozenset({"प्रति"})
PRATI_TAIL = ("p", "r", "a", "t", "i")

_HOSTS = None
GATE_STATS = {"vibhakti": 0, "relational": 0, "blocked": 0,
              "rejected": 0, "none": 0}


def _hosts():
    global _HOSTS
    if _HOSTS is None:
        _HOSTS = set()
        try:
            with open(_res.resource_path("relational_hosts.tsv"),
                      encoding="utf-8") as fh:
                next(fh)  # header
                for line in fh:
                    w = line.strip()
                    if w:
                        _HOSTS.add(w)
        except Exception:
            _HOSTS = set()   # fail-open to pre-gate behavior on missing data
    return _HOSTS


def host_evidence(host):
    return host in _hosts()


def is_vibhakti(element):
    return element in VIBHAKTI


def _match_raw(s, postpos_set):
    if s in postpos_set:
        return None
    best = None
    for p in postpos_set:
        if len(p) < len(s) and s.endswith(p):
            if best is None or len(p) > len(best):
                best = p
    return best


def classify(word):
    """Ownership classification (STRONG HOST_EVIDENCE criterion):

    'vibhakti'   raw productive class — always owned (blockers excepted)
    'blocked'    vibhakti-shaped but on the audited lexical-blocker list
    'relational' ends in a relational element AND host passes HOST_EVIDENCE
                 (corpus hf >= 20 OR seed/verified-lexicon membership)
    'none'       everything else (includes all raw-suffix coincidences)

    This layer NEVER feeds u5 or the join loops; it is ownership truth for
    tags/diagnostics. Phone behavior of legacy paths is byte-stable.
    """
    from .rules import _POSTPOS_SET, _RELATIONAL_ELEMENTS
    el = _match_raw(word, _POSTPOS_SET)
    if el is not None:
        if is_vibhakti(el):
            if word in VIBHAKTI_LEXICAL_BLOCKERS:
                GATE_STATS["blocked"] += 1
                return "blocked"
            GATE_STATS["vibhakti"] += 1
            return "vibhakti"
        GATE_STATS["rejected"] += 1
        return "none"                    # legacy relational-class coincidence
    for rel in sorted(_RELATIONAL_ELEMENTS, key=len, reverse=True):
        if word.endswith(rel) and len(word) > len(rel):
            host = word[:len(word) - len(rel)]
            if rel in NEW_GATED_RELATIONAL:
                ok = len(host) >= 2 and host_evidence(host)
            else:
                ok = True                # legacy members: historically owned
            GATE_STATS["relational" if ok else "rejected"] += 1
            return "relational" if ok else "none"
    GATE_STATS["none"] += 1
    return "none"

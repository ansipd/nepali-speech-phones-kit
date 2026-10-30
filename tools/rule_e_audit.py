# -*- coding: utf-8 -*-
"""
tools/rule_e_audit.py
=====================
RULE-E mechanism audit helpers (shadow-phase integrity, 2026-08-25;
REDESIGN port 2026-09-09 — only the engine-facing helpers the redesign
tests need: get_ops/op_zones/e_entry_kind. The full audit-ledger tooling
that consumes audit/*.tsv artifacts remains in the legacy repo).
"""
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.dirname(_here)
for p in (_root, _here):
    if p not in sys.path:
        sys.path.insert(0, p)

from nspc.core import normalize as _nz        # noqa: E402
from nspc.core import rules as _rules         # noqa: E402
from nspc.core import schwa_scope as _ss       # noqa: E402


def get_ops(lx, host):
    """Return (mechanism, ops, desc, rule_tokens, pipe_tokens) where
    mechanism is 'compiled-scoped' (SCHWA_EXCEPTION anchored ops),
    'derived' (align_delta over a FULL_LEX override's phones), or
    'none'."""
    s = _nz.canonicalize(host)
    e = lx._entries.get(s)
    lx.process(host)                       # trigger lazy scoping
    e = lx._entries.get(s) or {}
    rule_toks, _st = _rules.segment(s, _nz.auto_tag(s))
    pipe_toks, _t, br, _r, src = lx.process(host)
    if e.get("schwa_ops") is not None and e.get("scoped"):
        ops = e["schwa_ops"]
        return "compiled-scoped", ops, _ss.describe_ops(ops), \
            rule_toks, pipe_toks
    if e.get("tokens") and list(pipe_toks) != list(rule_toks):
        d = _ss.align_delta(list(rule_toks), list(pipe_toks))
        if not d["seg"] and not d["head_insert"]:
            ops = _ss.merge_ops(d["ops"])
            return "derived", ops, _ss.describe_ops(ops), \
                rule_toks, pipe_toks
        return "segmental-residue", [], "(non-schwa residue)", \
            rule_toks, pipe_toks
    return "none", [], "", rule_toks, pipe_toks


def op_zones(rule_len, ops):
    """MEDIAL/FINAL per anchored op (FINAL iff hint_pos within last 2)."""
    out = []
    for kind, hint, tok, lft, rgt, cnt in ops:
        dist = rule_len - hint
        out.append((kind, hint, dist, "FINAL" if dist <= 2 else "MEDIAL"))
    return out


def e_entry_kind(e):
    """Seed/curated non-override entry marker."""
    return e is not None and not e.get("tokens")

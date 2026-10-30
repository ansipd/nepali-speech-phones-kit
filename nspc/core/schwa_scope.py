# -*- coding: utf-8 -*-
"""
nspc/core/schwa_scope.py
========================
SCHWA_ONLY scoped-override support (production promotion, 2026-08-25).

A SCHWA_EXCEPTION lexicon entry whose stored pronunciation differs from the
current rule pipeline ONLY by inherent-schwa insertions/deletions is compiled
into ANCHORED SCHWA OPERATIONS instead of a frozen phone sequence:

    op := ("drop",         hint_pos, "a", prev_tok, next_tok|None, n)
        | ("insert_after", hint_pos, "a", left_tok, right_tok|None, n)

At process time the FULL normal segmental pipeline runs first; ops are then
applied by unique neighbor-anchor search. The schema can only ever insert or
delete the literal token "a" — consonant identity, vowel quality/length,
व-mapping, nasals, ज्ञ, conjuncts and loan mappings are structurally
untouchable.

Anchor failure is VISIBLE (lexicon.ANCHOR_FAILURES + warnings) and SAFE:
the unmodified rule output is returned. A scoped entry NEVER falls back to
its historical frozen phones.
"""
import difflib
import warnings

SCHWA = "a"


def _is_schwa(t):
    return t == SCHWA


def align_delta(rule, stored):
    """Align rule/stored token lists.

    Returns dict with:
      ops   list of anchored operations in build-time rule coordinates
      seg   list of segmental-difference records (non-schwa residue)
      head_insert  True if an 'a' would have to anchor at position 0
    """
    ops, seg = [], []
    head_insert = False

    def mk_drop(pos):
        return ("drop", pos, SCHWA,
                rule[pos - 1] if pos > 0 else None,
                rule[pos + 1] if pos + 1 < len(rule) else None, 1)

    def mk_ins(pos):
        # insert BEFORE rule[pos]; needs a left neighbor to anchor on
        if pos <= 0:
            return None
        return ("insert_after", pos - 1, SCHWA,
                rule[pos - 1],
                rule[pos] if pos < len(rule) else None, 1)

    sm = difflib.SequenceMatcher(a=rule, b=stored, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        R, S = rule[i1:i2], stored[j1:j2]
        if tag == "delete":
            for k, t in enumerate(R):
                if _is_schwa(t):
                    ops.append(mk_drop(i1 + k))
                else:
                    seg.append(("del_nonSchwa", t))
        elif tag == "insert":
            for t in S:
                if _is_schwa(t):
                    op = mk_ins(i1)
                    if op is None:
                        head_insert = True
                    else:
                        ops.append(op)
                else:
                    seg.append(("ins_nonSchwa", t))
        else:  # replace
            lead = 0
            while lead < len(S) and _is_schwa(S[lead]):
                lead += 1
            for _ in range(lead):
                op = mk_ins(i1)
                if op is None:
                    head_insert = True
                else:
                    ops.append(op)
            trail = 0
            while trail < len(R) and _is_schwa(R[len(R) - 1 - trail]):
                trail += 1
            for t in range(trail):
                ops.append(mk_drop(i2 - 1 - t))
            res_r = R[:len(R) - trail]
            res_s = S[lead:]
            if res_r or res_s:
                seg.append(("residue", tuple(res_r), tuple(res_s)))
    return {"ops": ops, "seg": seg, "head_insert": head_insert}


def merge_ops(ops):
    """Collapse same-anchor inserts into counted ops (deterministic)."""
    merged, order = {}, []
    for op in ops:
        key = (op[0], op[2], op[3], op[4])
        if key not in merged:
            merged[key] = [0, op[1]]
            order.append(key)
        merged[key][0] += op[5]
    out = []
    for key in order:
        kind, tok, lft, rgt = key
        cnt, hint = merged[key]
        out.append((kind, hint, tok, lft, rgt, cnt))
    return out


def build_scoped_ops_for(word, stored_tokens):
    """word-level wrapper used by the lexicon loader."""
    from . import normalize as _nz
    from . import rules as _rules
    s = _nz.canonicalize(word)
    tags = _nz.auto_tag(s)
    tokens, _steps = _rules.segment(s, tags)
    d = align_delta(tokens, list(stored_tokens))
    if d["seg"] or d["head_insert"]:
        return None
    return merge_ops(d["ops"]) if d["ops"] else []


def apply_ops(tokens, ops):
    """Apply anchored ops to a fresh rule token list.
    Returns (new_tokens, failures:list[str])."""
    out = list(tokens)
    failures = []
    for kind, _hint, tok, lft, rgt, cnt in ops:
        hits = []
        for i, t in enumerate(out):
            if kind == "drop":
                if t != tok:
                    continue
                lp = out[i - 1] if i > 0 else None
                rp = out[i + 1] if i + 1 < len(out) else None
                if lp == lft and rp == rgt:
                    hits.append(i)
            else:  # insert_after
                lp = t
                rp = out[i + 1] if i + 1 < len(out) else None
                if lp == lft and rp == rgt:
                    hits.append(i)
        if len(hits) != 1 or cnt < 1:
            failures.append("%s|%s|%sx%d->%dhits" % (kind, lft, rgt, cnt,
                                                     len(hits)))
            continue
        i = hits[0]
        if kind == "drop":
            del out[i]
        else:
            for c in range(cnt):
                out.insert(i + 1 + c, tok)
    return out, failures


def describe_ops(ops):
    parts = []
    for kind, _h, tok, lft, rgt, cnt in ops:
        arrow = "-%s" % tok if kind == "drop" else "+%s" % tok
        parts.append("%s[%s|%s]%s" % (arrow, lft, rgt,
                                      ("x%d" % cnt) if cnt > 1 else ""))
    return ";".join(parts)

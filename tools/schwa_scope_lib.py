# -*- coding: utf-8 -*-
"""
tools/schwa_scope_lib.py
=====================================================================
SCHWA_ONLY RE-SCOPE — shared library (SHADOW ONLY, not wired into nspc).

Design (Phase C):
    A scoped entry stores SCHWA DECISIONS relative to the CURRENT rule
    pipeline, not a frozen phone sequence:

        op := ("drop",         hint_pos, "a", prev_tok, next_tok|None, n)
            | ("insert_after", hint_pos, "a", left_tok, right_tok|None, n)

    derived ONCE by aligning stored verified phones against fresh
    canonicalize -> auto_tag -> segment() output (difflib alignment;
    replace blocks decomposed into leading stored-'a' inserts + trailing
    rule-'a' drops + explicit segmental residue).

    Application runs the FULL normal segmental pipeline FIRST, then
    locates each op's anchor (unique neighbor-token pair match).
    Zero/ambiguous matches => visible FLAG, rule output returned
    UNMODIFIED. Never falls back silently to FULL_PRONUNCIATION.
"""
import sys, os, csv, difflib, unicodedata
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lexmod
from nspc.core import normalize as _nz
from nspc.core import rules as _rules

LEXICON_PATH = os.path.join(_here, "..", "nspc", "data", "verified_lexicon.tsv")
from nspc.core import resources as _res
GOLD_PATH = _res.gold_path()

SCHWA_TOKENS = {"a"}          # 'a:' etc. are LENGTH decisions -> out of scope


def norm(w):
    return unicodedata.normalize("NFC", (w or "").strip())


def load_verified_rows():
    rows = []
    with open(LEXICON_PATH, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) < 11:
                continue
            rows.append({
                "word": p[0], "verified_phones": p[1],
                "exception_type": p[3].strip(), "retain_meta": p[7].strip(),
                "entry_kind": p[8].strip(), "scope": p[9].strip(),
                "psrc": p[10].strip(),
            })
    return rows


def populations(rows=None):
    rows = rows or load_verified_rows()
    gate = (r["entry_kind"] == "TOKEN_OVERRIDE"
            and r["psrc"] in ("NATIVE", "GOLD_DERIVED"))
    p137 = [r for r in rows
            if gate and r["exception_type"] == "SCHWA_EXCEPTION"]
    p141 = [r for r in rows
            if r["entry_kind"] == "TOKEN_OVERRIDE" and r["scope"] == "SCHWA_ONLY"]
    w137 = {r["word"] for r in p137}
    w141 = {r["word"] for r in p141}
    return p137, p141, w137 & w141, w141 - w137


def rule_tokens(word):
    s = _nz.canonicalize(word)
    tags = _nz.auto_tag(s)
    tokens, _steps = _rules.segment(s, tags)
    return tokens


# ----------------------------------------------------------------------
# delta derivation (corrected alignment)
# ----------------------------------------------------------------------

def align_delta(rule, stored):
    """Return {'ops','seg','unmappable','notes'}.

    ops use BUILD-TIME rule coordinates:
      ("drop",  pos,        "a", prev_tok, next_tok|None, 1)
      ("insert_after", pos, "a", left_tok, right_tok|None, count)
    """
    ops, seg, notes = [], [], []
    unmappable = False

    def mk_drop(pos):
        return ("drop", pos, "a",
                rule[pos - 1] if pos > 0 else None,
                rule[pos + 1] if pos + 1 < len(rule) else None, 1)

    def mk_ins(pos):                      # insert BEFORE rule[pos]
        if pos <= 0:
            return None                   # unanchorable head insert
        return ("insert_after", pos - 1, "a",
                rule[pos - 1],
                rule[pos] if pos < len(rule) else None, 1)

    sm = difflib.SequenceMatcher(a=rule, b=stored, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        R, S = rule[i1:i2], stored[j1:j2]
        if tag == "delete":
            for k, t in enumerate(R):
                if t == "a":
                    ops.append(mk_drop(i1 + k))
                else:
                    seg.append(("del_nonSchwa", i1 + k, t))
        elif tag == "insert":
            for t in S:
                if t == "a":
                    op = mk_ins(i1)
                    if op is None:
                        unmappable = True
                        notes.append("head_insert_unanchorable")
                    else:
                        ops.append(op)
                else:
                    seg.append(("ins_nonSchwa", j1, t))
        else:                             # replace
            # 1) leading stored-'a' run -> inserts before rule[i1]
            lead = 0
            while lead < len(S) and S[lead] == "a":
                lead += 1
            for _ in range(lead):
                op = mk_ins(i1)
                if op is None:
                    unmappable = True
                    notes.append("head_insert_unanchorable")
                else:
                    ops.append(op)
            # 2) trailing rule-'a' run -> drops (never into residue core)
            trail = 0
            while trail < len(R) and R[len(R) - 1 - trail] == "a":
                trail += 1
            for t in range(trail):
                ops.append(mk_drop(i2 - 1 - t))
            # 3) residue = anything not explained by 1)+2)
            res_r = R[:len(R) - trail]
            res_s = S[lead:]
            if res_r or res_s:
                seg.append(("residue", tuple(res_r), tuple(res_s)))
    return {"ops": ops, "seg": seg, "unmappable": unmappable, "notes": notes}


def merge_ops(ops):
    """Collapse same-anchor inserts into counted ops (deterministic)."""
    merged, order = {}, []
    for op in ops:
        kind, _hint, tok, lft, rgt, n = op
        key = (kind, tok, lft, rgt)
        if key not in merged:
            merged[key] = 0
            order.append(key)
        merged[key] += n
    out = []
    for key in order:
        kind, tok, lft, rgt = key
        # recover a representative hint position
        hint = next(o[1] for o in ops if (o[0], o[2], o[3], o[4]) == key)
        out.append((kind, hint, tok, lft, rgt, merged[key]))
    return out


def op_finality(op, rule_len):
    kind, pos, *_rest = op
    if kind == "drop":
        return "FINAL" if pos == rule_len - 1 else "MEDIAL"
    return "FINAL" if pos == rule_len - 1 else "MEDIAL"


def classify_entry(d, ops_merged, rule_len):
    if d["unmappable"]:
        return "CANNOT_REPRESENT_SAFELY"
    if d["seg"]:
        return "SEGMENTAL_DIFFERENCE_PRESENT"
    if not ops_merged:
        return "NO_DELTA"
    if len(ops_merged) == 1:
        fin = op_finality(ops_merged[0], rule_len)
        kind = ops_merged[0][0]
        return ("FINAL_SCHWA_DELETE" if kind == "drop" else "FINAL_SCHWA_RETAIN") \
            if fin == "FINAL" else \
            ("MEDIAL_SCHWA_DELETE" if kind == "drop" else "MEDIAL_SCHWA_RETAIN")
    return "MULTIPLE_SCHWA_SLOTS"


# ----------------------------------------------------------------------
# registry + shadow lexicon
# ----------------------------------------------------------------------

def _apply_ops(tokens, ops, flags):
    out = list(tokens)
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
            else:
                lp = t
                rp = out[i + 1] if i + 1 < len(out) else None
                if lp == lft and rp == rgt:
                    hits.append(i)
        if len(hits) != 1 or cnt < 1:
            flags.append("ANCHOR_FAIL:%s:%s|%s(want%d,got%d)"
                         % (kind, lft, rgt, cnt, len(hits)))
            continue
        i = hits[0]
        if kind == "drop":
            del out[i]
        else:
            for c in range(cnt):
                out.insert(i + 1 + c, tok)
    return out


class SchwaScopedLexicon:
    """Shadow wrapper: identical to production EXCEPT P137 SCHWA_EXCEPTION
    TOKEN_OVERRIDEs are replaced by full rule pipeline + anchored ops."""

    def __init__(self):
        self.base = _lexmod.default()
        self.registry = {}
        self.build_meta = {}
        self.applied = 0
        self.flagged_words = {}
        for r in load_verified_rows():
            if not (r["entry_kind"] == "TOKEN_OVERRIDE"
                    and r["psrc"] in ("NATIVE", "GOLD_DERIVED")
                    and r["exception_type"] == "SCHWA_EXCEPTION"):
                continue
            w = r["word"]
            stored = r["verified_phones"].split()
            rt = rule_tokens(w)
            d = align_delta(rt, stored)
            mops = merge_ops(d["ops"])
            cls = classify_entry(d, mops, len(rt))
            self.build_meta[w] = {"row": r, "rule": rt, "stored": stored,
                                  "delta": d, "merged_ops": mops,
                                  "class": cls}
            safe = cls.startswith(("NO_DELTA", "FINAL_", "MEDIAL_")) \
                or cls == "MULTIPLE_SCHWA_SLOTS"
            self.registry[w] = {
                "ops": mops if safe else [],
                "annotated": [(op, op_finality(op, len(rt))) for op in mops],
                "flags": [] if safe else ["UNMAPPABLE:" + cls],
                "class": cls,
            }

    def process(self, word, mode="default", prev=None, nxt=None):
        s = _nz.canonicalize(word)
        ent = self.base.lookup(s)
        if not (ent is not None and ent.get("tokens")):
            composed = _rules._compose_verified_stem(s, lx=self.base)
            if composed is not None:
                if mode == "phonetic":
                    composed = _rules._apply_phonetic_cleanup(composed)
                return (composed, {"native": True, "morph": True}, "MORPH",
                        True, "morph")
        ov = _rules.bigram_context_override(s, prev=prev, nxt=nxt)
        sc = self.registry.get(s)
        if sc is None or sc["flags"]:
            return self.base.process(word, mode=mode, prev=prev, nxt=nxt)
        if ov is not None and ent is not None and ent.get("gold_verified") \
                and (prev is not None or nxt is not None):
            tags = _nz.auto_tag(s)
            tokens, _st = _rules.segment(s, tags, override=ov)
            branch, retain, _n = ov
            if mode == "phonetic":
                tokens = _rules._apply_phonetic_cleanup(tokens)
            return (tokens, tags, branch, retain, "rule")
        tags = _nz.auto_tag(s)
        tokens, _st = _rules.segment(s, tags)
        flags = []
        new_tokens = _apply_ops(tokens, sc["ops"], flags)
        if flags:
            self.flagged_words[s] = flags
        else:
            self.applied += 1
        if mode == "phonetic":
            new_tokens = _rules._apply_phonetic_cleanup(new_tokens)
        retain = bool(new_tokens) and new_tokens[-1] == "a"
        return (new_tokens, tags, "LEX-SCHWA", retain, "schwa_scope")


# ----------------------------------------------------------------------
# gold evaluation helper
# ----------------------------------------------------------------------

def load_gold():
    g = []
    with open(GOLD_PATH, encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            g.append((norm(row["word"]), row.get("phones", "").split()))
    return g


def prod_tokens(word):
    from nspc import phonemize_word
    return phonemize_word(word)["tokens"]

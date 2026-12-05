# -*- coding: utf-8 -*-
"""
nspc/core/trace.py
=====================================================================
Deterministic, human-readable trace for SPEC §12 ("why did this word sound
like that?"). Wraps g2p + normalize so any output is fully auditable.

Output of trace_word is a dict: {
  surface, nfc, tags, branch, retain, tokens, ipa, steps[]
}
"""
from . import normalize as _nz
from . import inventory as _inv


def trace_word(word, prev=None, nxt=None, window=None, **etym):
    s = _nz.NFC(word)
    facts = _nz.analyze(s)
    # Route through the lexicon so curated entries (foreign loans, fixed
    # tokens, contextual CLR) trace EXACTLY what production emits — a trace
    # that differs from the real output (e.g. showing an-la:a-in while the
    # engine emits anlain) is worse than no trace. prev/nxt/window are
    # honoured so the bigram/clause-window CLR context is identical to the
    # caller's processing.
    from . import lexicon as _lex
    res = _lex.default().process(word, prev=prev, nxt=nxt, window=window)
    tokens, tags, branch, retain, source = res
    steps = ["lexicon lookup: source=" + source]
    if branch is not None:
        steps.append("U5." + branch + " -> " +
                     ("RETAIN" if retain else "DELETE"))
    steps.append("tokens: " + " ".join(tokens))
    ipa = _inv.to_ipa(tokens)
    return {
        "surface": word,
        "nfc": s,
        "codepoints": facts["codepoints"],
        "tags": tags,
        "branch": branch,
        "retain": retain,
        "source": source,
        "note": "",
        "tokens": tokens,
        "ipa": ipa,
        "steps": steps,
        "clr": None,  # filled by trace_word_context when prev/nxt/window known
    }


def trace_word_context(word, prev=None, nxt=None, window=None, **etym):
    """Like trace_word but also resolves CLR (Contextual Lexical Resolution)
    for the word given its neighbor surfaces and optional clause window."""
    tr = trace_word(word, prev=prev, nxt=nxt, window=window, **etym)
    from . import clr as _clr
    if _clr.resolve(word, prev=prev, nxt=nxt, window=window) is not None:
        tr["clr"] = _clr.explain(word, prev=prev, nxt=nxt, window=window)
    return tr


def format_trace(tr):
    lines = ["=== " + tr["surface"] + " ==="]
    lines.append("NFC      : " + tr["nfc"])
    lines.append("codepoints: " + " ".join(tr["codepoints"]))
    lines.append("tags     : " + str({k: v for k, v in tr["tags"].items()
                                      if not k.startswith("_")}))
    lines.append("branch   : U5." + tr["branch"] + " (" +
                 ("RETAIN" if tr["retain"] else "DELETE") + ")")
    lines.append("tokens   : " + " ".join(tr["tokens"]))
    lines.append("IPA      : /" + tr["ipa"] + "/")
    return "\n".join(lines)

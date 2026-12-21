# -*- coding: utf-8 -*-
"""
nspc/core/text.py
=================
THE single public text-processing path for NSPC.

Both the CLI and every validation tool MUST go through this module so there is
exactly ONE implementation of the pipeline:

    normalization -> tokenization -> occurrence context -> CLR ->
    lexicon/rules -> canonical phones

Design notes
------------
* Every occurrence of a spelling is returned as its own record, ordered by
  (sentence_id, token_index). Repeated identical spellings in one sentence are
  NOT collapsed: contextual CLR must resolve each occurrence independently
  (see the §19 regression sentences, e.g. ``तिमी सुनको आवाज सुन``).
* Sentence boundaries (। . ! ? …) are preserved as an explicit field so CLR
  context can never leak across sentences: ``तिमी। गर`` is TWO sentences, so
  ``गर`` must NOT see ``तिमी`` as its previous context.
* Punctuation is never part of the canonical phone tokens; it only influences
  which neighbors a token may see.
"""
import re

from . import normalize as _nz
from . import inventory as _inv
from . import mixed_script as _mixed
from . import numbers as _numbers
from . import normalize_text as _nt

# Genuine sentence-final boundaries. A full stop '.' is only a boundary when it
# is NOT embedded between two Latin letters (e.g. "e.g." is one token), so
# "डा. सिंह" still splits while "e.g." stays intact.
_BOUNDARY_CHARS = set("\u0964.!?\u2026")  # । (U+0964) . ! ? …
_DOT = "."

_DEVANAGARI_RUN = re.compile(r"[\u0900-\u097f]+")
_LATIN_RUN = re.compile(r"[A-Za-z]+")
_DIGIT_RUN = re.compile(r"[0-9]+")


def _prep(text, formal=False):
    """Normalize raw text: BOM, ZWJ/ZWNJ, mixed-script, number expansion.
    This is the single normalization entry shared by tokenization paths."""
    if not text:
        return ""
    if text[0] == "\ufeff":
        text = text[1:]
    text = text.replace("\u200d", "").replace("\u200c", "")
    text = _mixed.normalize_mixed_script(text)
    text = _numbers.normalize_numbers_in_text(text, formal=formal)
    # Repair remaining OCR artifacts (¥ -> र्). Currency ¥ has already been
    # replaced with "येन" above, so this is unambiguous. Doing it on the whole
    # string (not per token) keeps पु¥याउन together as one word.
    text = _nt.ocr_clean(text)
    return text


def _classify_char(ch):
    if "\u0900" <= ch <= "\u097f":
        return "devanagari"
    if "A" <= ch <= "Z" or "a" <= ch <= "z":
        return "latin"
    if "0" <= ch <= "9":
        return "digit"
    if ch.isspace():
        return "space"
    return "other"


def _scan(text):
    """Split normalized text into raw ``{surface, kind, punct_after}`` tokens.

    Contiguous trailing punctuation stays attached to the preceding word,
    while genuine sentence boundaries remain separate for existing CLR
    segmentation. A trailing boundary is sentence-final even if whitespace
    separates it from the last word.
    """
    out = []
    buf = ""
    bufkind = None

    def flush():
        nonlocal buf, bufkind
        if buf:
            out.append({"surface": buf, "kind": bufkind,
                        "punct_after": ""})
            buf, bufkind = "", None

    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        kind = _classify_char(ch)
        if ch in _BOUNDARY_CHARS:
            # '.': boundary only if NOT embedded between two Latin letters.
            if ch == _DOT:
                prev_latin = bool(buf and bufkind == "latin")
                nxt = text[i + 1] if i + 1 < n else ""
                nxt_latin = (nxt and ("A" <= nxt <= "Z" or "a" <= nxt <= "z"))
                if prev_latin and nxt_latin:
                    flush()
                    out.append({"surface": ch, "kind": "other"})
                    i += 1
                    continue
            flush()
            out.append({"surface": ch, "kind": "boundary"})
            i += 1
            continue
        if kind == "space":
            flush()
            i += 1
            continue
        if bufkind is None:
            buf, bufkind = ch, kind
        elif kind == bufkind:
            buf += ch
        else:
            flush()
            buf, bufkind = ch, kind
        i += 1
    flush()

    # Punctuation is metadata, never a canonical phone. Adjacent suffixes
    # do not change the existing word tokenization or contextual neighbors.
    last_word = None
    previous = None
    for i, tok in enumerate(out):
        if tok["kind"] == "other":
            if last_word is not None and previous == i - 1:
                out[last_word]["punct_after"] += tok["surface"]
        elif tok["kind"] == "boundary":
            if last_word is not None:
                out[last_word]["punct_after"] += tok["surface"]
            last_word = None
        elif tok["kind"] == "space":
            # Whitespace does not interrupt punctuation attachment.
            continue
        elif tok["kind"] in ("devanagari", "latin"):
            last_word = i
        else:
            # Digits are transformed before becoming result records. Keep the
            # prior real word so a following sentence marker is not lost.
            pass
        previous = i
    return out


def pause_after(punct_after):
    """Map original text punctuation to bounded TTS pause metadata."""
    if any(c in punct_after for c in ".!?।…"):
        return "long"
    if any(c in punct_after for c in ",;:—–"):
        return "short"
    return "none"


def _ocr_clean(surface):
    return _nt.ocr_clean(surface)


def tokenize_occurrences(text, formal=False):
    """Sentence-aware tokenization.

    Returns a list of occurrence dicts in reading order:
      {sentence_id, token_index, surface, kind}
    where ``kind`` is devanagari | latin | digit | boundary | other.
    ``sentence_id`` increments at every boundary token; token_index restarts
    per sentence. A token at the end of a sentence has NO next-sentence
    neighbor, and a token at the start has NO previous-sentence neighbor.
    """
    text = _prep(text, formal=formal)
    raw = _scan(text)
    occurrences = []
    sent_id = 0
    idx = 0
    for tok in raw:
        if tok["kind"] == "boundary":
            sent_id += 1
            idx = 0
            continue
        surface = _ocr_clean(tok["surface"])
        if not surface:
            continue
        occurrences.append({
            "sentence_id": sent_id,
            "token_index": idx,
            "surface": surface,
            "kind": tok["kind"],
            "punct_after": tok["punct_after"],
        })
        idx += 1
    return occurrences


_WORD_KINDS = ("devanagari", "latin", "digit")


def _neighbors(occs, i):
    """Return (prev_surface, next_surface) for occurrence i, considering only
    word tokens INSIDE THE SAME SENTENCE. Cross-sentence leakage is prevented
    by never looking past a boundary token."""
    target = occs[i]
    sid = target["sentence_id"]
    prev_s = None
    j = i - 1
    while j >= 0:
        if occs[j]["sentence_id"] != sid:
            break
        if occs[j]["kind"] in _WORD_KINDS:
            prev_s = occs[j]["surface"]
            break
        j -= 1
    nxt_s = None
    j = i + 1
    while j < len(occs):
        if occs[j]["sentence_id"] != sid:
            break
        if occs[j]["kind"] in _WORD_KINDS:
            nxt_s = occs[j]["surface"]
            break
        j += 1
    return prev_s, nxt_s


def _clause_window(occs, i, cap=8):
    """Wider clause-window CLR (2026-09-03, §26): the ordered word surfaces of
    the CURRENT clause before occurrence i, most recent last. Bounded:
    * never crosses a sentence boundary (occurrence model §4);
    * capped at `cap` tokens so the window stays cheap and the CLR rules
      stay local (clause-level, not document-level);
    * stops at STRONG clause boundaries — coordinating conjunctions and
  sentence-final punctuation — because a connector ends the previous
  clause and the subject of the next clause is not evidence for the
  target (§25 no-leakage-across-clause-boundaries).
    Returns a list (possibly empty); callers treat it as read-only context.
    """
    target = occs[i]
    sid = target["sentence_id"]
    # Strong clause-closing connectors: a clause ends and a new one (with a
    # new subject) begins after these. Mere contextual markers (पनि, पछि...)
    # do NOT close a clause, so they are not listed here.
    _STRONG = {"र", "अनि", "तथा", "तर", "भने", "वा", "अथवा", "नत्र",
               "गरेपछि", "भएपछि", "भएकाले", "भएकोले", "किनभने", "त्यसैले"}
    window = []
    j = i - 1
    while j >= 0 and len(window) < cap:
        occ = occs[j]
        if occ["sentence_id"] != sid:
            break
        if occ["kind"] in _WORD_KINDS:
            window.append(occ["surface"])
            if occ["surface"] in _STRONG:
                break
        j -= 1
    window.reverse()
    return window


def phonemize_word(word, prev=None, nxt=None, mode="default", window=None):
    """Phonemize ONE word (Devanagari, or a Latin loan/foreign token) with
    optional prev/nxt context surfaces and an optional wider clause window
    (ordered same-clause pre-context surfaces, §26).

    Returns:
      {"text", "tokens", "phones", "ipa", "branch", "retain", "source",
       "tags", "prev", "nxt", "clr"}
    """
    surface = _ocr_clean(word)
    lx = _lex_default()
    if any("\u0966" <= ch <= "\u096f" for ch in surface) and \
            not _LATIN_RUN.search(surface):
        # Numerals expand through the same number pipeline the sentence path
        # uses (owner correction 2026-12-10): १४औँ must be c au dh a au~,
        # not just the ordinal tail au~. Scoped to Devanagari-digit surfaces
        # with no Latin letters so mixed loan tokens (MP3, COVID19) keep the
        # old one-token behavior. The expanded parts carry no digits, so this
        # cannot recurse.
        occs = [o for o in tokenize_occurrences(surface, formal=False)
                if o["kind"] in ("devanagari", "latin")]
        if occs:
            tokens, tags, branch, retain, source = [], {}, "C6", False, "rule"
            for k, occ in enumerate(occs):
                part = phonemize_word(
                    occ["surface"],
                    prev=prev if k == 0 else None,
                    nxt=nxt if k == len(occs) - 1 else None,
                    mode=mode,
                    window=window if k == 0 else None,
                )
                tokens.extend(part["tokens"])
                tags.update(part["tags"])
                branch = part["branch"] or branch
                retain = retain or part["retain"]
                source = part["source"] or source
            return {
                "text": surface, "tokens": tokens,
                "phones": " ".join(tokens), "ipa": _inv.to_ipa(tokens),
                "branch": branch, "retain": retain, "source": source,
                "tags": dict(tags), "prev": prev, "nxt": nxt, "clr": None,
            }
    if _LATIN_RUN.fullmatch(surface) and not _DEVANAGARI_RUN.fullmatch(surface):
        # ONE English path: the same table + converter the sentence pipeline
        # uses. This replaces the old second dictionary and the raw-ASCII
        # letter fallback, so a word cannot get a different answer depending
        # on whether it arrived alone or inside a sentence.
        dev = _mixed.transliterate_roman(surface)
        parts = [p for p in dev.split() if p]
        tokens, tags, branch, retain, source = [], {}, "C5", False, "rule"
        for k, part in enumerate(parts):
            res = lx.process(part,
                             mode=mode,
                             prev=prev if k == 0 else None,
                             nxt=nxt if k == len(parts) - 1 else None,
                             window=window if k == 0 else None)
            tokens.extend(res[0])
            tags.update(res[1])
            branch = res[2] if res[2] else branch
            retain = retain or res[3]
            source = res[4] or source
        return {
            "text": surface, "tokens": tokens, "phones": " ".join(tokens),
            "ipa": _inv.to_ipa(tokens), "branch": branch, "retain": retain,
            "source": source, "tags": dict(tags), "prev": prev, "nxt": nxt,
            "clr": None,
        }
    res = lx.process(surface, mode=mode, prev=prev, nxt=nxt, window=window)
    tokens, tags, branch, retain, source = res
    # Option B (owner 2026-11-30): bounded English loan suffixes are handled
    # by rule, so their governed rows can be pruned. Only on the rule path.
    if source == "rule":
        fixed = _nz.loan_join_schwa_fix(surface, tokens)
        if fixed is not None:
            tokens = fixed
    return {
        "text": surface, "tokens": tokens, "phones": " ".join(tokens),
        "ipa": _inv.to_ipa(tokens), "branch": branch, "retain": retain,
        "source": source, "tags": dict(tags), "prev": prev, "nxt": nxt,
        "clr": None,
    }


def phonemize_text(text, mode="default", formal=False):
    """Phonemize a full text through the single public pipeline.

    Returns an ordered list of occurrence records (word tokens only):
      {"sentence_id", "token_index", "text", "phones", "ipa", "tokens",
       "branch", "retain", "source", "tags", "prev", "nxt", "window"}
    Repeated spellings keep every occurrence as its own record.
    """
    occs = tokenize_occurrences(text, formal=formal)
    results = []
    for i, occ in enumerate(occs):
        if occ["kind"] not in ("devanagari", "latin"):
            continue
        prev, nxt = _neighbors(occs, i)
        window = _clause_window(occs, i)
        rec = phonemize_word(occ["surface"], prev=prev, nxt=nxt, mode=mode,
                             window=window)
        rec["sentence_id"] = occ["sentence_id"]
        rec["token_index"] = occ["token_index"]
        # Expose the same-clause pre-context window used by CLR so traces and
        # the web workbench can replay the exact decision (sibling branch
        # 2026-12-04). It is debug metadata and does not alter `phones`.
        rec["punct_after"] = occ["punct_after"]
        rec["pause"] = pause_after(rec["punct_after"])
        rec["window"] = window
        results.append(rec)
    return results


def _lex_default():
    from . import lexicon as _lex
    return _lex.default()

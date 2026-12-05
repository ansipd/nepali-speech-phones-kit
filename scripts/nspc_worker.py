#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Persistent NDJSON worker bridging Node.js (server.ts) to the real nspc package.
Loads the lexicon once into memory and serves sub-millisecond G2P requests over
stdin/stdout JSON lines.
"""
import csv
import json
import os
import sys
import traceback

sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")

# Ensure repository root is importable
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc import _version as _ver
from nspc.core import inventory as _inv
from nspc.core import lexicon as _lex
from nspc.core import resources as _res
from nspc.core import rules as _rules
from nspc.core import schema as _schema
from nspc.core import text as _text
from nspc.core import trace as _trace

# Pre-warm lexicon and standalone vocabulary once
_LEX = _lex.default()
_STANDALONE = _rules._standalone_vocab()

_GOLD_ROWS = None


def _load_gold():
    global _GOLD_ROWS
    if _GOLD_ROWS is not None:
        return _GOLD_ROWS
    rows = []
    try:
        path = _res.gold_path()
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                if not row or not row.get("word"):
                    continue
                rows.append({
                    "id": row.get("id", ""),
                    "word": row.get("word", "").strip(),
                    "phones": row.get("phones", "").strip(),
                    "ipa": row.get("ipa", "").strip(),
                    "schwa_labels": row.get("schwa_labels", "").strip(),
                })
    except Exception:
        rows = []
    _GOLD_ROWS = rows
    return _GOLD_ROWS


def _load_verified_meta():
    """Load human-readable metadata from verified_lexicon.tsv for browsing."""
    meta = {}
    try:
        path = _res.resource_path("verified_lexicon.tsv")
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                parts = s.split("\t")
                if len(parts) < 2:
                    continue
                word = parts[0].strip()
                meta[word] = {
                    "verified_phones": parts[1].strip() if len(parts) > 1 else "",
                    "exception_type": parts[3].strip() if len(parts) > 3 else "",
                    "phenomenon": parts[4].strip() if len(parts) > 4 else "",
                    "source_batch": parts[5].strip() if len(parts) > 5 else "",
                    "native_verified": parts[6].strip() if len(parts) > 6 else "",
                    "entry_kind": parts[8].strip() if len(parts) > 8 else "",
                    "notes": parts[11].strip() if len(parts) > 11 else "",
                }
    except Exception:
        pass
    return meta


_VERIFIED_META = _load_verified_meta()


def _sanitize_tags(tags):
    if not isinstance(tags, dict):
        return {}
    out = {}
    for k, v in tags.items():
        if str(k).startswith("_"):
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[str(k)] = v
        elif isinstance(v, (list, tuple, set)):
            out[str(k)] = [str(x) for x in v]
        else:
            out[str(k)] = str(v)
    return out


def handle_phonemize(payload):
    text = str(payload.get("text") or "")
    mode = str(payload.get("mode") or "default")
    if mode not in ("default", "phonetic"):
        mode = "default"
    formal = bool(payload.get("formal", False))
    debug_clr = bool(payload.get("debug_clr", True))

    records = _text.phonemize_text(text, mode=mode, formal=formal)
    out = []
    for r in records:
        item = {
            "sentence_id": r.get("sentence_id", 0),
            "token_index": r.get("token_index", 0),
            "text": r.get("text", ""),
            "phones": r.get("phones", ""),
            "ipa": r.get("ipa", ""),
            "tokens": list(r.get("tokens", [])),
            "branch": r.get("branch"),
            "retain": bool(r.get("retain", False)),
            "source": r.get("source", "rule"),
            "oov": r.get("source", "rule") == "rule",
            "prev": r.get("prev"),
            "nxt": r.get("nxt"),
            "punct_after": r.get("punct_after", ""),
            "pause": r.get("pause", "none"),
            "tags": _sanitize_tags(r.get("tags", {})),
            "trace": [],
            "clr": None,
            "codepoints": [],
        }
        if debug_clr:
            tr = _trace.trace_word_context(
                r["text"], prev=r.get("prev"), nxt=r.get("nxt"), window=r.get("window")
            )
            item["trace"] = list(tr.get("steps", []))
            item["clr"] = tr.get("clr")
            item["codepoints"] = list(tr.get("codepoints", []))
        out.append(item)

    full_ipa = "  ".join(item["ipa"] for item in out if item["ipa"])
    full_phones = " | ".join(item["phones"] for item in out if item["phones"])
    return {
        "records": out,
        "summary": {
            "token_count": len(out),
            "sentence_count": (max((r["sentence_id"] for r in out), default=-1) + 1) if out else 0,
            "oov_count": sum(1 for r in out if r["oov"]),
            "lexicon_count": sum(1 for r in out if not r["oov"]),
            "clr_count": sum(1 for r in out if r["clr"] is not None),
            "full_ipa": full_ipa,
            "full_phones": full_phones,
        },
    }


def handle_inventory(_payload):
    vowels = [
        {"token": tok, "ipa": _inv.TO_IPA.get(tok, tok)}
        for tok in sorted(_inv.VOWELS)
    ]
    consonants = [
        {"token": tok, "ipa": _inv.TO_IPA.get(tok, tok)}
        for tok in sorted(_inv.CONSONANTS)
    ]
    gold = _load_gold()
    token_overrides = sum(1 for e in _LEX._entries.values() if e.get("tokens"))
    return {
        "version": _ver.__version__,
        "total_tokens": len(_inv.ALL_TOKENS),
        "vowels": vowels,
        "consonants": consonants,
        "stats": {
            "lexicon_entries": len(_LEX._entries),
            "token_overrides": token_overrides,
            "standalone_words": len(_STANDALONE),
            "gold_rows": len(gold),
            "verified_rows": len(_VERIFIED_META),
        },
    }


def handle_lexicon(payload):
    q = str(payload.get("q") or "").strip().lower()
    kind = str(payload.get("kind") or "all")  # all | override | tag | yes | auto | legacy
    limit = max(1, min(int(payload.get("limit") or 50), 200))
    offset = max(0, int(payload.get("offset") or 0))

    matches = []
    for word, entry in _LEX._entries.items():
        meta = _VERIFIED_META.get(word, {})
        has_tokens = bool(entry.get("tokens"))
        native = meta.get("native_verified", "")
        if kind == "override" and not has_tokens:
            continue
        if kind == "tag" and has_tokens:
            continue
        if kind == "yes" and native != "YES":
            continue
        if kind == "auto" and native != "AUTO":
            continue
        if kind == "legacy" and native != "LEGACY":
            continue

        phones = " ".join(entry["tokens"]) if has_tokens else ""
        if q:
            haystack = " ".join([
                word.lower(),
                phones.lower(),
                meta.get("exception_type", "").lower(),
                meta.get("phenomenon", "").lower(),
                meta.get("notes", "").lower(),
            ])
            if q not in haystack:
                continue

        matches.append((word, entry, meta, phones))

    total = len(matches)
    page = matches[offset:offset + limit]
    items = []
    for word, entry, meta, phones in page:
        toks = list(entry["tokens"]) if entry.get("tokens") else []
        items.append({
            "word": word,
            "phones": phones,
            "ipa": _inv.to_ipa(toks) if toks else "",
            "has_override": bool(toks),
            "retain": entry.get("retain"),
            "native_verified": meta.get("native_verified", ""),
            "exception_type": meta.get("exception_type", ""),
            "entry_kind": meta.get("entry_kind", "TOKEN_OVERRIDE" if toks else "SEED"),
            "source_batch": meta.get("source_batch", ""),
            "notes": meta.get("notes", ""),
        })

    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": items,
    }


def handle_gold(payload):
    q = str(payload.get("q") or "").strip().lower()
    only_mismatch = bool(payload.get("only_mismatch", False))
    limit = max(1, min(int(payload.get("limit") or 50), 200))
    offset = max(0, int(payload.get("offset") or 0))

    gold = _load_gold()
    filtered = []
    for row in gold:
        if q:
            if (
                q not in row["word"].lower()
                and q not in row["phones"].lower()
                and q not in row["ipa"].lower()
                and q != row["id"]
            ):
                continue
        filtered.append(row)

    def _eval_gold_word(word):
        recs = _text.phonemize_text(word)
        if not recs:
            rec = _text.phonemize_word(word)
            return rec["phones"], rec["ipa"], rec["source"], rec["branch"]
        phones = " ".join(r["phones"] for r in recs if r["phones"])
        ipa = " ".join(r["ipa"] for r in recs if r["ipa"])
        sources = sorted({r["source"] for r in recs})
        branches = [r["branch"] for r in recs if r["branch"]]
        return phones, ipa, "+".join(sources), (branches[0] if branches else None)

    if only_mismatch:
        mismatches = []
        for row in filtered:
            ep, ei, esrc, ebr = _eval_gold_word(row["word"])
            if ep != row["phones"]:
                mismatches.append((row, ep, ei, esrc, ebr))
        total = len(mismatches)
        page = mismatches[offset:offset + limit]
        items = [
            {
                **row,
                "engine_phones": ep,
                "engine_ipa": ei,
                "engine_source": esrc,
                "engine_branch": ebr,
                "match": False,
            }
            for row, ep, ei, esrc, ebr in page
        ]
        return {"total": total, "offset": offset, "limit": limit, "items": items}

    total = len(filtered)
    page = filtered[offset:offset + limit]
    items = []
    for row in page:
        ep, ei, esrc, ebr = _eval_gold_word(row["word"])
        items.append({
            **row,
            "engine_phones": ep,
            "engine_ipa": ei,
            "engine_source": esrc,
            "engine_branch": ebr,
            "match": ep == row["phones"],
        })
    return {"total": total, "offset": offset, "limit": limit, "items": items}


def handle_selfcheck(_payload):
    checks = []

    def add(name, fn):
        try:
            ok, detail = fn()
            checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        except Exception as e:
            checks.append({"name": name, "ok": False, "detail": f"EXCEPTION: {e}"})

    for res_name in (
        "verified_lexicon.tsv",
        "seed_lexicon.tsv",
        "standalone_words.tsv",
        "relational_hosts.tsv",
        "curated_lexicon.tsv",
    ):
        def _mk(rn=res_name):
            p = _res.resource_path(rn)
            return (os.path.exists(p) and os.path.getsize(p) > 0), f"{rn} ({os.path.getsize(p):,} bytes)"
        add(f"Runtime resource: {res_name}", _mk)

    add("Standalone vocabulary loads", lambda: (len(_STANDALONE) > 0, f"{len(_STANDALONE):,} standalone words"))

    def _lex_ok():
        n = len(_LEX._entries)
        tok = sum(1 for e in _LEX._entries.values() if e.get("tokens"))
        return (n > 0 and tok > 0), f"{n:,} entries, {tok:,} token overrides"
    add("Lexicon loads", _lex_ok)

    add("Canonical inventory valid", lambda: (bool(_inv.VALID and len(_inv.VALID) >= 40), f"{len(_inv.VALID)} canonical tokens"))

    def _schema_ok():
        problems = _schema.validate_lexicon_tsv()
        gold = None
        try:
            gold = _res.gold_path()
        except FileNotFoundError:
            pass
        if gold is not None:
            problems += _schema.validate_authoritative_gold()
        if not problems:
            return True, "Lexicon + authoritative Gold schema valid"
        return False, f"{len(problems)} schema problems (first: {problems[0][:140]})"
    add("Lexicon & Gold schema", _schema_ok)

    def _smoke():
        bad = []
        samples = ("विकास", "अक्सर", "वा", "फिल्म", "पक्ष", "तिमी गर", "बसबाट ओर्लेर यहाँ बस")
        for w in samples:
            for r in _text.phonemize_text(w):
                for tok in r["tokens"]:
                    if not _inv.is_valid_token(tok):
                        bad.append(f"{r['text']} -> invalid {tok!r}")
        if bad:
            return False, "; ".join(bad[:3])
        return True, f"{len(samples)} representative inputs produced valid canonical phones"
    add("Smoke words valid", _smoke)

    return {
        "version": _ver.__version__,
        "passed": all(c["ok"] for c in checks),
        "checks": checks,
    }


HANDLERS = {
    "phonemize": handle_phonemize,
    "inventory": handle_inventory,
    "lexicon": handle_lexicon,
    "gold": handle_gold,
    "selfcheck": handle_selfcheck,
}


def main():
    # Signal readiness
    sys.stdout.write(json.dumps({"ready": True, "version": _ver.__version__}, ensure_ascii=False) + "\n")
    sys.stdout.flush()

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        req_id = None
        try:
            msg = json.loads(raw)
            req_id = msg.get("id")
            action = msg.get("action")
            payload = msg.get("payload") or {}
            fn = HANDLERS.get(action)
            if fn is None:
                resp = {"id": req_id, "ok": False, "error": f"Unknown action: {action}"}
            else:
                resp = {"id": req_id, "ok": True, "data": fn(payload)}
        except Exception as exc:
            resp = {
                "id": req_id,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            }
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()

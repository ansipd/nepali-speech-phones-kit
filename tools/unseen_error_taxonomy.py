# -*- coding: utf-8 -*-
"""Fine-grained taxonomy + pronunciation-folding diagnostics for the frozen
unseen benchmark.

Swar-borrowed idea (2026-12-20): evaluate two G2P outputs by mapping both
sides to a shared token view, report word accuracy, and break the residual
errors into structural categories (final/medial schwa, substitution,
insertion, deletion, multiple).  This is adapted from the conceptual design
of Swar's ``pipeline/eval_g2p.py`` (MIT, Naamche Labs); no code or data was
copied.  NSPC's own canonical token set in ``nspc/core/inventory.py`` is the
single source of truth.

The fold layers are DIAGNOSTIC ONLY.  They never edit the engine, lexicon or
Gold/silver data.  Layer 2 (``owner_bw``) is the owner-ruled b<->w free
variation already used by ``tools/benchmark_unseen.py``.  Later layers show
how much of the gap is explained by documented orthographic conventions
(क्ष realizations, सिंह-type nasal+h, loan-word final schwa), i.e. the
"convention floor", so future rules can focus on genuine residual errors.

Usage:
    python tools/unseen_error_taxonomy.py
    python tools/unseen_error_taxonomy.py --input audit/loop/BATCH_AUTO_20261220_184208_unseen.tsv
    python tools/unseen_error_taxonomy.py --taxonomy-layer strict --show 2
    python tools/unseen_error_taxonomy.py --out audit/loop/UNSEEN_TAXONOMY.tsv --json-out summary.json
"""
from __future__ import annotations

import argparse
import csv
import glob
import io
import json
import os
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TITLE = "pronunciation-folding + error-taxonomy diagnostics"

# Cumulative layers.  owner_bw is the official unseen headline; the rest are
# diagnostic convention folds (never applied to the engine or lexicon).
FOLD_LAYERS = (
    ("strict", "raw exact token match"),
    ("owner_bw", "+ owner b<->w free variation (headline)"),
    ("owner_bw+ksha", "+ क्ष orthographic-convention fold"),
    ("owner_bw+ksha+nasal_h", "+ सिंह-type nasal+h fold"),
    ("owner_bw+ksha+nasal_h+loan_final_schwa",
     "+ optional final /a/ after consonant (loan-coda floor)"),
)
HEADLINE_LAYER = "owner_bw"

TAXONOMY_LABELS = (
    ("final_schwa_extra_engine", "engine adds final /a/"),
    ("final_schwa_missing_engine", "engine drops final /a/"),
    ("medial_schwa_extra_engine", "engine inserts medial /a/"),
    ("medial_schwa_missing_engine", "engine drops medial /a/"),
    ("single_substitution", "one phone substituted"),
    ("insertion", "non-schwa insertion"),
    ("deletion", "non-schwa deletion"),
    ("replacement", "multi-token replacement"),
    ("multiple", "more than one edit block"),
)


def default_input():
    """Latest frozen unseen batch, or a clear error when none exists."""
    files = glob.glob(os.path.join(ROOT, "audit", "loop", "BATCH_*_unseen.tsv"))
    if not files:
        raise SystemExit("no BATCH_*_unseen.tsv under audit/loop; pass --input")
    return max(files, key=os.path.getmtime)


def load_rows(path):
    """Read benchmark_unseen output rows into a list of dicts."""
    rows = []
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            w = (row.get("word") or "").strip()
            if not w:
                continue
            rows.append({
                "word": w,
                "gold_phones": tuple((row.get("gold_phones") or "").split()),
                "engine_phones": tuple((row.get("engine_phones") or "").split()),
            })
    return rows


def fold_bw(toks):
    """Owner ruling 2026-11-30: b and w are free variation."""
    return tuple("W" if t in ("b", "w") else t for t in toks)


def fold_ksha(toks):
    """Collapse documented क्ष realizations to one diagnostic marker.

    NSPC emits k ch y / ch y / k ch depending on position; Google-side Gold
    often writes k ch.  This fold only measures how many errors are क्ष
    convention differences.
    """
    out = []
    i, n = 0, len(toks)
    while i < n:
        if tuple(toks[i:i + 3]) == ("k", "ch", "y"):
            out.append("KSHA")
            i += 3
        elif tuple(toks[i:i + 2]) in (("k", "ch"), ("ch", "y")):
            out.append("KSHA")
            i += 2
        else:
            out.append(toks[i])
            i += 1
    return tuple(out)


def fold_nasal_h(toks):
    """Collapse ng h / m h alternations (सिंह-family) for diagnosis."""
    out = []
    i, n = 0, len(toks)
    while i < n:
        if tuple(toks[i:i + 2]) in (("ng", "h"), ("m", "h")):
            out.append("NASAL_H")
            i += 2
        else:
            out.append(toks[i])
            i += 1
    return tuple(out)


def fold_loan_final_schwa(toks):
    """Optionally ignore one word-final /a/ after a consonant cluster/vowel.

    Loanword final schwa is owner-mandated lexicon-only, so this is a floor
    measurement, not a rule candidate.
    """
    toks = tuple(toks)
    if len(toks) > 1 and toks[-1] == "a":
        return toks[:-1]
    return toks


def apply_fold(toks, layer):
    """Return the cumulative folded token tuple for one named layer."""
    toks = tuple(toks)
    if layer == "strict":
        return toks
    folded = fold_bw(toks)
    if layer == "owner_bw":
        return folded
    folded = fold_ksha(folded)
    if layer == "owner_bw+ksha":
        return folded
    folded = fold_nasal_h(folded)
    if layer == "owner_bw+ksha+nasal_h":
        return folded
    folded = fold_loan_final_schwa(folded)
    if layer == "owner_bw+ksha+nasal_h+loan_final_schwa":
        return folded
    raise ValueError("unknown fold layer: %s" % layer)


def classify_error(gold, engine):
    """Return (taxonomy, detail) for a non-matching gold/engine pair."""
    g, e = tuple(gold), tuple(engine)
    if g == e:
        return "", ""
    if e == g + ("a",):
        return "final_schwa_extra_engine", "+a#"
    if g == e + ("a",):
        return "final_schwa_missing_engine", "-a#"
    sm = SequenceMatcher(None, g, e, autojunk=False)
    ops = [(tag, g[i1:i2], e[j1:j2], i1, i2)
           for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]
    if len(ops) == 1:
        tag, a, b, i1, i2 = ops[0]
        if tag == "insert" and b == ("a",):
            if i1 == len(g):
                return "final_schwa_extra_engine", "+a#"
            return "medial_schwa_extra_engine", "+a@%d" % i1
        if tag == "delete" and a == ("a",):
            if i1 == len(g) - 1:
                return "final_schwa_missing_engine", "-a#"
            return "medial_schwa_missing_engine", "-a@%d" % i1
        if tag == "replace" and len(a) == 1 and len(b) == 1:
            return "single_substitution", "%s->%s" % (a[0], b[0])
        if tag == "insert":
            return "insertion", "+" + " ".join(b)
        if tag == "delete":
            return "deletion", "-" + " ".join(a)
        if tag == "replace":
            return "replacement", "%s=>%s" % (" ".join(a), " ".join(b))
    return "multiple", "%d edit blocks" % len(ops)


def evaluate_rows(rows, taxonomy_layer=HEADLINE_LAYER):
    """Score all rows under every fold layer and classify residual errors."""
    total = len(rows)
    layer_stats = []
    for layer, desc in FOLD_LAYERS:
        matched = 0
        for row in rows:
            if apply_fold(row["gold_phones"], layer) == apply_fold(row["engine_phones"], layer):
                matched += 1
        layer_stats.append({
            "layer": layer,
            "description": desc,
            "matches": matched,
            "pct": (100.0 * matched / total) if total else 0.0,
        })
    names = [x[0] for x in FOLD_LAYERS]
    for i, stat in enumerate(layer_stats):
        prev = layer_stats[i - 1]["matches"] if i else 0
        stat["marginal"] = stat["matches"] - prev
    resolved_by = Counter()
    taxonomy = Counter()
    details = Counter()
    examples = defaultdict(list)
    output_rows = []
    for row in rows:
        g, e = row["gold_phones"], row["engine_phones"]
        resolved = ""
        for layer in names:
            if apply_fold(g, layer) == apply_fold(e, layer):
                resolved = layer
                break
        if resolved:
            resolved_by[resolved] += 1
        tax, detail = classify_error(g, e)
        if not tax and apply_fold(g, taxonomy_layer) != apply_fold(e, taxonomy_layer):
            tax, detail = "multiple", "folded tokens differ"
        if tax and apply_fold(g, taxonomy_layer) != apply_fold(e, taxonomy_layer):
            taxonomy[tax] += 1
            details[(tax, detail)] += 1
            if len(examples[tax]) < 5:
                examples[tax].append((row["word"], " ".join(g), " ".join(e)))
        headline_match = (apply_fold(g, HEADLINE_LAYER) ==
                          apply_fold(e, HEADLINE_LAYER))
        output_rows.append({
            "word": row["word"],
            "gold_phones": " ".join(g),
            "engine_phones": " ".join(e),
            "strict_match": "1" if g == e else "0",
            "official_match": "1" if headline_match else "0",
            "resolved_by_fold": resolved,
            "taxonomy": tax,
            "taxonomy_detail": detail,
        })
    return {
        "total": total,
        "layers": layer_stats,
        "headline_layer": HEADLINE_LAYER,
        "taxonomy_layer": taxonomy_layer,
        "resolved_by_fold": dict(resolved_by),
        "taxonomy": dict(taxonomy),
        "details": details,
        "examples": examples,
        "rows": output_rows,
    }


def _print_report(result, input_path, show=3):
    total = result["total"]
    print("input: %s" % input_path)
    print("rows scored: %d" % total)
    print()
    print("=== pronunciation-folding layers (diagnostic only) ===")
    for stat in result["layers"]:
        tag = "  [headline]" if stat["layer"] == HEADLINE_LAYER else ""
        print("  %-42s %5d / %d = %6.2f%%  (%+d)%s" % (
            stat["layer"], stat["matches"], total, stat["pct"],
            stat["marginal"], tag))
    print()
    layer = result["taxonomy_layer"]
    n_err = sum(result["taxonomy"].values())
    print("=== residual error taxonomy at %s (%d errors) ===" % (layer, n_err))
    for key, desc in TAXONOMY_LABELS:
        n = result["taxonomy"].get(key, 0)
        if n:
            print("  %-30s %5d  (%5.1f%% of errors)  %s" % (
                key, n, 100.0 * n / n_err if n_err else 0.0, desc))
    for key in sorted(result["taxonomy"]):
        if key not in dict(TAXONOMY_LABELS):
            n = result["taxonomy"][key]
            print("  %-30s %5d  (%.1f%% of errors)" % (
                key, n, 100.0 * n / n_err if n_err else 0.0))
    subs = [(det, n) for (tax, det), n in result["details"].items()
            if tax == "single_substitution"]
    if subs:
        print()
        print("top single substitutions:")
        for det, n in sorted(subs, key=lambda x: (-x[1], x[0]))[:15]:
            print("  %-16s %4d" % (det, n))
    if show > 0:
        for key, desc in TAXONOMY_LABELS:
            exs = result["examples"].get(key)
            if not exs:
                continue
            print()
            print("--- %s: %s ---" % (key, desc))
            for w, g, e in exs[:show]:
                print("  %-20s gold: %-36s engine: %s" % (w, g, e))


def write_tsv(path, rows):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tgold_phones\tengine_phones\tstrict_match\t"
                 "official_match\tresolved_by_fold\ttaxonomy\ttaxonomy_detail\n")
        for r in rows:
            fh.write("\t".join([
                r["word"], r["gold_phones"], r["engine_phones"],
                r["strict_match"], r["official_match"],
                r["resolved_by_fold"], r["taxonomy"], r["taxonomy_detail"],
            ]) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=TITLE)
    ap.add_argument("--input", default=None,
                    help="benchmark_unseen per-word TSV (default: latest BATCH_*_unseen.tsv)")
    ap.add_argument("--taxonomy-layer", default=HEADLINE_LAYER,
                    choices=[x[0] for x in FOLD_LAYERS],
                    help="which cumulative fold layer defines residual errors")
    ap.add_argument("--show", type=int, default=3,
                    help="example rows per taxonomy class (0 = none)")
    ap.add_argument("--out", help="write per-word taxonomy TSV here")
    ap.add_argument("--json-out", help="write JSON summary here")
    args = ap.parse_args(argv)
    path = args.input or default_input()
    rows = load_rows(path)
    result = evaluate_rows(rows, taxonomy_layer=args.taxonomy_layer)
    _print_report(result, path, show=args.show)
    if args.out:
        write_tsv(args.out, result["rows"])
        print("\nwrote per-word taxonomy: %s" % args.out)
    if args.json_out:
        summary = {
            "input": os.path.abspath(path),
            "total": result["total"],
            "headline_layer": result["headline_layer"],
            "taxonomy_layer": result["taxonomy_layer"],
            "layers": result["layers"],
            "resolved_by_fold": result["resolved_by_fold"],
            "taxonomy": result["taxonomy"],
            "details": {"%s|%s" % k: v for k, v in result["details"].items()},
        }
        with io.open(args.json_out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("wrote JSON summary: %s" % args.json_out)


if __name__ == "__main__":
    main()

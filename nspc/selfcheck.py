# -*- coding: utf-8 -*-
"""
nspc/selfcheck.py — one-command production release self-check (§23).

Validates that a release works WITHOUT engineering knowledge:

  * runtime resources present (all five packaged resources: verified
    lexicon, seed, relational hosts, standalone-word vocabulary, curated
    lexicon);
  * lexicon loads with nonzero entries;
  * canonical inventory valid;
  * registry schema valid (lexicon TSV);
  * expected counts are nonzero;
  * representative smoke words produce valid phones;
  * package version displayed.

Prints a clear PASS / FAIL and returns a bool. Run via:
    python -m nspc.cli --self-check
    python -m nspc.selfcheck
"""
import sys

__all__ = ["run", "results"]


def _check(name, fn):
    try:
        ok, detail = fn()
    except Exception as e:  # pragma: no cover
        return (name, False, "EXCEPTION: %s" % e)
    return (name, bool(ok), detail)


def run():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    from . import _version as _ver
    from .core import inventory as _inv
    from .core import lexicon as _lex
    from .core import resources as _res
    from .core import schema as _schema
    from .core import text as _text

    checks = []

    def _res_present(name):
        def f():
            p = _res.resource_path(name)
            import os
            return (os.path.exists(p) and os.path.getsize(p) > 0), str(p)
        return f

    checks.append(("runtime resource: verified_lexicon.tsv",
                   _res_present("verified_lexicon.tsv")))
    checks.append(("runtime resource: seed_lexicon.tsv",
                   _res_present("seed_lexicon.tsv")))
    # standalone_words.tsv and relational_hosts.tsv are REQUIRED runtime
    # resources too: the compound-join rule and the relational-boundary gate
    # fail loudly (raise) when they are absent. Validating them here moves
    # that failure from first-use to release check, where it belongs.
    checks.append(("runtime resource: standalone_words.tsv",
                   _res_present("standalone_words.tsv")))
    checks.append(("runtime resource: relational_hosts.tsv",
                   _res_present("relational_hosts.tsv")))
    # curated_lexicon.tsv (audit 3.4): the curated entries moved out of a
    # Python literal into a packaged TSV; a missing file must fail at release
    # check, not silently drop every curated word at first use.
    checks.append(("runtime resource: curated_lexicon.tsv",
                   _res_present("curated_lexicon.tsv")))

    def _standalone_vocab_loads():
        from .core import rules as _rules
        v = _rules._standalone_vocab()
        return len(v) > 0, "standalone words=%d" % len(v)
    checks.append(("standalone vocabulary loads", _standalone_vocab_loads))

    def _lexicon_loads():
        lx = _lex.default()
        n = len(lx._entries)
        tok = sum(1 for e in lx._entries.values() if e.get("tokens"))
        return (n > 0 and tok > 0), "entries=%d token_overrides=%d" % (n, tok)
    checks.append(("lexicon loads", _lexicon_loads))

    def _inventory_ok():
        return bool(_inv.VALID and len(_inv.VALID) >= 40), \
            "valid tokens=%d" % len(_inv.VALID)
    checks.append(("canonical inventory valid", _inventory_ok))

    def _schema_ok():
        problems = _schema.validate_lexicon_tsv()
        # The authoritative Gold is a repo research file, NOT packaged. In an
        # installed wheel (no repo) it is legitimately absent; validate it
        # whenever the checkout actually provides it (data/gold/gold.tsv).
        gold = None
        try:
            gold = _res.gold_path()
        except FileNotFoundError:
            pass
        if gold is not None:
            problems += _schema.validate_authoritative_gold()
        detail = ("lexicon + authoritative Gold schema valid" if gold is not None
                  else "lexicon schema valid (authoritative Gold not in checkout)")
        if not problems:
            return True, detail
        return False, "schema problems: %d (first: %s)" % (
            len(problems), problems[0][:120])
    checks.append(("lexicon + Gold schema", _schema_ok))

    def _neural_ok():
        from .core import neural_g2p as _ng
        import os
        m = _ng.default_model()
        if m is None:
            return False, "neural_g2p_v3.b64 bundle missing"
        total_bytes = getattr(m, "total_bytes", None)
        if total_bytes is None:
            total_bytes = os.path.getsize(m.path)
        sz_kb = total_bytes / 1024.0
        n_models = len(getattr(m, "models", [m]))
        return (m.n_params > 0 and m.version in (1, 2, 3)), (
            "NSPC_NT%d models=%d params=%d size=%.1fKB int8=%s backend=%s"
            % (m.version, n_models, m.n_params, sz_kb, m.is_int8, m.backend)
        )
    checks.append(("experimental neural asset loads (optional, not default inference)", _neural_ok))

    # Representative smoke words -> valid phones.
    def _smoke():
        bad = []
        for w in ("विकास", "अक्सर", "वा", "फिल्म", "पक्ष", "तिमी गर",
                  "बसबाट ओर्लेर यहाँ बस", "अमरनाथ", "गुणस्तर"):
            recs = _text.phonemize_text(w)
            for r in recs:
                for tok in r["tokens"]:
                    if not _inv.is_valid_token(tok):
                        bad.append("%s -> %r (invalid token %r)"
                                   % (r["text"], r["tokens"], tok))
        if bad:
            return False, "; ".join(bad[:3])
        return True, "9 representative inputs -> valid canonical phones"
    checks.append(("smoke words valid", _smoke))

    all_ok = True
    print("=" * 60)
    print("NSPC-Kit self-check  (version %s)" % _ver.__version__)
    print("=" * 60)
    for name, fn in checks:
        n, ok, detail = _check(name, fn)
        mark = "PASS" if ok else "FAIL"
        print("  [%s] %s" % (mark, n))
        if detail:
            print("        %s" % detail)
        if not ok:
            all_ok = False
    print("=" * 60)
    print("RESULT: %s" % ("PASS" if all_ok else "FAIL"))
    return all_ok


if __name__ == "__main__":
    sys.exit(0 if run() else 1)

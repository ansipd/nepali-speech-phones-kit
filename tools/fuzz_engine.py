# -*- coding: utf-8 -*-
"""
tools/fuzz_engine.py
====================
Production-hardening fuzz test (2026-09-15 audit, Phase 3).

Bombards the public text pipeline (`normalize_text.tokenize_with_numbers`,
`phonemize_text`) and `rules.segment` with pathological inputs and asserts a
**0 % crash rate** and no hang. Reports the count processed.

Categories:
  * extreme length (10k-100k Devanagari chars)
  * orphaned matras / viramas / anusvara / visarga streams
  * continuous ZWJ / ZWNJ / control-char streams
  * nested brackets + unparseable numbers (numbers.py regexes)
  * mixed-script / replacement-char garbage
"""
import io
import os
import random
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from nspc.core import normalize_text as _nt   # noqa: E402
from nspc.core import text as _text           # noqa: E402
from nspc.core import rules as _rules         # noqa: E402
from nspc.core import inventory as _inv       # noqa: E402
import re as _re
_LATIN = _re.compile(r"[A-Za-z]")

CONS = list("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह")
MATRAS = list("ािीुूृेैोौ")
SIGNS = list("ंँः")
JUNK = ["\u200b", "\u200c", "\u200d", "\ufeff", "\ufffd", "\x00", "\x01",
        "\x1b", "\t", "\n", "\r"]
BRACKETS = list("()[]{}<>«»")
DIGITS = list("०१२३४५६७८९0123456789")


def _inputs():
    rng = random.Random(20260915)
    # 1) extreme length
    yield "क" * 10000
    yield "क्" * 5000
    yield "क" * 50000
    yield "गर्नुहोस्" * 2000
    yield "।".join(["वाक्य"] * 3000)
    # 2) orphaned combining marks
    for _ in range(200):
        yield "".join(rng.choice(MATRAS + SIGNS) for _ in range(rng.randint(1, 40)))
    yield "्" * 2000
    yield "िििीीुूृेैोौ" * 100
    yield "ंँः" * 500
    # 3) ZWJ / ZWNJ / control streams
    for j in JUNK:
        yield j * 2000
    yield "".join(rng.choice(JUNK) for _ in range(3000))
    yield "क\u200cष\u200d" * 800
    # 4) nested brackets + numbers
    yield "(" * 500 + "१/२/३" + ")" * 500
    yield "[{(" * 300 + "1/2/3/4" + ")}]" * 300
    yield "१०-२०-३०-४०-" * 200
    yield "-" * 1000
    yield ".." * 1000 + "/" * 1000 + "," * 1000
    yield "५/०" * 500 + "१/२" * 500
    yield ("(" + "१२३" + ")") * 1000
    # 5) mixed scripts / garbage
    for _ in range(300):
        n = rng.randint(1, 60)
        yield "".join(rng.choice(CONS + MATRAS + SIGNS + JUNK + BRACKETS +
                                 DIGITS + list("abcXYZ ") ) for _ in range(n))
    # hand-crafted nasties
    for s in ["", " ", "\u200c", "्", "ा", "ं", "(", ")", "५/", "/५",
              "१--२", "((१))", "क\u0000ख", "\ud800", "क\u200d\u200c्ा"]:
        yield s


def _evaluate(s):
    """Evaluate exactly the same three public API paths as the serial loop.

    Returns preformatted failure strings so multiprocessing never has to
    pickle arbitrary exception objects. There are no writes or shared state.
    """
    errors = []
    try:
        _nt.tokenize_with_numbers(s)
    except Exception as e:                 # noqa: BLE001
        errors.append(("tokenize", repr(s)[:60], repr(e)[:120]))
    try:
        recs = _text.phonemize_text(s)
        for r in recs:
            # the Latin channel has a documented ASCII letter-fallback;
            # only the Devanagari channel must be inventory-closed.
            if _LATIN.search(r["text"]):
                continue
            if not _inv.validate_sequence(r["tokens"]):
                errors.append(("noncanonical", s, repr(r["tokens"])[:120]))
    except Exception as e:                 # noqa: BLE001
        errors.append(("phonemize", repr(s)[:60], repr(e)[:120]))
    try:
        _rules.segment(s)
    except Exception as e:                 # noqa: BLE001
        errors.append(("segment", repr(s)[:60], repr(e)[:120]))
    return errors


def _evaluate_parallel(cases, workers, fail, timeout):
    """Run all cases in isolated processes, with bounded, owned cleanup."""
    import concurrent.futures as _cf

    pool = _cf.ProcessPoolExecutor(max_workers=workers)
    count = 0

    def stop(force=False):
        if force:
            # These are ONLY the children created by this fuzz invocation,
            # never arbitrary processes matching a name or repository path.
            for process in pool._processes.values():
                if process.is_alive():
                    process.terminate()
        pool.shutdown(wait=True, cancel_futures=force)

    try:
        pending = {pool.submit(_evaluate, s): s for s in cases}
        for future in _cf.as_completed(pending, timeout=timeout or None):
            s = pending[future]
            try:
                errors = future.result()
            except Exception as e:             # noqa: BLE001
                fail("worker", s, e)
                continue
            for kind, s_repr, error_repr in errors:
                fail(kind, s_repr, error_repr, preformatted=True)
            count += 1
    except _cf.TimeoutError as e:
        # A global campaign deadline, not a per-case shortcut. Owned workers
        # are terminated below, so a hang cannot leak into subsequent jobs.
        fail("timeout", "worker pool", e)
    except BaseException:
        stop(force=True)
        raise
    else:
        stop()
    return count


def main(argv=None, cases=None):
    """Run the fuzz campaign. Returns a process exit code: 0 = clean,
    1 = at least one crash/exception/non-canonical output. A positive
    ``--timeout`` arms a wall-clock watchdog (faulthandler) so a HANG aborts
    the process non-zero instead of blocking CI forever."""
    import argparse
    import faulthandler

    ap = argparse.ArgumentParser(
        description="NSPC production-hardening fuzz test (0%% crash gate).")
    ap.add_argument("--timeout", type=float, default=0.0,
                    help="wall-clock budget (seconds); on expiry dump all "
                         "thread stacks and exit non-zero (hang detection).")
    ap.add_argument("--fail-fast", action="store_true",
                    help="abort on the first crash (CI gate mode).")
    ap.add_argument("--workers", type=int, default=1,
                    help="isolated worker processes; 1 preserves the original "
                         "sequential evaluator (default). All cases are run.")
    args = ap.parse_args(argv)
    if args.workers < 1:
        ap.error("--workers must be >= 1")

    if args.timeout > 0 and args.workers == 1:
        faulthandler.dump_traceback_later(args.timeout, exit=True)

    count = 0
    crashes = []
    t0 = time.time()

    def fail(kind, s, e, preformatted=False):
        shown_s = s if preformatted else repr(s)[:60]
        shown_e = e if preformatted else repr(e)[:120]
        crashes.append((kind, shown_s, shown_e))
        if args.fail_fast:
            print("CRASH [%s] %s -> %s" % (kind, shown_s, shown_e))
            print("RESULT: FAIL (fail-fast)")
            if args.timeout > 0 and args.workers == 1:
                faulthandler.cancel_dump_traceback_later()
            sys.exit(1)

    if args.workers > 1:
        count = _evaluate_parallel(cases if cases is not None else _inputs(),
                                   args.workers, fail, args.timeout)
    else:
        for s in cases if cases is not None else _inputs():
            count += 1
            for kind, s_repr, error_repr in _evaluate(s):
                fail(kind, s_repr, error_repr, preformatted=True)

    if args.timeout > 0 and args.workers == 1:
        faulthandler.cancel_dump_traceback_later()
    dt = time.time() - t0
    print("fuzz inputs: %d | elapsed: %.1fs | crashes: %d"
          % (count, dt, len(crashes)))
    for c in crashes[:30]:
        print("  CRASH", c)
    ok = not crashes
    print("RESULT:", "PASS (0%% crash)" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

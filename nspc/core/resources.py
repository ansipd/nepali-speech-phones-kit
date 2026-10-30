# -*- coding: utf-8 -*-
"""
nspc/core/resources.py
======================
Runtime resource location (production-readiness §2).

ALL runtime lexical data ships inside the installable ``nspc`` package under
``nspc/data/`` and is located with ``importlib.resources`` — NOT repository-
relative ``../../data/...`` path assumptions, so a built wheel works from any
working directory after a normal install.

Dev-mode override
-----------------
When running from a repository checkout, the LIVE single-source master in
``data/gold/`` and the generated ``data/lexicon_seed.tsv`` are preferred so the
everyday batch loop's writes are picked up immediately (and so the packaged
copy cannot drift silently). The packaged copy is the fallback for installed
wheels. ``tools/export_runtime_data.py --check`` (and a CI test) verify the two
are byte-identical, so a stale packaged copy fails loudly.

Failure policy
--------------
A required resource that is missing or corrupt must raise clearly — production
MUST NOT silently continue with an empty lexicon.
"""
import os
import sys

try:
    from importlib.resources import files as _pkg_files
except ImportError:  # pragma: no cover - Python <3.9
    from importlib_resources import files as _pkg_files  # type: ignore

_HERE = os.path.dirname(os.path.abspath(__file__))
# nspc/core -> nspc -> repo root
_PKG_ROOT = os.path.dirname(_HERE)
_REPO_ROOT = os.path.dirname(_PKG_ROOT)

# (package-relative path, repo-relative live master path)
_RESOURCES = {
    # verified production lexicon (authoritative exceptions)
    "verified_lexicon.tsv": (
        os.path.join("data", "verified_lexicon.tsv"),
        os.path.join("data", "gold", "verified_lexicon.tsv"),
    ),
    # compact seed (exported from the research xlsx)
    "seed_lexicon.tsv": (
        os.path.join("data", "seed_lexicon.tsv"),
        os.path.join("data", "lexicon_seed.tsv"),
    ),
    # HOST_EVIDENCE set for the relational boundary gate
    "relational_hosts.tsv": (
        os.path.join("data", "relational_hosts.tsv"),
        os.path.join("data", "gold", "relational_hosts.tsv"),
    ),
    # standalone-word vocabulary (derived from the Gold) for the
    # general decomposable compound-join rule (2026-09-11 review)
    "standalone_words.tsv": (
        os.path.join("data", "standalone_words.tsv"),
        os.path.join("nspc", "data", "standalone_words.tsv"),
    ),
    # hand-curated entries whose orthography-only auto-tag would misclassify
    # (2026-09-15, audit 3.4): moved out of lexicon._load_curated into a TSV so
    # they are reviewable in a diff. Same data, loaded at the same point.
    "curated_lexicon.tsv": (
        os.path.join("data", "curated_lexicon.tsv"),
        os.path.join("nspc", "data", "curated_lexicon.tsv"),
    ),
}


# Authoritative pronunciation Gold (repo research artifact; NOT packaged).
# Relocated in-repo 2026-09-14: it previously lived outside the checkout,
# which made the schema/consistency tests unrunnable anywhere but one machine.
_GOLD_REL = os.path.join("data", "gold", "gold.tsv")


def repo_root():
    """Absolute path of the repository checkout, or None if not in a repo."""
    if os.path.exists(os.path.join(_REPO_ROOT, "data", "gold",
                                   "verified_lexicon.tsv")):
        return _REPO_ROOT
    return None


def gold_path():
    """Absolute path to the AUTHORITATIVE pronunciation Gold
    (``data/gold/gold.tsv`` in the checkout).

    The Gold is user-reviewed pronunciation truth: the single source for the
    schema/consistency tests and for tools/generate_schwa_categories.py. It is
    deliberately NOT packaged into the wheel (it is research truth, not runtime
    data), so it resolves against the repository checkout only.

    Raises FileNotFoundError with an actionable message when absent, so a
    missing Gold fails loudly instead of silently passing an empty set.
    """
    p = os.path.join(_REPO_ROOT, _GOLD_REL)
    if not os.path.exists(p):
        raise FileNotFoundError(
            "authoritative Gold not found at %s. The Gold is a repo artifact "
            "(data/gold/gold.tsv) and is not shipped in the wheel; run from a "
            "repository checkout." % p)
    return p


def resource_path(name):
    """Absolute filesystem path for a packaged runtime resource, preferring the
    live repo master when running from a checkout (single-source guarantee)."""
    if name not in _RESOURCES:
        raise KeyError("unknown runtime resource: %r" % name)
    pkg_rel, repo_rel = _RESOURCES[name]

    # 1) Dev-mode override: the live master in the repo checkout.
    repo = repo_root()
    if repo is not None:
        live = os.path.join(repo, repo_rel)
        if os.path.exists(live):
            return live

    # 2) Packaged resource inside the installed nspc package.
    try:
        ref = _pkg_files("nspc").joinpath(pkg_rel)
    except Exception as e:  # pragma: no cover
        raise RuntimeError(
            "cannot locate packaged runtime resource %r via importlib.resources: %s"
            % (name, e))
    path = os.fspath(ref)
    if not os.path.exists(path):
        raise FileNotFoundError(
            "REQUIRED runtime resource %r is missing from the installed package. "
            "Reinstall nspc or run tools/export_runtime_data.py." % name)
    return path


def read_text(name, encoding="utf-8"):
    """Read a packaged resource as text (raises clearly if missing/corrupt)."""
    path = resource_path(name)
    try:
        with open(path, encoding=encoding) as f:
            return f.read()
    except OSError as e:
        raise RuntimeError("cannot read runtime resource %r at %s: %s"
                           % (name, path, e))


def open_text(name, encoding="utf-8"):
    """Open a packaged resource for reading (raises clearly if missing)."""
    path = resource_path(name)
    try:
        return open(path, encoding=encoding)
    except OSError as e:
        raise RuntimeError("cannot open runtime resource %r at %s: %s"
                           % (name, path, e))

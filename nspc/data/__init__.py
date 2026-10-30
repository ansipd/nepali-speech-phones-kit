# -*- coding: utf-8 -*-
"""
nspc/data — packaged runtime lexical resources (production-readiness §2).

These TSV files ship inside the installable wheel and are located at runtime
via importlib.resources (nspc.core.resources). They are generated from the
research/source artifacts by tools/export_runtime_data.py:
  * verified_lexicon.tsv  — authoritative labeled pronunciation exceptions
                            (single source of truth, mirrors data/gold/).
  * seed_lexicon.tsv      — compact seed lexicon (exported from the research
                            xlsx so openpyxl is never needed at runtime).
"""

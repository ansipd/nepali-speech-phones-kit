# Deferred and rejected adoption paths

These boundaries are part of the backport, not optional polish. Updates must not re-enable them implicitly.

## Whole-Swar phonology / G2P replacement

Swar has a different inventory and final-schwa/morphology contract. Its `aa`, `ny`, `n~`, visarga handling and gemination decisions cannot replace NSPC canonical tokens, CLR, U5 or local morphology. Only the scoped normalizer and bounded English examples are adopted.

## CMU + word-frequency backend

Not included. It is unnecessary for the measured fixes and adds a large first-use memory/data surface. The available `ne_wordfreq.tsv.gz` does not have separately established provenance in this review. Runtime probes also showed mixed results, so copying it would be an unvalidated fallback, not an accuracy promotion. CMU-derived examples that were retained are small, explicitly attributed mappings, not a dependency.

## Broad consonant-cluster inference

No global cluster inference is enabled for native words. There is no borrowed class-level rule for Latin-looking/native lookalikes. Only exact `फिडब्याक` and `डेडलाइन` are classified foreign, exercising the pre-existing loan machinery. Attached forms need independent evidence, not suffix propagation by default.

## Neural replacement

Not included. Previous measured tests showed the same outputs without a demonstrated advantage and with a large Python-fallback latency cost. The published neural wheel also omitted model/native assets. This change does not depend on those models.

## Policies that must not drift through donor code

- Canonical inventory, CLR, U5, morphology and lexicon precedence remain unchanged.
- Google/Silver is validation material, not automatic truth.
- Literal Devanagari abbreviations (e.g. कि.मि.) stay literal.
- Fraction and range conventions, decimal formal mode and current negative/sign behavior stay intact.
- A feature being present in Swar does not itself prove correctness or permission for production use.

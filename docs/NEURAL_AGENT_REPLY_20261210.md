# Reply to the neural-G2P agent — 2026-12-10

Short version: **do not re-map क्ष**, the extended dataset has been rebuilt and
corrected, and five engine defects you flagged are now fixed at the source.

## 1. Dataset

| Item | Value |
|---|---|
| Training file | `D:\workspace\data\gold\gold_extended.tsv` |
| Rows | 28,475 data rows (+ header) |
| Authoritative Gold | `D:\workspace\data\gold\gold.tsv` — 3,721 rows |
| Cross-check only | `D:\workspace\data\gold\Google Gold.tsv` (Silver) |
| Lexicon pins | `D:\workspace\nspc\data\verified_lexicon.tsv` — 11,029 rows |
| Format | `word \t phones \t ipa \t word_type \t provenance \t source \t freq` |

Every non-Gold row is regenerated from the live engine and validated:
0 engine-inconsistent rows, 0 invalid tokens, 0 duplicates, and the
`verified` block is byte-identical to `gold.tsv`.

## 2. क्ष — this repo's convention is `ch y`, not `k ch y`

You proposed 378 rows `ch y -> k ch y`. In this project's authoritative Gold:

- क्षेत्र = `ch e t r a`
- अध्यक्ष = `a dh y a ch y a`
- कार्यक्षेत्र = `k a: r y a ch e t r a`
- only क्षा takes `k`: कक्षा = `k a k ch y a:`

Re-mapping would contradict 3,721 Gold rows and 273 pinned rows. If your
trainer expects `k ch y`, convert on export — do not change the source.

## 3. Engine fixes landed today (owner corrections)

| Word | Was | Now |
|---|---|---|
| मेगासफ्ट | `m e g a: s ph T` | `m e g a: s a ph T` |
| राष्ट्रविरुद्ध | `r a: s T r b i r u d dh a` | `r a: s T r a b i r u d dh a` |
| सोमवार | `s o m a b a: r` | `s o m b a: r` (all weekday वार → बार) |
| लर्खराउँदै | `l a r kh r a: u~ d ai` | `l a r kh a r a: u~ d ai` |
| `phonemize_word("१४औँ")` | `au~` | `c au dh a au~` |

Also landed: the `-ेर/-एर` absolutive fix (`सिकेर = s i k e r a`), driven by
855 evidenced verb stems. Bare nouns (`फेर`, `उमेर`, `शमशेर`) and loans
(`सफ्टवेर`) still delete their final schwa.

## 4. What "correct" means in this dataset (read before training)

- **Final inherent /a/**: deleted on dead-final consonants per U5; verbs keep
  the absolutive /a/ (`गरेर = g a r e r a`). Don't "normalize" this away.
- **Schwa**: medial schwa is RETAINED by default (रचना = racana), except the
  narrow evidenced cases (loans, joins, postpositions). `सोमबार` is the one
  weekday that closes (`s o m b a: r`); the others keep the host vowel.
- **Numerals**: use the text pipeline or `phonemize_word` (now fixed). Ordinal
  `१४औँ` is two tokens: `c au dh a` + `au~`.
- **Nasal place is orthographic**: न = `n`, ण = `N`, no assimilation.
- **Spelling variants** in the file are one-grapheme alternations only
  (व/ब, श/स, ि/ी, ु/ू, ं/ँ, ज्ञ/ग्य, क्ष/छ्य) with identical phones.

## 5. Training hygiene

The dataset is built on ~3.7k Gold roots, so **split by root, not by word**.
Otherwise inflected/compound variants of the same root leak across the split.
Suggested held-out: 10 % of roots, all their derivations on the same side.

Each row carries `provenance`; for a stricter curriculum train on
`verified + lexicon + inflection`, and hold `spelling_variant` /
`gold_variant` for augmentation only.

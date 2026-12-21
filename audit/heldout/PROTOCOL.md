# Blind native-verified held-out set — protocol

Status: **frozen 2026-12-05; pre-screen complete (528 OK, 0 open); the 7 escalated items were ruled by the owner and the engine fixed where needed.**

## Why this exists

Two numbers were being quoted and neither is an out-of-sample accuracy:

* **Gold = 100 %** is *in-sample*: every Gold word is pinned into the engine.
* **Unseen ≈ 89 %** is measured against Google Gold (Silver), and Silver
  disagrees with itself. For example Silver reads `सुरक्षा` with the क्ष glide
  (`s u r a k ch y a:`) but `असुरक्षा` without it (`a s u r a k ch a:`), and
  Gold settles the point in favour of the glide. See
  `audit/loop/HIFREQ_REVIEW_20261205.md`.

The 2026-12-05 external review called a native-verified held-out set the single
highest-value missing instrument. This directory is that instrument.

## What is here

| File | Meaning |
| --- | --- |
| `HELDOUT_WORDS.tsv` | 500 high-frequency corpus words that are in **neither Gold nor the governed lexicon**. The rules alone read them. |
| `HELDOUT_WORDS.tsv.engine.tsv` | Engine reading for each word. **Sealed** — do not open while filling `ear_phones`. |
| `HELDOUT_WORDS.tsv.sha256` | Frozen hash of the item column. Guarded by a test. |
| `HELDOUT_AREAS.tsv` | 28 constructed probes for the review's weak areas: dates, phone numbers, abbreviations, code switching, colloquial speech, quantities. |
| `HELDOUT_AREAS.tsv.engine.tsv` | Engine reading for each probe. **Sealed.** |
| `HELDOUT_META.json` | Seed, bands, source hashes, sheet hashes. |

The two sheets are produced deterministically by `tools/build_heldout.py`
(seed `20261205`, frozen frequency baseline). Re-running reproduces the same
hashes.

## Agent pre-screen — the owner only sees suspicious items

Owner directive 2026-12-05: the agent reviews every item first and escalates
only the suspicious ones. `tools/prescreen_heldout.py` does that screen:

* It reads the **sealed** sidecars, compares each engine reading against the
  objective rules (vowel presence, consonant-run length, length, cluster
  spelling) and against Silver, and applies `ADJUDICATED` — a table of items the
  agent has already settled against a Gold family.
* `prescreen=OK` means the agent believes the reading and the owner does
  **not** need to listen to it. The initial screen flagged 7/528; after the
  owner's rulings and the rule fixes the screen is **528/528 OK, 0 suspicious**.
  The short list is `SUSPICIOUS_FOR_OWNER.tsv` (now header-only).
* The sheets gain two columns: `prescreen` and `suggest` (the agent's proposed
  reading). `ear_phones` is filled **only for owner-confirmed rows** — the
  other rows stay blank, so the score cannot be inflated by the agent copying
  its own output.

Current suspicious set: **none.** The owner's 2026-12-05 rulings, including the
re-audit of the `राज` family:
- `खोज` = `kh o j` (isolated noun; contextual imperative still `kh o j a`);
- `युवराज` = `y u b a r a: j` — `युव` is bound but pronounced `yuba`;
- `नवराज` = `n a b a r a: j` — `नव` is `naba` (held-out row 0351);
- `गहतराज` = `g a h a t r a: j` / `पदमराज` = `p a d a m r a: j` — the hosts
  `गहत`/`पदम` genuinely close;
- `कि.मि.`, `वि.सं.`, `रु.`, `डा.`, `प्रा.` stay literal (no expansion).

The 8 owner-confirmed rows (3 words + 5 area probes) are the only
`ear_verdict=OWNER_OK` rows; the other 520 keep `ear_phones` blank (agent
pre-screen passed, not owner-verified).

## How to verify

1. Open `SUSPICIOUS_FOR_OWNER.tsv`. For each row, say the item and either
   accept the `suggest` reading or write your own in `ear_phones` in the
   matching sheet.
2. Optionally spot-check any `prescreen=OK` row; write `ear_phones` only where
   you disagree or want to record your own confirmation.
3. For abbreviations, the decision is a convention: literal (`k i m i`) or
   expanded (`k i l o m i T a r`). State it once; the sheet can be updated
   accordingly.
4. Run the scorer:

   ```
   python tools/score_heldout.py
   python tools/score_heldout.py --sheet audit/heldout/HELDOUT_AREAS.tsv --json
   ```

Scoring is reported over the rows the owner actually filled, so the number is
always an honest owner-verified subset — never an agent self-score. The
pre-screen itself is deterministic and guarded by `tests/test_heldout_protocol.py`.

The scorer calls the **live** engine (not the sidecar) and reports word
accuracy, frequency-weighted word accuracy, area accuracy, and every miss.

## The blindness invariant (non-negotiable)

A `kind=word` item **must never** be added to `data/gold/gold.tsv` or
`nspc/data/verified_lexicon.tsv`. If it is, the set stops being out-of-sample
and the number becomes in-sample again. Two guards enforce this:

* `tools/score_heldout.py` fails (exit 1) and prints `BLINDNESS BROKEN` if any
  held-out word appears in Gold or the lexicon.
* `tools/apply_oov_attemptB.py` refuses to pin a held-out word
  (`heldout-skipped` in its summary), so the autonomous loop cannot silently
  break the set.
* `tests/test_heldout_protocol.py` fails the gate if the frozen sheet or the
  blindness condition drifts.

If a held-out word genuinely must be pinned (e.g. the owner rules on it),
**remove that word from the sheet and re-freeze** with
`python tools/build_heldout.py`, then commit the new hash. Never leave a pinned
word in the sheet.

## Adding full sentences

The review also asked for ~100 verified sentences. The same sheets accept them:
append rows with `kind=sentence` and put the sentence in `item`. A sentence is
not a lexicon word, so the contamination guard does not apply. Generate the
engine sidecar with `python tools/build_heldout.py` or add the row and let the
scorer read the live engine. Do not import news text you do not have the right
to redistribute; author or license the sentences.

## Open questions this set was designed to surface

* **Digit 9 — RESOLVED 2026-12-05.** The owner ruled `नौं → nau`. The
  digit-by-digit/phone path now emits `नौ = n au`, matching Gold, Silver and the
  cardinal table. Probes `A003/A005/A007` are the regression evidence.
* **Date convention.** `२०८२/०५/१९` reads year/month digit-by-digit and the day
  as a quantity. Confirm on `A001–A004`.
* **Abbreviations** (`कि.मि.`, `वि.सं.`, `रु.`) are read literally, not
  expanded. Confirm whether that is the desired TTS behaviour on `A009–A013`.

## Provenance

* Built from `audit/corpus_freq_baseline_20261106.tsv` (tracked, frozen).
* Excludes everything in `data/gold/gold.tsv` and
  `nspc/data/verified_lexicon.tsv` at build time.
* Source hashes are recorded in `HELDOUT_META.json`.

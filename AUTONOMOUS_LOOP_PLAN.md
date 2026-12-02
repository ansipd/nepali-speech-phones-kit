# Autonomous daily-word quality loop — plan

**Date:** 2026-11-19
**Goal:** take the words Nepali speakers actually use every day, run them through the engine, judge every output, and fix what is wrong — rules first, word-list entries second — with a frozen regression gate after every batch.

This is written in plain language. The exact commands are included so the work can be repeated, but you do not need to run any of them.

---

## 1. Where things stand

The engine is finished and usable in `D:\workspace`. Run it with:

```
cd D:\workspace
python -m nspc.cli --text "म नेपालमा बस्छु।"
```

The 2026-11-19 fixes (one English path, real letter-to-sound conversion, no empty/ASCII output, currency, dot dates, honest accuracy tool) are in place and verified: **1,109 tests pass**, **74,404-row snapshot shows 0 corpus and 0 Gold rows changed**, **0 fuzz crashes**, **85.89% unseen words**.

The remaining weak spot is ordinary Nepali words the engine has never seen. The evidence:

| frequency band | words | share of all reading | Gold words | words never verified by a human |
|---|---|---|---|---|
| top 500 | 500 | **42.1%** | 287 | **204** |
| top 1,000 | 1,000 | **53.3%** | 522 | **454** |
| top 5,000 | 5,000 | 79.8% | 1,354 | 3,434 |

Half of all reading is done by the top 1,000 words, and 454 of those have no verified answer. That is the highest-value place to work.

---

## 2. What the project already has (so we reuse it, not rebuild it)

| Need | Already in the project |
|---|---|
| Web corpus | `tools/scrape_corpus.py` — already crawls Onlinekhabar, Setopati and ~70 other Nepali sites with polite delays; writes `audit/corpus_latest.txt` (196,842 words) and `audit/corpus_freq.tsv` (38,275 words / 372,837 tokens) |
| Frequency ranking | `audit/corpus_freq.tsv` (live) and `audit/corpus_freq_baseline_20261106.tsv` (frozen) |
| Daily-use measurement | `tools/measure_daily_accuracy.py` — prints the band table above and can write review samples |
| Common loan words | `data/nepali common loan words.tsv` (1,001 ranked words) |
| Existing backlogs | `audit/oov_pending_batch.tsv` (543 flagged words), `audit/autonomous_vault.tsv` (189), `audit/zt_targets.tsv` (504), `audit/zt_discards.tsv` (192) |
| Add a verified pronunciation | `tools/apply_oov_attemptB.py --targets FILE --batch NAME` — backs up the lexicon, refuses Gold conflicts, skips no-op entries, appends a governed 12-column row |
| Judge accuracy | `tools/measure_gold_accuracy.py` (Gold + rules-only), `tools/benchmark_unseen.py` (8,000 held-out words) |
| Robustness | `tools/fuzz_engine.py` (543 pathological inputs) |
| Governance | `tools/typo_guard.py`, `tools/gate_baseline.py`, `tools/run_gate.py`, `20261112_autonomous_plan_v5.md` (an earlier, similar unattended loop — its A5/A6 items are still open) |

Both target sites were checked today: Onlinekhabar's robots.txt allows all crawling; Setopati's disallows only login/CMS/preview paths. So live fetching is allowed and the project's scraper already does it properly.

**Scraping rules we keep:** article pages only, 1 request per ~3 seconds, cache raw pages locally, never store or republish full articles — only word counts and one short sentence per word for context.

---

## 3. What "daily used words" means here

News text alone over-represents politics, business and sport. So the loop uses **three word sources**:

1. **Top 1,000 news words** by real token count (`audit/corpus_freq.tsv`) — objective and high impact.
2. **Everyday-life list** — I will compile ~800 common words from ordinary speech (family, food, body, home, clothes, transport, time, weather, health, work, money, emotions, common verbs and question words) that news frequency misses.
3. **The 1,001 common loan words** already in `data/nepali common loan words.tsv`.

Words already in Gold (3,684) or the verified lexicon (9,734) are excluded by default — they are already pinned. The old backlogs are reconciled first, because many of those words were fixed by earlier cycles and no longer need work.

---

## 4. The loop, one batch at a time

A batch is **200 new words**. Smaller if the batch produces many fixes. The steps:

**S0 — Freeze the starting point.**
Copy the current engine output snapshot (74,404 rows) as `audit/loop/BATCH_NNN_before.tsv`. Record the four headline numbers: Gold, rules-only, unseen, fuzz.

**S1 — Select and fetch.**
Take the next 200 words by the ranking in section 3. For each, pull one short real sentence from the corpus as context. If a fresh crawl is needed, run `tools/scrape_corpus.py --pages 60 --depth 2 --sec-per-page 3` and keep the existing corpus as a union, never replacing it.

**S2 — Generate the review sheet.**
A small new helper, `tools/judge_batch.py`, writes `audit/loop/BATCH_NNN_review.tsv` with one row per word:

```
word | frequency | sample sentence | engine phones | IPA | resolution source |
Gold row (if any) | outside-list row (if any) | my verdict | correct phones | reason
```

**S3 — I judge every single output.**
Four verdicts only:

- **OK** — matches Gold, or the outside list, or is clearly right to me.
- **WRONG** — I can state the correct pronunciation.
- **DISPUTED** — a real difference that is a known convention (the `…ाए` glide, digit 9, final schwa on verbs). **Left alone**, recorded with the reason.
- **UNSURE** — I genuinely do not know. **Left alone**, flagged in the ledger for you to check by ear later. This never silently becomes a change.

The evidence ladder is: your Gold → the independent outside list → my ear. Where the outside list and my ear differ, the earlier sentence test showed my ear should win for verb-final schwa and the `y` glide; those two are already owner rulings.

**S4a — Mandatory pin check (added 2026-11-19 after Batch 1).**
Before a word may be marked WRONG, run `python tools/check_pins.py WORD`. If any test or audit document pins that word's pronunciation or names an owner ruling, the verdict becomes **DISPUTED** and the engine is not changed. An isolated word can look wrong while its contextual reading is pinned and correct (खोज → khoja alone, khoj in "खोज सकियो"), and an outside-list disagreement can be an explicit owner ruling (विषय keeps its /a/ in every suffixed form). The project's tests and rulings beat both the outside list and my ear.

**S4b — Family consistency check (added 2026-11-19 after Batch 10).**
Before accepting an outside-list disagreement as evidence of an error, check the whole word family in your Gold and in the outside list. If Gold is consistent and the outside list is inconsistent, the outside list is a trend instrument, not truth — keep the engine. This happened with the `-ाउन` verb family: all 23 Gold rows keep the final schwa and a daily-Gold pin does too, while the outside list is split 54/6. Two lexicon entries based on the outside list (जुटाउन, दिलाउन) were removed again.

**S4 — Decide the fix, rules first.**

For each family of wrong words:

1. **Rule first** if three or more words share one clear mechanism (that is the project's existing repetition threshold, K=3) and the rule can be written narrowly. The rule is tried first, then measured.
2. **Lexicon second** for a one-off, a proper noun, a name, or an idiosyncratic reading. Entry added through `tools/apply_oov_attemptB.py`, with the reason, batch name and source in the row.
3. **Nothing** for DISPUTED/UNSURE, or when the fix would break a pinned word.

The schwa system is handled with extra care: separate word-internal from word-final cases, and never a blanket change. This follows `SCHWA_AUDIT_2026-11-19.md`.

**S5 — Add a test for the change.** Every fixed word gets a pin in a new batch test file, in the style of `tests/test_english_and_currency.py`.

**S6 — Ratchet the census.** Adding lexicon rows changes hardcoded expected counts in about 20 test files (9,734 rows / 5,579 loanwords / 38,275 frequency words). These are updated upward only — assertions are never weakened or deleted. One batch = one consistent ratchet.

**S7 — Run the full gate.** pytest, fuzz, snapshot diff, Gold accuracy (both numbers), unseen benchmark, daily band measurement.

**S8 — Accept or roll back.**
Accept only if **all** of these hold:

- Gold stays **3,684/3,684**,
- 0 of the 60,000 frozen corpus rows changed (except the intended words in the batch),
- unseen exact match does not go down (currently 85.89%),
- fuzz still has **0 crashes**,
- no empty readings, no invalid tokens,
- no owner-ruling word changed.

Otherwise restore the pre-batch snapshot and lexicon backup and mark the batch REJECT.

**S9 — Record.** Append one line per word to `audit/daily_judgements.tsv` (word, verdict, correct phones, fix type, rule or lexicon, batch, date) and one summary block to `audit/loop/LEDGER.md`.

---

## 5. State and progress files

| File | Contents |
|---|---|
| `audit/daily_judgements.tsv` | permanent judgement history — every word I judged and why |
| `audit/loop/LEDGER.md` | one section per batch: what was tried, accepted/rejected, numbers before/after |
| `audit/loop/BATCH_NNN_review.tsv` | the full review sheet for that batch |
| `audit/loop/BATCH_NNN_before.tsv` / `_after.tsv` | frozen output snapshots for the regression diff |
| `tools/judge_batch.py` | new: generates the review sheet |
| `tools/run_batch_regression.py` | new: runs the whole gate in one command and writes a pass/fail report |
| `tools/snapshot_outputs.py` | new: copy of the existing temp snapshot script, so the gate is reproducible inside the repo |

The earlier backlogs (`oov_pending_batch.tsv`, `autonomous_vault.tsv`, `zt_targets.tsv`) are read at the start and reconciled, not silently overwritten.

---

## 6. What I must not touch

Owner rulings and pinned behaviour stay frozen: anusvara, क्ष, the `…ाए` glide, number ranges, text-mode minus, mobile `नौं`, dash dates, clock times, `Dr.`/`Mr.`, ₹ and `रु.`, and the schwa exceptions already in Gold/tests.

Also forbidden: editing `data/gold/gold.tsv`, weakening an accuracy floor, adding an ASCII/empty fallback, or "fixing" a word by suppressing its output.

---

## 7. Cadence and reporting

Batches run back-to-back without asking for approval, as you requested. After each batch I give you a short report:

> Batch 7 — 200 words judged: 174 OK, 14 WRONG (8 rule fixes, 6 lexicon entries), 8 UNSURE, 4 DISPUTED. Gold 100% → 100%; unseen 85.89% → 85.90%; fuzz 0 crashes. Accepted.

If a batch is rejected, the report says why and shows the restored state. The UNSURE list is the only thing I will ever ask you to check by ear — everything else I handle.

**Realistic expectation:** the top 1,000 band has 454 unverified words, so about three batches cover the highest-impact 600 words. Words beyond that are lower value, and the rate of genuine errors should fall each batch as the rules and lexicon improve.

---

## 8. Suggested first step

Start with **Batch 1: the 200 most frequent words that are not in Gold or the lexicon**, plus the 100 most common everyday-life words I compile. That directly targets the 42% of reading done by the top 500 words. I will judge all 300 outputs, try rules for repeated families, add lexicon entries for one-offs, run the full gate, and report — then continue to the next batch.

---

## Progress record — 2026-11-19

Seven batches have been run (1,400 words judged). Full detail in `audit/loop/LEDGER.md`; every verdict in `audit/daily_judgements.tsv`.

| batch | words | OK | DISPUTED | UNSURE | WRONG | engine changes |
|---|---|---|---|---|---|---|
| 001 | 200 | 188 | 9 | 3 | 0 (2 initially) | none — both rejected by tests |
| 002 | 109 | 109 | 0 | 0 | 0 | none |
| 003 | 200 | 197 | 2 | 1 | 0 | none |
| 004 | 200 | 196 | 1 | 1 | 2 | जीवनी, अजय |
| 005 | 200 | 199 | 1 | 0 | 0 | none |
| 006 | 200 | 197 | 1 | 1 | 1 | बोनस |
| 007 | 200 | 199 | 1 | 0 | 0 (1 initially) | none — Gold conflict guard |
| 008 | 200 | 198 | 2 | 0 | 0 (1 initially, reverted) | none — `-ाउन` family evidence |
| 009 | 200 | 195 | 3 | 2 | 0 (1 initially, reverted) | none — same family |
| 010 | 200 | 196 | 2 | 2 | 0 | none |
| 011 | 200 | 198 | 1 | 1 | 0 | none |
| 012 | 200 | 197 | 1 | 1 | 1 | खतिवडा |
| 013 | 200 | 197 | 2 | 0 | 1 | ब्राउन |

### Owner review — 2026-11-19

Following the owner's explicit rulings: अजय override REMOVED (ajaya restored), जीवनी → jiwani, जिवनी → jiwani, जिवन → jiwan, खतिवडा confirmed khatiwaḍā, and the UNSURE words were ruled (see `audit/loop/LEDGER.md`). जीवन remains a Gold row with `j i b a n` — overriding it would break the 100% Gold floor, so this one conflict is pending an owner decision.

| batch | words | OK | DISPUTED | UNSURE | WRONG | engine change |
|---|---|---|---|---|---|---|
| 014 | 200 | 199 | 0 | 0 | 1 | लिङ्देन → linden |
| 015 | 200 | 199 | 1 | 0 | 0 | none |
| 016 | 200 | 198 | 1 | 1 | 0 | none |
| 017 | 200 | 198 | 1 | 0 | 1 | गोल्डेन → golden |
| 018 | 200 | 198 | 1 | 1 | 0 | none |
| 019 | 200 | 197 | 3 | 0 | 0 | none |
| 020 | 200 | 198 | 2 | 0 | 0 | none |
| 021 | 200 | 196 | 3 | 1 | 0 | none |
| 022 | 200 | 197 | 1 | 1 | 1 | वटै → waṭai |

### Owner review 2 — 2026-11-19

- लिङ्देन verified already correct (`l i ng d e n`); the earlier "linden" in a report was only a romanisation slip.
- Gold row 344 जीवन amended `j i b a n` → `j i w a n` (owner-directed, row-count neutral); governed override added; the two "Gold is frozen" guards now allow exactly that one row.
- UNSURE rulings: बिर्सनुभयो → birsanubhayo, आवाजको → āwājko; परिचयपत्र and कांस्य verified already correct.
- `-वटा`: a narrow schwa rule keeps `w a T a:` in all 14 compounds (the only rule change this round).
- `वडा`: 11 governed rows give `waḍā` across the compounds; वडापत्र left as baḍāpatra per the owner's "may be an exception" note.

**Gate (latest):** `BATCH_OWNER2_gate.txt` — **ACCEPT**: 1,129 tests pass, Gold 3,684/3,684, rules-only 92.7%, unseen **85.94%** on the frozen sample, 0 fuzz crashes, 0 empty/invalid readings, all 39 corpus/Gold changes are the documented owner-ruled ones.

**Current engine state:** 9,763 governed lexicon rows (up from 9,734). Confusions/UNSURE items remain pending per the owner's instruction.

**Process hardening added after Batch 1:**
1. `tools/check_pins.py WORD` is mandatory before a WRONG verdict (step S4a) — it caught the खोज generic-root pin and the विषय owner ruling.
2. `tools/apply_oov_attemptB.py` refuses any Gold row — it caught भट्टराई in Batch 7.
3. The gate allows a listed set of intended corpus changes (`BATCH_NNN_allowed.tsv`) — suffixed forms built on corrected stems.
4. The unseen benchmark can score a frozen 8,000-word sample (`--words audit/loop/BASE_unseen.tsv`) so the number stays comparable when a fix moves a word into the lexicon.
5. The gate reads pytest's summary line instead of scanning for the word "error" anywhere in output.

**Engine state at Batch 10 (superseded):** 9,737 rows, three corrections. See the table above and `audit/loop/LEDGER.md` for the current state after Batch 13.

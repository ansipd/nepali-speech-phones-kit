# -*- coding: utf-8 -*-
"""SINGLE SOURCE OF TRUTH for the local CI gate baselines.

2026-10-04. The three resolvers (`auto_resolve_loans`, `auto_resolve_tatsama`,
`oov_auto_resolve`) each carried a PRIVATE copy of `EXPECTED_GOLD` /
`EXPECTED_L3`. When the W6 change legitimately moved L3
`68bb22da…` -> `3aba0c58…`, only `auto_resolve_loans` was updated; the other two
were left at the much older `ed45a291…`. Their gate therefore failed BY
CONSTRUCTION (`l3 = (sha == EXPECTED_L3)`), and the `Fatal Rollback` branch
silently discarded **every tatsama and OOV ingest for two full night cycles**
(2026-10-04 01:27 and 05:51) before the loop's two-consecutive-failures rule
stopped it.

This is the "duplicated predicate list drifts" failure mode. The values now live
HERE ONLY — do not re-inline them into a tool. Import:

    from tools.gate_baseline import EXPECTED_GOLD, EXPECTED_L3

`tests/test_gate_baseline_single_source.py` is a STRUCTURAL guard: it asserts the
source of each resolver imports from here and no longer inlines the literals, so
a re-inline is caught even though it would change no behaviour.
"""

# Prime Directive: the engine must stay 100 % accurate on Gold, or roll back.
# Gold is EVIDENCE — never rewrite Gold to match the engine.
#
# History (the count is a MECHANICAL consequence of the Gold row count; the
# substantive invariant is `engine_ok == gold_rows`, i.e. 100 %):
#   3566  -> 3671   (owner directive 2026-10-05: "we will first extend gold and
#                    review remaining items later" — append 105 coverage rows,
#                    ids 3568..3672, from audit/gold_extension_proposed_rows.tsv.
#                    Independently re-verified: audit/verify_gold_extension_20261005.py
#                    -> PASS 105/105. Engine agreement 3671/3671.)
#   3671  -> 3684   (owner review batch 2026-10-11 — the native-ear rulings on the
#                    12-item owner queue, audit/owner_review_queue_20261006.md.
#                    TWO in-place Gold corrections, both owner-ruled by ear:
#                      130 एकाएक   e k a: e k   -> e k a: y e k   (item 2, R7.5 glide)
#                      429 थिएटर   th i e T a r -> th i y e T a r (item 5)
#                    ONE contaminated auto-derived row repaired:
#                      3654 पीडीएनएको  was generated FROM the defective engine and
#                           read p i D i y e n a y e k o; it now reads
#                           p i D i e n e k o, i.e. its own letters, per item 7.
#                    PLUS 13 append-only coverage rows, ids 3673..3685 (item 3,
#                    the §6 "0-slot schwa_labels" rows; col5 left empty as the
#                    owner accepted. The 14th candidate, ५०००ई, was ruled CORRUPT
#                    and dropped.) 8 of the 13 are numeral/ordinal rows whose
#                    reading is realised by the number module, not by
#                    `lx.process`, so they are deliberately EMPTY in the L3
#                    snapshot — see the ac364d50 delta note below.
#                    Engine agreement 3684/3684.)
#   3684  -> 3684   (2026-11-06: OWNER GOLD AMENDMENT, row-count NEUTRAL. The
#                    owner ruled by ear that रहन is a verb retaining its final
#                    schwa, and explicitly chose option A in
#                    D:\nspc_output\20261106_owner_rulings.md: amend Gold 2743
#                    IN PLACE (`r a h a n` -> `r a h a n a`, ipa and
#                    schwa_labels likewise) and add रहन to the curated
#                    normalize._VERB_FINAL_LIVE_WORDS class {हुन, लिन, रहन}.
#                    The engine AGREED with the old Gold, so this is an owner
#                    evidence correction, NOT Gold rewritten to match the
#                    engine. No rows appended => count unchanged; the 3684
#                    literals duplicated in the two tests below were RE-CHECKED
#                    and deliberately left alone. L3 did move — see delta.)
# The 2026-10-05 extension is ADDITIVE (append-only). No existing row's reading
# was altered by it; the one in-place Gold correction of that day
# (परराष्ट्रमन्त्री, row 2329, owner ruling) is row-count neutral.
#   3684  -> 3689   (2026-12-05: the partial sibling-branch adoption added 5
#                    owner-approved Gold rows, ids 3686..3690: बिजनेस,
#                    ब्रेनवास, वारेन, गृहकार्य, व्यवसायिक. Append-only; engine
#                    agreement 3689/3689. L3 moved because the snapshot is
#                    per Gold word in 3 eval modes (+5 x 3 rows); see delta.)
#   3689  -> 3695   (2026-12-06: gold_owner_20261206 promoted six owner-ruled
#                    words from the governed lexicon into Gold: तर्ज, बाइकर्ज,
#                    मेघाहर्ज, भोल्ज, वाल्ट्ज and the canonical spelling
#                    गद्दीनशीन. Append-only; engine agreement 3695/3695 in all
#                    three eval modes. L3 +6 x 3 rows.)
#   3695  -> 3711   (2026-12-09: gold_admit_20261209 promoted sixteen readings
#                    that already had TWO independent sources and were pinned
#                    in the governed lexicon: the 12 round-094811 fixes, the
#                    3 round-074140 two-source fixes and the owner-ruled
#                    पाखेर = पाकेर. Append-only; engine agreement 3711/3711 in
#                    all three eval modes. L3 +16 x 3 = +48 snapshot rows.)
EXPECTED_GOLD = 3721

# L3 = sha256 of `tools/segment_snapshot.py` (default tag SNAP).
#
# History (each supersedes the one before; the delta is enumerated at the
# re-baseline site in `tools/auto_resolve_loans.py`, which is where the
# enumeration comments live):
#   074828bb… -> ed45a291…   (owner IPA review, 2026-09-30)
#   ed45a291… -> 680ad0ce…   (R3 schwa inheritance)
#   680ad0ce… -> 68bb22da…   (R3 guard removal / one-way-mandate)
#   68bb22da… -> 3aba0c58…   (2026-10-03, W6 GDJ / F-1)
#   3aba0c58… -> 2d56f369…   (2026-10-05, owner-directed Gold extension +
#                             the परराष्ट्रमन्त्री Gold correction)
#   2d56f369… -> 5971b0dc…   (2026-10-05, letter-acronym fix: ओसीए/आईपीएल/एनटिए
#                             read letter-by-letter, incl. behind a case suffix)
#   5971b0dc… -> c5a972b0…   (2026-10-06, owner ruling: नभए DOES take the R7.5
#                             glide — the `hiatus_no_glide` pin was wrong)
#
# 3aba0c58 delta = EXACTLY 2 rows, both NO_GOLD_DERIVED, both the intended W6
# host-schwa drop:
#     ज्ञाननिर्माणमुखी  g y a: n a n i r m a: N m u kh i -> g y a: n n i r m a: N m u kh i
#     स्वरवर्णमध्ये    s w a r a b a r N a m a dh y e   -> s w a r b a r N a m a dh y e
#
# 2d56f369 delta = PROVEN by audit/verify_l3_delta_20261005.py (two separate
# processes; the engine memoises onto function objects):
#   rows 10698 -> 11013  (+315 = 105 new Gold words x 3 eval modes)
#   added   315   removed 0
#   CHANGED   3   -- ALL of them परराष्ट्रमन्त्री (the one word pinned that day),
#                    in all three eval modes:
#       p a r r a: s T r a m a n t r i  ->  p a r a r a: s T r a m a n t r i
#   Zero collateral: no other Gold word's output moved in any mode.
#
# 5971b0dc delta = PROVEN by the same two-process harness
# (audit/verify_l3_delta_20261005.py; the 2d56f369 snapshot is preserved as
# audit/l3_baseline_2d56f369.txt):
#   rows 11013 -> 11013  (unchanged; no Gold rows added or removed)
#   added 0   removed 0
#   CHANGED   2   -- both एनटिए (Gold 137), in the two modes where the rule
#                    path (not the lexicon pin) decides:
#       NORMAL              e n T i e        (already correct via the pin)
#       NO_GOLD_DERIVED     e n a T i y e -> e n T i e
#       RULE_GENERALIZATION e n a T i y e -> e n T i e
#   The word now reads letter-by-letter on the RULE path, i.e. the acronym fix
#   makes the engine agree with its own Gold/lexicon instead of relying on a
#   GOLD_DERIVED pin. Zero collateral: no other Gold word moved in any mode.
#   (The two परराष्ट्र outlier rows corrected the same day are not Gold words,
#    so they cannot appear in this snapshot.)
#
# c5a972b0 delta = PROVEN by the same two-process harness (the 5971b0dc snapshot
# is preserved as audit/l3_baseline_5971b0dc.txt):
#   rows 11013 -> 11013  (unchanged)
#   added 0   removed 0
#   CHANGED   2   -- both नभए (Gold 3301), owner ruling 2026-10-06:
#       NORMAL                 n a bh a e -> n a bh a y e
#       RULE_GENERALIZATION    n a bh a e -> n a bh a y e
#   (NO_GOLD_DERIVED was already n a bh a y e: GOLD_DERIVED rows are disabled
#    in that mode, so the rule path already produced the correct glide.)
#   नभए's lexicon row was `hiatus_no_glide` + GOLD_DERIVED; the owner ruled the
#   glide correct, so the row now echoes the rule. Zero collateral.
#
# ac364d50 delta = PROVEN by audit/verify_l3_delta_20261011.py (the c5a972b0
# snapshot is preserved as audit/l3_new.txt; the new one as
# audit/segment_snapshot_SNAP.txt, byte-identical to the two independent runs
# audit/_l3_run1_20261011.txt and _l3_run2_20261011.txt):
#   rows 11013 -> 11052  (+39 = 13 new Gold words x 3 eval modes)
#   added   39   removed 0
#   CHANGED   9   -- every one traced to a named owner ruling:
#     एकाएक      NORMAL, RULE_GENERALIZATION
#                  e k a: e k -> e k a: y e k            (item 2)
#     थिएटर      NORMAL, RULE_GENERALIZATION
#                  th i e T a r -> th i y e T a r        (item 5)
#     पीडीएनएको   all 3 modes
#                  p i D i y e n a y e k o -> p i D i e n e k o  (item 7; the row
#                  was auto-derived FROM the defective engine, so it moved in
#                  NORMAL too — it is now letter-by-letter like its own Gold)
#     एनआरएन      NO_GOLD_DERIVED only
#                  e n a: r a y e n a -> e n a: r e n    (item 7; Gold 136)
#     एसएसपी      NO_GOLD_DERIVED only
#                  e s a y e s p i -> e s e s p i        (item 7; Gold 1812)
#   The last two were caught BY the harness, not predicted by it. Same shape as
#   the 2026-10-05 एनटिए delta: NO_GOLD_DERIVED disables the GOLD_DERIVED pin,
#   so the RULE path decides — and the rule path was defective until the item-7
#   letter-acronym fix. NORMAL was already correct via the pin, hence a
#   single-mode delta. Both now agree with their own Gold rows in all 3 modes.
#   Zero collateral beyond the above: no other Gold word moved in any mode.
#   (8 of the 39 added rows are EMPTY by design — numeral/ordinal rows whose
#    reading comes from the number module, which `lx.process` does not model.)
# 5e8d8dcc delta = PROVEN by TWO INDEPENDENT FRESH PROCESSES
# (Temp/nspc_l3_capture_20261106.py -> l3_before_amend.json and
#  l3_after_amend.json, row-by-row diff in nspc_amend_diff_20261106.py):
#   rows 11052 -> 11052  (unchanged)
#   added 0   removed 0
#   CHANGED   3   -- ALL of them रहन, in all three eval modes:
#       NORMAL / NO_GOLD_DERIVED / RULE_GENERALIZATION
#                    r a h a n  ->  r a h a n a
#   Zero collateral: no other Gold word moved in any mode. There is no
#   lexicon row for रहन, so no ECHO pin could mask the rule path.
#
#   Full-corpus PRODUCTION-path diff (phonemize_text, 201,347 words, two fresh
#   processes): 5 rows moved, EVERY one classified against the named ruling:
#       रहन      r a h a n          -> r a h a n a            (Gold 2743)
#       रहनका    r a h a n k a:     -> r a h a n a k a:
#       रहनबाट   r a h a n b a: T a -> r a h a n a b a: T a
#       रहनमा    r a h a n m a:     -> r a h a n a m a:
#       रहनमै    r a h a n m ai     -> r a h a n a m ai
#   The last four are R7 / F-1 host-liveness propagation: joins re-derive the
#   host from its STANDALONE reading. Verified identical to the behaviour of
#   the two pre-existing curated members हुनमा / लिनमा. Related verb forms
#   (रहनु, रहने, रहन्छ, गरिरहनु), the noun compound रहनसहन and every
#   Gold-verified DELETE neighbour (सुन/गुन/धुन/जुन/दिन/पान) are UNCHANGED.
#   0 lexicon rows changed, 0 unexplained rows.
#   See D:\nspc_output\20261106_gold_amendment.md.
# 454373ae delta = PROVEN by TWO INDEPENDENT FRESH PROCESSES (tags MERGE1 /
# MERGE2, byte-identical, rows 11052 -> 11067). The delta vs the stale Nov-6
# 5e8d8dcc baseline is EXACTLY:
#   added 15  = the 5 owner-approved Gold rows (ids 3686..3690) x 3 eval modes.
#   removed 0
#   CHANGED 39, every one named:
#     30 = क्षा glide already accepted by the 2026-12-05 क्ष scope ruling
#          (कक्षा/कक्षाकोठा/कक्षाकोठाबाहिर/कक्षागत/परीक्षा/प्रतीक्षा/रक्षा/
#           शिक्षामन्त्री/समीक्षा/सुरक्षा x 3 modes: `ch a:` -> `ch y a:`).
#           These were never folded into the Nov-6 snapshot.
#      2 = जन open-head (V1_JAN, accepted): जनसंख्या/जनसङ्ख्या, NO_GOLD_DERIVED
#          `j a n s...` -> `j a n a s...`.
#      1 = वर्षअघि vowel-join guard (V1_AGHI, accepted), NO_GOLD_DERIVED
#          `b a r s a gh i` -> `b a r s a a gh i`.
#      6 = THIS MERGE's `-िक` tatsama suffix: अद्यावधिक, मानसिक, मानसिकता,
#          व्यवहारिक, व्यावसायिक, व्यावहारिक (NO_GOLD_DERIVED only). Gold AND
#          Silver AND the sibling repo all give the NEW reading, e.g.
#          मानसिक = m a: n a s i k, व्यवहारिक = b y a b a h a: r i k.
#   Zero collateral: no other Gold word moved in any mode. Gold stays 100 %.
EXPECTED_L3 = "decf8291641c6f9bd55e48bfe8e9ba2051d62c3fe0417bb3c24e6dca214255c8"

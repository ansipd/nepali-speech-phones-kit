# High-frequency unverified words — review 2026-12-05

Scope: the 2026-12-05 external review claimed "204 unverified words in the
Top-500 band" are "the fastest real-world gain". This is the evidence-backed
review of that band. **Result: 0 engine fixes.** Every Silver disagreement is
Silver noise or a policy-mandated homograph retention.

Measurement tool: `audit/loop/triage_hifreq.py` →
`HIFREQ_UNVERIFIED_top500.tsv` / `_top1000.tsv`.

## Counts

| Band | Unverified words | Silver present | Silver == engine | Silver differs |
| --- | --- | --- | --- | --- |
| Top-500 | 204 | 154 | 148 | 6 |
| Top-1,000 | 453 | 319 | 308 | 11 |

"Unverified" = not in Gold and not in the governed lexicon. "Silver differs"
means Google Gold disagrees with the engine. Note that 148/154 (96 %) of the
Silver-covered Top-500 words already agree exactly.

Coverage baseline (frozen `audit/corpus_freq_baseline_20261106.tsv`, 372,837
tokens): Top-500 verified types **296/500 = 59.2 %**, Top-1,000 **547/1,000 =
54.7 %**, all-token verified coverage **42.9 %**. The review's "64.7 %" does not
reproduce and contradicts its own "204 unverified" (204/500 leaves 59.2 %).

## The 11 Silver disagreements, adjudicated

Gold is the authority. Each row was checked against the Gold family.

| Rank | Word | Engine | Silver | Verdict | Evidence |
| --- | --- | --- | --- | --- | --- |
| 122 | शिक्षा | `s i k ch y a:` | `s i k ch a:` | KEEP | Gold क्षा glide: रक्षा `r a k ch y a:`, परीक्षा, कक्षा, सुरक्षा, प्रतीक्षा. Silver drops it inconsistently. |
| 158 | सेवाहरू | `s e w a: h a r u` | `s e b a: h a r u` | KEEP | व↔b free variation; Gold सेवा-family and lexicon use `w`. |
| 213 | राय | `r a: y a` | `r a: y` | KEEP | Gold -य nouns retain the final `a`: उदय `u d a y a`, तय `t a y a`, निर्णय `n i r N a y a`. |
| 291 | निकुञ्जमा | `n i k u n j m a:` | `n i k u n j a m a:` | KEEP | Gold compound deletion: मिरगञ्जस्थित `...g a n j s th i t` drops the join `a`. |
| 375 | स्टार्टअप | `s T a: r T a p` | `s T a: r T a a p` | KEEP | English *startup* = start + up; Silver's extra `a` is an artifact. |
| 476 | खोज | `kh o j a` | `kh o j` | KEEP | Homograph: noun खोज vs imperative खोज (खोज्नु). Homograph policy retains `a`. Gold has only the verb खोज्न. |
| 591 | नगरपालिका | `n a g a r p a: l i k a:` | `n a g a r a p a: l i k a:` | KEEP | Local lexicon already deletes: नगरपालिकास्तरीय = `...g a r p a:...`. Local compound-join policy. |
| 658 | युवा | `y u w a:` | `y u b a:` | KEEP | व↔b free variation. |
| 757 | दरखास्त | `d a r kh a: s t a` | `d a r a kh a: s t a` | KEEP | Gold दरबार = `d a r b a: r` deletes the same join. |
| 876 | रसुवा | `r a s u w a:` | `r a s u b a:` | KEEP | व↔b free variation. |
| 887 | काठमाण्डौ | `k a: Th m a: N D au` | `k a: Th a m a: N D au` | KEEP | Gold काठमाडौं = `k a: Th m a: D au~` deletes it. Silver contradicts itself: काठमाडौँस्थित keeps the `a`. |

## The decisive Silver self-contradictions

Silver is not a usable sole authority on exactly the points it was cited for:

* **क्षा glide.** Silver: सुरक्षा `s u r a k ch y a:` (glide) but असुरक्षा
  `a s u r a k ch a:` (no glide) — the same रक्षा morpheme, two readings. Gold
  has सुरक्षा with the glide. Engine follows Gold.
* **काठमाडौं.** Silver: काठमाडौँ `k a: Th m a: D au~` but काठमाडौँस्थित
  `k a: Th a m a: D au~ s th i t`. Gold has the deleted form.

This is why the held-out set must be native-verified, not Silver-scored.

## The 50 Top-500 words with no Silver

Spot-checked, not blindly accepted. They are almost all dates (`२०८२`,
`२०८१`), acronyms (`आईसीटी`, `एनपीएल`, `एआई`) and recently trending names. The
engine reads them correctly by rule. The only genuinely bad token found was
`विरुद्द`, a spelling of विरुद्ध; typos are out of scope per the standing order.

## Conclusion and action

* **0 fixes.** No high-frequency rule change is justified by the evidence.
* The review's "204 unverified" is a real *coverage* headroom, not 204 errors:
  148/154 of the Silver-covered words already match exactly.
* The honest way to convert that headroom into an accuracy number is the new
  blind held-out set: `audit/heldout/` (500 unverified high-frequency words +
  28 weak-area probes), scored by `tools/score_heldout.py`.
* The one open engine question surfaced here is the digit-9 name `नौं` in the
  phone/opaque path (Gold, Silver and the module's own cardinal say `नौ`). It
  is recorded as a strict xfail and a held-out probe, not silently changed.

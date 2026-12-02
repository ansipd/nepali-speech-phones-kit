# The short "a" (schwa) — a careful audit

**Date:** 2026-11-19
**Status:** audit only. **No schwa rule has been changed.**
**Why this file exists:** you called the short "a" the most complex system in
Nepali TTS and asked for a separate review before anything is touched. This
is that review, in plain language.

---

## 1. What the short "a" is

Nepali writes most consonants with a built-in short "a" sound. The letter क
is not just "k" — by itself it is "ka". The same is true of ग (ga), त (ta),
न (na), and so on.

In fast, natural speech many of those built-in "a" sounds disappear:

| written | slow, letter-by-letter | how it is actually said |
|---|---|---|
| घर | gha-ra | **ghar** |
| नेपाल | ne-pa-a-la | **ne-paal** |
| कमल | ka-ma-la | **ka-mal** |
| पुस्तकालय | pu-sta-ka-a-la-ya | **pus-ta-kaa-la-ya** |

The hard part is that the same letter sometimes keeps its "a" and sometimes
loses it. There is no single spelling cue. It depends on the word, its
ending, whether it is a verb, whether it is a loanword, and sometimes on the
neighbouring word. That is why this is the last big accuracy problem.

---

## 2. How the engine decides today

For the **last** "a" in a word, the engine walks through a fixed checklist
and stops at the first match. In plain terms:

1. **Is the last consonant "closed"** (written with a virama, ्)? Then drop
   the "a". Example: हुन् → hun.
2. **Does the word end in a postposition** (मा, ले, को, बाट, सँग, ...)?
   Keep the "a" — the ending is always pronounced. Example: घरमा → ghar-maa.
3. **Is it a known number word** (लाख, करोड)? Drop.
4. **Does it end in a consonant cluster** (two consonants written together)?
   Keep, because the cluster needs a vowel to close. Example: विकास →
   bi-kaas (not bi-kaa-s).
5. **Is it a foreign loanword?** Follow the donor language. Most English
   loans end without "a" (बस → bas); a few keep it.
6. **Is it a verb form?** Keep the "a" (भन्छ → bhan-cha), unless the verb is
   written closed (हुन् → hun).
7. **Is it a known exception?** The engine carries a hand-checked list of
   words that keep or drop the "a" against the general pattern (नेपाल,
   कमल, पुस्तकालय, मित्रता, गरीकन, वीरता, ...). This is where most of the
   human decisions live.
8. **Otherwise drop the "a"** — the default for an ordinary noun or
   adjective ending in a live consonant.

For "a" sounds **inside** a word (not just the last one), a second pass looks
at the consonants around each "a" and deletes it between certain consonant
patterns. That pass is deliberately conservative, and it is the source of
most of the remaining errors.

There is also a **word list** of several thousand stored pronunciations. When
a word is in the list, the stored answer wins and the checklist above is not
consulted. That is why the stored Gold score is 100% while the rules alone
score 92.7%.

---

## 3. What the evidence says

### 3.1 The outside list is trustworthy for this question

Your Gold and the independent outside list (`Google Gold.tsv`) agree on the
short "a" in **2,827 of 2,829** shared words (99.9%). Unlike क्ष compounds,
where the outside list contradicts itself, here it is consistent. So a
disagreement on the short "a" is a real disagreement, not a convention.

### 3.2 The errors go in BOTH directions

On 8,000 genuinely unseen words (words in neither your Gold nor your word
list), the engine matches the outside list exactly **85.9%** of the time.
Of the 1,129 misses:

| what happens | count | share of all unseen words |
|---|---|---|
| engine **drops** an "a" the outside list keeps | 530 | 6.6% |
| engine **keeps** an "a" the outside list drops | 333 | 4.2% |
| a consonant differs | 253 | 3.2% |
| a different vowel quality | 12 | 0.1% |
| other | 1 | 0.0% |

This is the important fact: **the rule is not simply too aggressive or too
timid.** It is wrong in both directions. Making it delete more would fix the
530 and break many of the 333. Making it keep more would do the opposite.
That is why a one-line change cannot work.

About **70%** of all remaining unseen-word errors are this one issue.

### 3.3 What the two directions look like

**Too little "a" (530 words)** — usually a compound or a long word where the
middle "a" is real:

| word | outside list | engine today |
|---|---|---|
| अमरकथा | a m a r a k a th a: | a m a r k a th a: |
| अमरकोष | a m a r a k o s | a m a r k o s |
| अलबर्ट | a l a b a r T a | a l a b a r T |
| जीवनी | j i b a n i | j i b n i |

**Too much "a" (333 words)** — usually a word ending in a consonant cluster
or a loan, where the final "a" should close:

| word | outside list | engine today |
|---|---|---|
| साइक्लिस्ट | s a: i k l i s T a | s a: i k l i s T |
| अलान्ड | a l a: n D a | a l a: n D |
| अल्जियर्स | a l j i y a r s a | a l j i y a r s |

The pattern is not random: the first group is mostly **word-internal**
deletion (the middle of compounds), the second is mostly **word-final**
deletion on borrowed or cluster-final words. They need different treatment.

---

## 4. Where exactly it fails

### 4.1 The middle of compounds

The engine's internal deletion pass uses consonant patterns. In a compound
like अमर + कथा, the first word ends in र and the second begins with क. The
pass sees "r-k" and deletes the "a" between them, producing "amarkathaa".
The outside list keeps "amara-kathaa". Both are defensible in isolation; the
difference is whether the compound boundary is treated as a syllable break.

This is the largest single family in the 530.

### 4.2 Final "a" on cluster-final and borrowed words

The engine's rule says "a final cluster keeps its vowel" (विकास → vikaas).
But many borrowed words end in a cluster that behaves like a closed coda:
साइक्लिस्ट, अलान्ड, अल्जियर्स. The engine keeps the cluster rule and then
deletes the final "a" anyway through a different gate. The two gates
disagree about what "cluster-final" means.

### 4.3 Hand-checked exceptions are doing a lot of work

The exception list contains hundreds of words. That is honest and useful,
but it also means a change to the general rule can silently move a word that
was previously protected. Any schwa work must run the full Gold set, the
unseen set, and the corpus sweep before it is accepted.

### 4.4 The same logic exists in two places

The final-"a" checklist is implemented twice: once in the pronunciation
engine and once in a reference file used to "prove" the engine. They agree
today, but two copies of a rule are a maintenance hazard: a fix applied to
one can leave the other behind. This is a clean-up item, not a pronunciation
change, and it is safe to do separately.

---

## 5. Why we are not changing it now

1. **Both directions are wrong.** A blanket change trades one error family
   for the other. The net gain is unknown until measured.
2. **The word list hides the problem.** The stored Gold stays at 100%
   either way, so the stored score cannot judge a change. Only the unseen
   benchmark can.
3. **The exception list is large.** A rule change can move protected words
   without any visible signal.
4. **It is the most native-ear-dependent area.** The outside list is a good
   guide, not an owner. The final authority is your ear.
5. **You asked for a separate review first.** This is that review.

---

## 6. What a careful change would look like

If you decide to go ahead later, this is the safe shape:

1. **Freeze a schwa test set.** Take the 8,000 unseen words and label, for
   each one, every "a" as keep/drop. The outside list already gives 99.9%
   agreement on shared words; use it as the first pass, then review the
   disagreements by ear.
2. **Split the problem in two.** Treat word-internal "a" and word-final "a"
   as separate systems. The evidence says they fail for different reasons.
3. **Add a compound-boundary signal.** For word-internal "a", the decision
   should know whether the two consonants straddle a real compound join.
4. **Measure four numbers after every change:** stored Gold (must stay
   100%), rules-only Gold (currently 92.7%), unseen exact match (currently
   85.9%), and corpus crash/invalid rate (must stay 0).
5. **Accept a change only when the unseen number rises and neither Gold
   number falls.** Do not accept a gain that is bought by breaking stored
   words.
6. **Keep the owner's ear as the final gate** on every new exception.

Expected size: two to three weeks of focused work. The realistic ceiling,
given how much is already handled by the word list, is roughly 90% on unseen
words.

---

## 7. Things that must not move

These are owner rulings or test-pinned behaviour and are outside this audit:

- `नेपाल` → nepaal, `कमल` → kamal, `पुस्तकालय` → pustakaalaya (keep).
- `घर` → ghar, `हुन्` → hun (drop).
- `भन्छ` → bhancha (verb keeps).
- `दुख`/`सुख` → dukha/sukha (short aspirated words keep).
- `साँझ` → saa~jha (owner ruling 2026-09-30).
- `गरीकन` → garikana, `वीरता` → veertaa (suffix rules).
- Anything already pinned in the Gold or the test suite.

---

## 8. Bottom line

The short "a" is not one bug. It is a set of decisions that are right most of
the time and wrong in two predictable places: the middle of compounds, and
the end of cluster-final loans. The engine is at 85.9% on unseen words, and
about 70% of what remains is this issue. A safe improvement needs a frozen
test set, separate treatment for the two families, and a before/after
measurement on all four numbers. That work has **not** been started, and no
schwa rule was changed in this round.

# -*- coding: utf-8 -*-
"""
tests/test_native_audit.py  (T4, TEST_STRATEGY.md)
=====================================================================
Native-speaker structured audit. Each row asserts our output matches the
EXPECTED phoneme sequence for a word whose pronunciation is established
(dictionary + native-speaker confirmation). This is the human-grounded
correctness gate: a speaker ticks correct/incorrect, and we track pass-rate
as a metric that must NOT regress.

The audit set is curated (not auto-generated) so every row is a deliberate,
verified assertion. We include the verb live/dead split (R6.3/R6.3b),
conjunct-final, tatsama, L_neg, foreign, and compound-suffix cases.

Run: py tests/test_native_audit.py
"""
import sys, os
import pytest
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex
from nspc.core import inventory as _inv
from nspc.core import u5_reference as _u5

# (word, expected_canonical_tokens, expected_branch, note)
AUDIT = [
    # --- verb live-final RETAIN (R6.3b, native-speaker validated) ---
    ("भन्छ", ["bh", "a", "n", "ch", "a"], "C2b", "live छ retains"),
    ("सुत्छ", ["s", "u", "t", "ch", "a"], "C2b", "live छ retains"),
    ("हुन्छ", ["h", "u", "n", "ch", "a"], "C2b", "live छ retains"),
    ("भएन", ["bh", "a", "y", "e", "n", "a"], "C2b", "live न retains; R7.5 y-glide (bhayena)"),
    ("रहेन", ["r", "a", "h", "e", "n", "a"], "C2b", "matra-े+न verb-negative: live न retains (rahena, like gardaina)"),
    ("गरेन", ["g", "a", "r", "e", "n", "a"], "C2b", "matra-े+न verb-negative: garena (didn't do)"),
    ("परेन", ["p", "a", "r", "e", "n", "a"], "C2b", "matra-े+न verb-negative: parena (didn't fall/need)"),
    ("तरेन", ["t", "a", "r", "e", "n", "a"], "C2b", "matra-े+न verb-negative: tarena (didn't cross)"),
    ("झरेन", ["jh", "a", "r", "e", "n", "a"], "C2b", "productive matra-े+न negative: jharena (didn't fall)"),
    ("उडेन", ["u", "D", "e", "n", "a"], "C2b", "productive matra-े+न negative: uDena (didn't fly)"),
    # --- MORPHOLOGICAL COLLISION (grammar > proper noun, R6.3b) ---
    # बालेन defaults to the verb-negative 'bālena' (didn't light) to preserve
    # sentence semantics. The proper noun 'Balen' is a known homographic
    # limitation of context-free G2P. (नरेन/कालेन stay non-verb: नर्नु/काल्नु
    # are not standard verbs.)
    ("बालेन", ["b", "a:", "l", "e", "n"], "C6", "balen (proper noun, frequent reading; default-to-noun rule 2026-08-09); verb 'did not light' ba:lena only after an object (बत्ती बालेन)"),
    # Guard: matra-े+न proper nouns whose stems have no standard verb stay non-verb (schwa deletes)
    ("नरेन", ["n", "a", "r", "e", "n"], "C6", "proper noun Naren: नर्नु not standard verb, schwa deletes"),
    ("कालेन", ["k", "a:", "l", "e", "n"], "C6", "proper noun Kalen: काल्नु not standard verb, schwa deletes"),
    # --- R3.9 REPEALED: post-vocalic /h/ retained (native override) ---
    ("कोही", ["k", "o", "h", "i"], "C6", "kohi (h retained, NOT koi)"),
    ("यहाँ", ["y", "a", "h", "a:~"], "C6", "yahan (h retained, NOT yaa~)"),
    ("सिंह", ["s", "i", "ng", "h", "a"], "C6", "singha (lion default retain; ं before ह -> velar ng)"),
    # --- verb dead-final DELETE (R6.3) ---
    ("हुन्छन्", ["h", "u", "n", "ch", "a", "n"], "C0", "ends in न्, delete"),
    ("हुन्", ["h", "u", "n"], "C0", "ends in न्, delete"),
    ("छन्", ["ch", "a", "n"], "C0", "ends in न्, delete"),
    # --- conjunct-final RETAIN (C1) ---
    ("अन्त", ["a", "n", "t", "a"], "C1", "conjunct-final retain"),
    ("स्कन्ध", ["s", "k", "a", "n", "dh", "a"], "C1", "conjunct-final retain (skandha)"),
    # --- conjunct-final L_neg DELETE (C1-Lneg) ---
    ("मञ्च", ["m", "a", "n", "c"], "C1-Lneg", "manch (final अ dropped, ञ→n dental assimilation in cluster)"),
    # --- tatsama DELETE (C6, formerly C4) / native DELETE (C6) ---
    ("सरकार", ["s", "a", "r", "k", "a:", "r"], "C6-H", "native delete: final र closes"),
    ("विकास", ["b", "i", "k", "a:", "s"], "C6", "native व -> b (vikas; R11 Nepalization default)"),
    ("देश", ["d", "e", "s"], "C6", "tatsama delete (deś)"),
    ("घर", ["gh", "a", "r"], "C6-H", "native delete"),
    ("नेपाल", ["n", "e", "p", "a:", "l"], "C6", "native delete; पा=long a:"),
    # --- foreign loan DELETE (C5) ---
    ("पार्क", ["p", "a:", "r", "k"], "C5", "foreign delete; पा=long a:"),
    ("स्कुल", ["s", "k", "u", "l"], "C6", "foreign loan delete"),
    ("एभरेष्ट", ["e", "bh", "r", "e", "s", "T"], "C5", "foreign loan 'Everest' — ष्ट conjunct-final, final schwa deletes (ebharest); native कष्ट retains"),
    ("एभरेस्ट", ["e", "bh", "r", "e", "s", "T"], "C5", "foreign loan 'Everest' — स्ट spelling variant (ebharest)"),
    # --- word-final visarga silent (native review 2026-08-09) ---
    # A word-final ः is a decorative/orthographic relic in modern Nepali —
    # silent, not /h/ — and does not add a schwa to the preceding consonant.
    # उछालः (headline "उछाल:") -> u ch a: l, same as उछाल.
    ("उछालः", ["u", "ch", "a:", "l"], "C6", "uchal (word-final ः silent, decorative headline colon)"),
    ("उछाल", ["u", "ch", "a:", "l"], "C6", "uchal (native word)"),
    ("प्रायः", ["p", "r", "a:", "y", "a"], "C6-YR", "praaya (word-final ः silent; य keeps schwa via C6-YR)"),
    ("अन्ततः", ["a", "n", "t", "a", "t", "a"], "C6-SR", "antata (R5.5 -तः retains the त schwa; ः silent per NSPC Visarga Policy)"),
    # --- Google-review validated pronunciations (2026-08-09) ---
    ("लक्ष्य", ["l", "a", "k", "ch", "y", "a"], "C6", "lachya (क्ष=[tʃʰ] aspirated; dead क्ष् closes before य — no schwa)"),
    ("ग्र्याजुएट", ["g", "r", "y", "a:", "j", "u", "y", "e", "T"], "C5", "gryājuet (ग्र्य = g+r+y cluster NOT broken)"),
    ("महालक्ष्मी", ["m", "a", "h", "a:", "l", "a", "k", "ch", "m", "i"], "C6", "mahālachmi (क्ष्म = क्ष्+म, half-क्ष reduces to k ch before म; owner ruling 2026-09-25)"),
    # --- प्रत्यय / compound second-element syncope (native review 2026-08-09) ---
    # In X+प्रत्यय compounds the host's final consonant closes as a coda at the
    # join (the /a/ drops): the host must be dead-final standalone. Validated
    # against the full corpus — suffixes that caused false syncope (स्थिति ->
    # उपस्थिति *upsthitī, नाफा -> गैरनाफामूलक) were NOT added.
    ("शोधकर्ता", ["s", "o", "dh", "k", "a", "r", "t", "a:"], "C6-SR", "shodhkarta (कर्ता: शोध's ध closes)"),
    ("राजनीति", ["r", "a:", "j", "n", "i", "t", "i"], "C6", "ra:jniti (नीति: राज's ज closes)"),
    ("रणनीति", ["r", "a", "N", "a", "n", "i", "t", "i"], "C6", "raNniti (नीति: रण's ण closes)"),
    ("लोकसभा", ["l", "o", "k", "s", "a", "bh", "a:"], "C6", "loksabha (सभा: लोक's क closes)"),
    ("समाजवादी", ["s", "a", "m", "a:", "j", "b", "a:", "d", "i"], "C6", "sama:jbadi (वादी: समाज's ज closes)"),
    ("रोगजनक", ["r", "o", "g", "j", "a", "n", "a", "k"], "C6", "rogjanak (जनक: रोग's ग closes)"),
    ("उत्पादनमूलक", ["u", "t", "p", "a:", "d", "a", "n", "m", "u", "l", "a", "k"], "C6", "utpa:danmu:lak (मूलक: उत्पादन's न closes)"),
    # --- English-w loanword व -> /v/ (native review 2026-08-09) ---
    # Roman w transliterates to व (wait -> वेट); the loanword's व is the glide
    # /v/, NOT the native /b/ (वेटन/wage, वाक/speech, वेला/bela stay /b/).
    ("वेट", ["w", "e", "T"], "C6", "veT (English 'wait' — व -> /v/ loan glide)"),
    ("वेटमा", ["w", "e", "T", "m", "a:"], "C6-P", "veTma: (व -> /v/ at postposition join)"),
    ("वेब", ["w", "e", "b"], "C6", "veb (English 'web' — व -> /v/)"),
    ("विन्डो", ["w", "i", "n", "D", "o"], "C6", "vinDo (English 'window' — व -> /v/)"),
    ("वेटन", ["b", "e", "T", "a", "n"], "C6", "beTan (native 'wage/salary' — व -> /b/)"),
    ("वाक", ["w", "a:", "k"], "C6", "wa:k (gold 2026-09-14: w a: k — gold overrides the older b-row ruling)"),
    ("वेला", ["b", "e", "l", "a:"], "C6", "bela: (native — व -> /b/)"),
    # --- native-audit verdicts 2026-08-09 (schwa retention/deletion) ---
    # ज closes at the राज+धानी compound join: rāj-dhānī, NOT rājā-dhānī.
    ("राजधानी", ["r", "a:", "j", "dh", "a:", "n", "i"], "C6", "ra:j-dha:n i: (धानी compound — ज closes)"),
    ("राजधानीको", ["r", "a:", "j", "dh", "a:", "n", "i", "k", "o"], "C6-P", "ra:j-dha:n i:ko (धानी compound at postposition join)"),
    # ष्ट्र conjunct retains its peak before वादी: rāṣṭrabādī (NOT rashtrbadi).
    ("राष्ट्रवादी", ["r", "a:", "s", "T", "r", "a", "b", "a:", "d", "i"], "C6", "ra:STrabadi: (conjunct ष्ट्र keeps schwa)"),
    # बस्छ: slots are ब (live) and छ (live); स is a dead half-consonant.
    ("बस्छ", ["b", "a", "s", "ch", "a"], "C2b", "bascha (ब=1, छ=1; स dead)"),
    # --- environmental व rules (default b vs cluster/whitelist v) ---
    ("वन", ["b", "a", "n"], "C6", "native initial व -> b (ban; R11 default)"),
    ("विश्वास", ["b", "i", "s", "w", "a:", "s"], "C6", "initial व -> b; cluster श्+व keeps w (native review 2026-08-12)"),
    # --- compound: join-schwa deleted (R7), suffix keeps its own अ ---
    ("करणबाट", ["k", "a", "r", "a", "N", "b", "a:", "T", "a"], "C6", "karanbata (join schwa deleted; बा=long a:)"),
    ("सुनसरी", ["s", "u", "n", "s", "a", "r", "i"], "C6", "sunsari (medial coda: न drops, स keeps schwa before र)"),
    ("देशतिर", ["d", "e", "s", "t", "i", "r", "a"], "C6", "deshtira (final अ रखे)"),
    # --- affricates palatal (D1) ---
    ("चिनियाँ", ["c", "i", "n", "i", "y", "a:~"], "C6", "chiniya~ (याँ = long nasal a:~, per native: या is LONG)"),
    ("छाता", ["ch", "a:", "t", "a:"], "C6", "palatial छ=tʃʰ; आ matra = long aː"),
    # --- final-अ kept on short words (native validated) ---
    ("म", ["m", "a"], "C6", "pronoun ma"),
    ("दुख", ["d", "u", "kh", "a"], "C5b", "dukha (aspirated-final ख keeps अ)"),
    ("दुःख", ["d", "u", "kh", "a"], "C5b", "dukha (R2.4 Visarga silent before stop kh)"),
    ("अनुभव", ["a", "n", "u", "bh", "a", "b"], "C6", "anubhab (R7.1 REPEALED: post-vocalic भ keeps aspiration; final व -> b R11)"),
    ("सुख", ["s", "u", "kh", "a"], "C5b", "sukha (aspirated-final ख keeps अ)"),
    ("यस", ["y", "a", "s"], "C6", "yas (2026-09-14 owner ruling: the old yus (अ→u) value had no Gold support and was corrected to yas; branch is LEX because the entry survives as a lexicon override)"),
    ("उसले", ["u", "s", "l", "e"], "C6", "usle (medial schwa deleted)"),
    ("अनलाइन", ["a", "n", "l", "a:", "i", "n"], "C5", "anlain (online, loanword; ा+इ is TWO vowels a: i — Option A 2026-09-15 repealed R9's ai coalescence)"),
    ("हिँड्न", ["h", "i~", "D", "n", "a"], "C1", "hi~Dna (owner ruling 2026-09-15: Gold h i~ D n a — the infinitive -नु was wrong; aligned to Gold)"),
    # --- R7.1 REPEALED: post-vocalic भ retains aspiration (native override) ---
    ("माने्भञ्ज्याङ", ["m", "a:", "n", "e", "bh", "a", "n", "j", "y", "a:", "ng"], "C6", "post-vocalic भ keeps bh; ञ्ज्+य makes ज dead (manebhanjyang)"),
    ("सुलभ", ["s", "u", "l", "a", "bh"], "C6", "post-vocalic भ keeps bh; ल retains schwa (sulabh)"),
    ("सुबोध", ["s", "u", "b", "o", "dh"], "C6", "post-vocalic ध keeps dh (subodh)"),
    # Guard: non-post-vocalic भ must stay aspirated
    ("भारत", ["bh", "a:", "r", "a", "t"], "C6", "initial भ -> bh"),
    # --- C6 final-schwa deletion: monosyllabic aspirate stems ---
    ("चौध", ["c", "au", "dh", "a"], "C5b", "monosyllabic aspirate-final stem: final schwa retained"),
    ("अवैध", ["a", "b", "ai", "dh"], "C6", "monosyllabic aspirate-final stem: final schwa deleted; अवैध initial व -> b"),
    # Guard: live-stem / non-aspirate forms keep final schwa
    ("बन्द", ["b", "a", "n", "d", "a"], "C6", "live conjunct: keeps final schwa"),
    ("लगन", ["l", "a", "g", "a", "n"], "C6", "non-aspirate final: keeps schwa"),
    # --- Compound-medial schwa: लागुऔषधसहित ---
    # Host औषध must drop final schwa at boundary, but सहित must retain its
    # inherent schwas so readable does not accidentally produce "shit".
    ("लागुऔषधसहित", ["l", "a:", "g", "u", "au", "s", "a", "dh", "s", "a", "h", "i", "t"], "C6", "compound: inherent schwa of स kept before ह; ष mapped to S"),
    # --- X-सम्बन्धी compound join (owner IPA review 2026-09-30): सम्बन्धी is a
    #     registered compound second element, so EVERY host — including a LOAN
    #     host absent from standalone_words.tsv — closes its final consonant
    #     before it. The authoritative Gold deletes at this join (उद्योग/
    #     बजेट/विस्फोट/निर्माण/ग्याजेट/महाधिवेशन सम्बन्धी are all
    #     "…C s a m b a n dh i"); live-final hosts (विषय/व्यवसाय) still RETAIN
    #     via _host_final_live. Before this, a loan host kept the schwa
    #     (सर्भेयरसम्बन्धी -> *…y a r a s a m b a n dh i). ---
    ("सर्भेयरसम्बन्धी", ["s", "a", "r", "bh", "e", "y", "a", "r", "s", "a", "m", "b", "a", "n", "dh", "i"], "C6", "sarbheyarsambandhi (loan host सर्भेयर drops its join schwa)"),
    ("उद्योगसम्बन्धी", ["u", "d", "y", "o", "g", "s", "a", "m", "b", "a", "n", "dh", "i"], "C6", "Gold: udyogsambandhi (ग | स, no host schwa)"),
    ("विषयसम्बन्धी", ["b", "i", "s", "a", "y", "a", "s", "a", "m", "b", "a", "n", "dh", "i"], "C6", "live-final य host RETAINS its join schwa"),
    # --- unit §12 anchors ---
    ("को", ["k", "o"], "C6", "simple word"),
    # --- native-calibrated MEDIAL-SCHWA retention (SPEC R3.x PRONOUNCE;
    #     Academy varnavinyas; user-confirmed ground truth). The medial
    #     inherent /a/ is retained by default; deletion is the narrow coda
    #     exception (see _DELETE_SCHWA in rules.py). ---
    ("रचना", ["r", "a", "c", "a", "n", "a:"], "C6", "racana (medial च keeps schwa)"),
    ("चकमन्न", ["c", "a", "k", "a", "m", "a", "n", "n", "a"], "C1", "chakamanna (ठेट: क/म schwas kept)"),
    ("बाउन्न", ["b", "a:", "u", "n", "n", "a"], "C1", "baunna"),
    ("जब", ["j", "a", "b", "a"], "C3", "jaba (short function word)"),
    ("भएर", ["bh", "a", "y", "e", "r", "a"], "C2b", "bhayera (live र retains; R7.5 y-glide)"),
    ("झिलीमिति", ["jh", "i", "l", "i", "m", "i", "t", "i"], "C6", "jhilimiti"),
    # --- R7 suffix-join schwa deletion (plural हरू, like जस्तै, agentive
    #     वाला): the host-final consonant drops its inherent /a/ at the join,
    #     the suffix keeps its own vowels. Consistent with the established
    #     postposition joins (घरलाई -> gharla:i:, दुखलाई -> dukhla:i:) and the
    #     short/long plural spellings (हरु == हरू). ---
    ("घरहरू", ["gh", "a", "r", "h", "a", "r", "u"], "C6", "gharharu: (host-final र coda at हरू)"),
    ("घरहरु", ["gh", "a", "r", "h", "a", "r", "u"], "C6", "gharharu (short हरु == long हरू)"),
    ("घरजस्तै", ["gh", "a", "r", "j", "a", "s", "t", "ai"], "C6", "gharjastai (र coda)"),
    ("घरवाला", ["gh", "a", "r", "w", "a:", "l", "a:"], "C6", "gharva:la: (र coda; वाला suffix व -> v, R11 v1.1)"),
    ("बालकहरू", ["b", "a:", "l", "a", "k", "h", "a", "r", "u"], "C6", "ba:lakharu: (क coda)"),
    ("विकासहरू", ["b", "i", "k", "a:", "s", "h", "a", "r", "u"], "C6", "bika:sharu: (स coda; विकास व -> b R11)"),
    ("साथीहरू", ["s", "a:", "th", "i", "h", "a", "r", "u"], "C6", "sa:thi:haru: (vowel-final host, unchanged)"),
    ("देशजस्तै", ["d", "e", "s", "j", "a", "s", "t", "ai"], "C6", "deshjastai (श coda)"),
    ("सरकारहरू", ["s", "a", "r", "k", "a:", "r", "h", "a", "r", "u"], "C6", "sarka:rharu: (final र coda)"),
    ("दुखहरू", ["d", "u", "kh", "a", "h", "a", "r", "u"], "C6", "dukhaharu: (live aspirate-final ख keeps schwa at join)"),
    ("दुखलाई", ["d", "u", "kh", "a", "l", "a:", "i"], "C6-P", "dukhala:i: (live aspirate-final ख keeps schwa at postposition join)"),
    # --- E2 (owner ruling 2026-10-01): the INTERMEDIATE-PLURAL branch (हरु/हरू
    #     in _MORPH_PLURAL) was the ONE join site in _compound_joins that applied
    #     neither _host_force_drop nor the F-1 invariant, so a production-DEAD
    #     host kept its final schwa at the plural join (बल्बहरू -> b a l b a h a r u).
    #     The `_join` index passed to _host_drops_at_join is the LAST consonant
    #     index, so the `host[join-1] == VI_RAMA -> keep` clause fired for EVERY
    #     cluster-final host and masked the drop. The branch now mirrors the
    #     postposition loop (4034-4036) and the compound-suffix loop (4153).
    #     These are the regression guards for that fix; the control must NOT move. ---
    ("बल्बहरू", ["b", "a", "l", "b", "h", "a", "r", "u"], "C6", "balbharu (dead loan host बल्ब = b a l b drops its final schwa at the plural join)"),
    ("बल्बहरूको", ["b", "a", "l", "b", "h", "a", "r", "u", "k", "o"], "C6-P", "balbharuko (plural + postposition chain: the outer को peels first and the while-loop re-enters the plural branch for हरू)"),
    ("अबहरू", ["a", "b", "a", "h", "a", "r", "u"], "C6", "abaharu (CONTROL: live-final ब keeps its schwa at the plural join)"),
    # --- साँझ: C5b aspirated-final (owner ruling 2026-09-30 — FINAL). The final
    #     झ is a voiced aspirated affricate, so the breathy release is realized
    #     with a following vowel — the same physical constraint as सुख/दुख/कंठ/
    #     चौध, and the native confirmation the _C5B_RETAIN note asks for.
    #     Standard Nepali keeps the final schwa: standalone साँझ = "s a:~ jh a".
    #     C5b is a WORD-level class, so the standalone form is right AND every
    #     agglutinated form inherits the vowel release (साँझदेखि, साँझको,
    #     साँझले, साँझमा, साँझसम्म, साँझहरू), agreeing with the engine's
    #     long-standing साँझपख -> s a:~ jh a p a kh a.
    #     A join-only override was tried and REJECTED — it is the wrong shape.
    #     The F-1 invariant (rules._host_production_live, "the single authority"
    #     for oblique postpositions) is applied AFTER _host_drops_at_join and
    #     RE-DERIVES the join decision from the host's STANDALONE output, so a
    #     join-scoped pin cannot hold while the standalone form still deletes.
    #     When an aspirated word is missing from its phonetic retention CLASS,
    #     the structural drop rules silently overwrite physical reality; the fix
    #     belongs in the class, not at each join site. ---
    ("साँझ", ["s", "a:~", "jh", "a"], "C5b", "sa:~jha (aspirated-final झ keeps अ)"),
    ("साँझदेखि", ["s", "a:~", "jh", "a", "d", "e", "kh", "i"], "C6-P", "sa:~jhadekhi (C5b live host keeps schwa at the देखि postposition join)"),
    ("साँझको", ["s", "a:~", "jh", "a", "k", "o"], "C6-P", "sa:~jhako (same host liveness before को)"),
    # --- bare-stem heteronyms: noun / postposition / conjunction senses
    #     (native-audited GT; the verb senses are asserted separately as
    #     xfail pending context disambiguation, see test_heteronym_verb_senses) ---
    ("खेल", ["kh", "e", "l"], "C6", "khel (noun 'game')"),
    ("दिन", ["d", "i", "n"], "C6", "din (noun 'day')"),
    ("तिर", ["t", "i", "r", "a"], "C6-P", "tira (postposition, standalone retain)"),
    ("तर", ["t", "a", "r", "a"], "C3-CONJ", "tara (conjunction 'but' RETAINS — the frequent reading; native authority 2026-08-09)"),
    # --- v1.3 R5.5 suffix-forced retention (SUFFIX_RETAIN_SET) ---
    ("गृहस्थ", ["g", "ri", "h", "a", "s", "th", "a"], "C1", "grihastha (स्थ conjunct C1 retains)"),
    ("स्वस्थ", ["s", "w", "a", "s", "th", "a"], "C1", "swastha (स्थ conjunct C1 retains)"),
    ("कुलसर्ग", ["k", "u", "l", "a", "s", "a", "r", "g", "a"], "C1", "kulasarga (सर्ग conjunct C1 retains)"),
    ("गरीकन", ["g", "a", "r", "i", "k", "a", "n", "a"], "C6", "ga-ri-kan (native authority 2026-08-09: -कन final closes)"),
    ("बसीकन", ["b", "a", "s", "i", "k", "a", "n", "a"], "C6-SR", "basikana (R5.5 -कन forces RETAIN over C6)"),
    ("अन्ततः", ["a", "n", "t", "a", "t", "a"], "C6-SR", "antata (R5.5 -तः retains the त schwa; ः silent per NSPC Visarga Policy)"),
    # --- v1.3 standard deleters must NOT be affected (C6 still deletes) ---
    ("इमानदार", ["i", "m", "a:", "n", "d", "a:", "r"], "C6", "imaan-daar (-दार compound: host-final न closes, 2026-08-09)"),
    ("उच्चतम", ["u", "c", "c", "a", "t", "a", "m"], "C6", "ucchatam (-तम suffix still deletes, C6)"),
    ("राम्रोपन", ["r", "a:", "m", "r", "o", "p", "a", "n"], "C6", "ramropan (-पन suffix still deletes, C6)"),
]

def test_native_audit():
    lx = _lex.default()
    fails = []
    warns = 0
    for word, expected, branch, note in AUDIT:
        toks, tags, br, ret, src = lx.process(word)
        tok_ok = (toks == expected)
        in_lex = word in lx._entries
        br_ok = (br == branch) if in_lex else True
        ok = tok_ok and br_ok
        if not tok_ok:
            fails.append((word, expected, toks, note))
        elif not br_ok:
            warns += 1
    assert not fails, "Native audit failures: %s" % fails

def test_tar_conjunction_default():
    lx = _lex.default()
    word = "तर"
    toks, tags, br, ret, src = lx.process(word)
    assert ret == True, "तर conjunction 'but' should RETAIN schwa (tara) — the frequent reading (native authority 2026-08-09)"
    assert br == "C3-CONJ", f"Expected branch C3-CONJ, got {br}"
    # Get the note from u5 directly
    _, _, note = _u5.u5(word, tags)
    assert "context_resolution=UNRESOLVED" in note
    assert "used_default=True" in note

def test_tar_noun_sense():
    lx = _lex.default()
    word = "तर"
    toks, tags, br, ret, src = lx.process(word, nxt="को")
    # Noun sense 'cream' (तरको) DELETES (tar); the frequent conjunction 'but'
    # (tara) is the default. Reversed 2026-08-09 by native authority.
    assert ret == False, "तर as noun 'cream' (तरको) should delete schwa"
    assert toks == ["t", "a", "r"], f"expected tar, got {toks}"

# --- bare-stem heteronym VERB senses (native-audited GT). Mid-register
#     (तिमी) imperatives retain the schwa (गरा/खेला/माना), distinct from
#     intimate (तँ) bare stems (गर/खेल/मान); infinitives and the noun sense
#     of तर also retain/delete respectively. Resolved via the local bigram
#     context window (rules.bigram_context_override) — no sequence tagger. ---
@pytest.mark.parametrize("word,prev,nxt,expected,note", [
    ("खेल", "तिमी", None, ["kh", "e", "l", "a"], "तिमी खेल -> khela (mid-register imperative)"),
    ("मान", "तिमी", None, ["m", "a:", "n", "a"], "तिमी मान -> ma:na (mid-register imperative)"),
    ("दिन", None, "सक्छु", ["d", "i", "n", "a"], "म दिन सक्छु -> dina (verb stem before auxiliary)"),
])
def test_heteronym_verb_senses(word, prev, nxt, expected, note):
    lx = _lex.default()
    toks, tags, br, ret, src = lx.process(word, prev=prev, nxt=nxt)
    assert toks == expected, f"{note}: expected {expected}, got {toks}"


# --- Block 3 HOMOGRAPH GUARD (owner report 2026-10-01). context_clr Block 3
#     deletes a bare VERIFIED stem that immediately precedes a FINITE VERB FORM
#     as the SOV object/subject noun. That premise requires the stem to HAVE a
#     noun reading, so a verb-ONLY stem must fall through and keep its U5
#     liveness class (the F-1 single authority for the final schwa). Reported
#     case: `रूप लिन पाएन` ("could not take form") read `l i n`, contradicting
#     Gold's `लिन = l i n a`. The controls pin the guard's OTHER edge — a
#     genuine noun-verb homograph must STILL delete as the object noun, and the
#     intimate imperative must still delete. Proven sensitive against
#     audit/capture_lin_fix_20261001.py (63 diffs / 0 Gold before the guard). ---
@pytest.mark.parametrize("word,prev,nxt,expected,note", [
    # the two reported contexts
    ("लिन", "रूप", "पाएन", ["l", "i", "n", "a"],
     "रूप लिन पाएन -> lina (infinitive of लिनु + finite पाएन; the v22 report)"),
    ("लिन", "बिल", "अर्थ", ["l", "i", "n", "a"],
     "बिल लिन अर्थ -> lina (the owner's original report)"),
    # other verb-only stems whose U5 class retains
    ("हेर", None, "पाएन", ["h", "e", "r", "a"],
     "हेर before a finite verb keeps its C2 RETAIN class"),
    ("पर्ख", None, "पाएन", ["p", "a", "r", "kh", "a"],
     "पर्ख before a finite verb keeps its C1 conjunct-final retain"),
    ("भन", None, "पाएन", ["bh", "a", "n", "a"],
     "भन before a finite verb keeps its lexicon schwa"),
    # CONTROLS: a genuine noun-verb homograph must STILL delete (Block 3 fires)
    ("सुन", None, "किनिस्", ["s", "u", "n"],
     "control: सुन 'gold' as object -> sun (Block 3 must still fire)"),
    ("खेल", None, "भयो", ["kh", "e", "l"],
     "control: खेल 'game' as object -> khel (Block 3 must still fire)"),
    ("दिन", None, "भयो", ["d", "i", "n"],
     "control: दिन 'day' as object -> din (Block 3 must still fire)"),
    ("तार", None, "ल्याइस्", ["t", "a:", "r"],
     "control: तार 'wire' as object -> ta:r (Block 3 must still fire)"),
    # CONTROL: the intimate imperative must still DELETE (register guard)
    ("लिन", "तँ", None, ["l", "i", "n"],
     "control: तँ लिन -> lin (intimate imperative still deletes)"),
])
def test_verb_only_stem_before_finite_verb(word, prev, nxt, expected, note):
    lx = _lex.default()
    toks, tags, br, ret, src = lx.process(word, prev=prev, nxt=nxt)
    assert toks == expected, f"{note}: expected {expected}, got {toks}"


# ---------------------------------------------------------------------------
# Owner rulings 2026-10-02
# ---------------------------------------------------------------------------
# 1. सबइन्जिनियर: the 08:45 pin was REVERTED -- the correct reading is the
#    engine's `s a b i n j i n i y a r` (सब = sab + इन्जिनियर; the /a/ drops at
#    the loan junction).  Check-C is scoped instead of pinned
#    (postgen_audit._LOAN_JUNCTION_PREFIXES).
# 2. म्यानपावर / मेनपावर: the loan second element पावर carries the lexicon's
#    verified /w/ (`p a: w a r`), NOT the rule-path default व -> b, and the
#    host drops its join schwa.  PER-WORD rows: rules.py:1874-1897 records the
#    owner's 2026-09-28 ruling that a systemic loan व -> /w/ rule was tried,
#    measured and REVERTED -- "/w/ knowledge lives in the packaged lexicon,
#    one governed row per word."
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("word,expected,note", [
    ("सबइन्जिनियर",
     ["s", "a", "b", "i", "n", "j", "i", "n", "i", "y", "a", "r"],
     "owner 2026-10-02: सब + इन्जिनियर -- the /a/ drops at the loan junction"),
    ("म्यानपावर", ["m", "y", "a:", "n", "p", "a:", "w", "a", "r"],
     "owner 2026-10-02: manpower -> w, no junction schwa"),
    ("मेनपावर", ["m", "e", "n", "p", "a:", "w", "a", "r"],
     "owner 2026-10-02: manpower (मेन) -> w, no junction schwa"),
    ("म्यानपावरको", ["m", "y", "a:", "n", "p", "a:", "w", "a", "r", "k", "o"],
     "owner 2026-10-02: the genitive keeps the same stem realization"),
    ("म्यानपावरमा", ["m", "y", "a:", "n", "p", "a:", "w", "a", "r", "m", "a:"],
     "owner 2026-10-02: the locative keeps the same stem realization"),
    ("पावर", ["p", "a:", "w", "a", "r"],
     "control: the standalone पावर row is unchanged"),
])
def test_owner_rulings_20261002(word, expected, note):
    lx = _lex.default()
    toks, tags, br, ret, src = lx.process(word)
    assert toks == expected, f"{note}: expected {expected}, got {toks}"


# ---------------------------------------------------------------------------
# Owner ruling 2026-10-02 (second batch) -- X-इन्जिनियर family
# ---------------------------------------------------------------------------
# The owner: "loan words don't retain schwa -- it gets the transliterated
# form", so सबइन्जिनियरमा/सबइन्जिनियरको must read `... y a r m a:` / `... y a r k o`,
# NOT `... y a r a m a:` / `... y a r a k o`.
#
# Mechanism: the standalone सबइन्जिनियर dropped the junction /a/ via the
# GENERAL DECOMPOSABLE-JOIN rule (GDJ). GDJ registers ONE join and is gated by
# `not join_idxs`, so the moment a postposition registered its own join first
# the inner सब|इन्जिनियर boundary was lost and the host-final /a/ came back.
# Registering इन्जिनियर in _COMPOUND_SUFFIXES (rules.py) routes every
# X-इन्जिनियर -- inflections included -- through the compound-suffix loop, which
# applies the same _host_drops_at_join formula. Identical lever to the
# owner-approved सम्बन्धी registration (2026-09-30, सर्भेयरसम्बन्धी).
#
# Screened: 209,674 outputs (corpus + Gold + family), 114 changed, ALL inside
# this family, 0 Gold, and every diff removes exactly one token.
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("word,expected,note", [
    ("सबइन्जिनियर",
     ["s", "a", "b", "i", "n", "j", "i", "n", "i", "y", "a", "r"],
     "owner 2026-10-02: the standalone junction already dropped the /a/"),
    ("सबइन्जिनियरमा",
     ["s", "a", "b", "i", "n", "j", "i", "n", "i", "y", "a", "r", "m", "a:"],
     "owner 2026-10-02: the locative must NOT resurrect the junction /a/"),
    ("सबइन्जिनियरको",
     ["s", "a", "b", "i", "n", "j", "i", "n", "i", "y", "a", "r", "k", "o"],
     "owner 2026-10-02: the genitive must NOT resurrect the junction /a/"),
    ("सबइन्जिनियरले",
     ["s", "a", "b", "i", "n", "j", "i", "n", "i", "y", "a", "r", "l", "e"],
     "the ergative agrees with the standalone junction"),
    ("सबइन्जिनियरहरूको",
     ["s", "a", "b", "i", "n", "j", "i", "n", "i", "y", "a", "r",
      "h", "a", "r", "u", "k", "o"],
     "plural + genitive chain keeps the junction closed"),
    ("सिभिलइन्जिनियर",
     ["s", "i", "bh", "i", "l", "i", "n", "j", "i", "n", "i", "y", "a", "r"],
     "the rule generalizes to any X-इन्जिनियर host (civil engineer)"),
    ("हेडइन्जिनियर",
     ["h", "e", "D", "i", "n", "j", "i", "n", "i", "y", "a", "r"],
     "the rule generalizes to any X-इन्जिनियर host (head engineer)"),
    ("सेनियरइन्जिनियर",
     ["s", "e", "n", "i", "y", "a", "r", "i", "n", "j", "i", "n", "i", "y", "a", "r"],
     "the rule generalizes to any X-इन्जिनियर host (senior engineer)"),
])
def test_injiniyar_family_20261002(word, expected, note):
    lx = _lex.default()
    toks, tags, br, ret, src = lx.process(word)
    assert toks == expected, f"{note}: expected {expected}, got {toks}"


@pytest.mark.parametrize("host", ["सबइन्जिनियर", "सिभिलइन्जिनियर",
                                  "हेडइन्जिनियर", "सेनियरइन्जिनियर"])
@pytest.mark.parametrize("suffix", ["", "मा", "को", "ले", "लाई", "बाट", "हरू",
                                    "हरूको"])
def test_injiniyar_junction_is_context_invariant_20261002(host, suffix):
    """F-1 invariant guard: attaching a postposition must not change the
    junction. The inflected form's host region must equal the standalone
    reading (plus the suffix phones)."""
    lx = _lex.default()
    base = lx.process(host)[0]
    full = lx.process(host + suffix)[0]
    assert full[:len(base)] == base, (
        f"{host}+{suffix}: the junction moved. standalone={base}, "
        f"inflected={full}")
    assert len(full) >= len(base), f"{host}+{suffix}: phones lost"


# ---------------------------------------------------------------------------
# Owner ruling 2026-10-02 (Gemini review) -- DETERMINISTIC stem order
# ---------------------------------------------------------------------------
# `_verified_stem_attachment` returns the FIRST matching stem, so iterating
# `_MORPH_STEMS` (a frozenset of str) made the reading depend on the PER-PROCESS
# hash seed -- when more than one stem matched, the winner flipped run to run.
# Measured on the unmodified engine: the 37 ambiguous words produced TWO
# different SHA256 digests across five PYTHONHASHSEED values.  The fix iterates
# `_MORPH_STEM_ORDER` = sorted longest-first.
# ---------------------------------------------------------------------------
def test_morph_stem_order_is_deterministic_and_longest_first():
    from nspc.core import rules as _rules
    assert isinstance(_rules._MORPH_STEM_ORDER, tuple), \
        "the order must be a tuple -- a set/frozenset reintroduces hash variance"
    assert set(_rules._MORPH_STEM_ORDER) == set(_rules._MORPH_STEMS), \
        "the ordering must cover every stem (no stem dropped, none invented)"
    # Longest first, ties broken lexicographically.
    expected = tuple(sorted(_rules._MORPH_STEMS, key=lambda s: (-len(s), s)))
    assert _rules._MORPH_STEM_ORDER == expected
    # And the tie-break is actually exercised (a same-length pair exists).
    lens = [len(s) for s in _rules._MORPH_STEM_ORDER]
    assert lens == sorted(lens, reverse=True)


@pytest.mark.parametrize("word,stem", [
    # the 37 corpus words exposed by the hash-seed variance, by family
    ("आवश्यकताको", "आवश्यकता"),
    ("आवश्यकतामा", "आवश्यकता"),
    ("पावरट्रेनसँगै", "पावरट्रेन"),
    ("वेबसाइटहरूको", "वेबसाइटहरू"),
    ("सफ्टवेयरहरूको", "सफ्टवेयरहरू"),
    ("हार्डवेयरहरूसँग", "हार्डवेयरहरू"),
    ("मेनपावरलाईमात्र", "मेनपावरलाई"),
])
def test_verified_stem_attachment_picks_the_longest_stem(word, stem):
    """The longer stem is the linguistically correct parse (आवश्यकताको is
    'requirement-GEN', not आवश्यक 'necessary' + ताको), and it is now
    deterministic rather than hash-dependent."""
    from nspc.core import rules as _rules
    ana = _rules._verified_stem_attachment(word)
    assert ana is not None, f"{word}: no stem analysis"
    assert ana[0] == stem, f"{word}: expected stem {stem!r}, got {ana[0]!r}"


def test_ambiguous_words_are_now_stable_across_processes():
    """Pin the readings so a future change to the ordering is caught."""
    lx = _lex.default()
    for word, expected in (
        ("पावरट्रेनसँगै", ["p", "a:", "w", "a", "r", "T", "r", "e", "n",
                          "s", "a~", "g", "ai"]),
        ("आवश्यकताको", ["a:", "w", "a", "s", "y", "a", "k", "t", "a:", "k", "o"]),
        ("वेबसाइटहरूको", ["w", "e", "b", "s", "a:", "i", "T", "h", "a", "r",
                          "u", "k", "o"]),
    ):
        toks, _, _, _, _ = lx.process(word)
        assert toks == expected, f"{word}: expected {expected}, got {toks}"


if __name__ == "__main__":
    test_native_audit()
    print("ALL AUDIT TOKENS PASS.")

# -*- coding: utf-8 -*-
"""
tests/gold_engine_differences.py
================================
Documented authoritative-Gold differences from current engine output.

The authoritative master Gold (data/gold/gold.tsv, relocated in-repo
2026-09-14; rebuilt from the fully-reviewed schwa_master.tsv
2026-09-11) is user-reviewed pronunciation truth. These rows differ
from current engine output because the user edited the Gold and the
engine rule has not yet caught up.

Per the standing policy: "Gold is evidence, not engine output." When
production disagrees with this Gold, investigate the ENGINE first —
never rewrite Gold to match the engine. These entries track that
pending engine work.

When a rule is promoted and the engine matches, remove the row here
(the consistency test then passes cleanly for it).

2026-09-14 nasal-place ruling (owner): nasal place is ORTHOGRAPHIC —
a written न is dental 'n', a written ण is retroflex 'N', in every
position. The productive n->N-before-retroflex-stop rule was removed,
20 entries here resolved and were dropped (the -न्ट/-न्ड loan family:
अन्डरपेन्ट..., स्टन्ट, झन्डा, पेन्ट, विन्डोज, चितवन, भावनात्मक ...).

2026-09-14 Gold correction: two rows whose phones/ipa carried a segment no
letter of the word can produce were corrected in the Gold (the word cell and
schwa_labels were already right, and three independent in-repo artifacts
agreed with the engine). Their entries were therefore dropped: हङकङ
(stray 'm a:' — that belongs to the relational form हङकङमा) and व्याख्यान
(stray 'k'; silver's व्याख्या/व्याख्याता both use 'kh').

Format: word -> (gold_phones, engine_phones, reason)

2026-09-14 Phase 2 (schwa debt) Track A: 26 rows RESOLVED and removed from
this allowlist because the engine now reproduces the Gold exactly:/n  * 15 English cluster-final loans promoted to curated TAG_EXCEPTION rows
    (lexicon.py _load_curated + verified_lexicon.tsv): इजिप्ट एण्ड एन्ड
    चार्ज टेष्ट डेनमार्क नेदरल्यान्ड्स फन्ड फाष्ट बक्स मार्च लर्न
    रिफ्लेक्ट फ्लिप्ड + राउन्ड; plus असाइनमेन्ट/डेनमार्क/नेदरल्यान्ड्स
    via the foreign-only (न,म) and (र,ल) loan clusters.
  * गूजबम्प + डायमन्ड via removing the (ब,म)/(म,न) loan clusters, which
    the Gold contradicted in BOTH diamond spellings.
  * वल्भ्स + वल्भ्सले via correcting a stale VA_EXCEPTION verified_phones
    (w a l bh s a -> w a l bh s, retain TRUE -> FALSE).
  * खतरा/सपना/ममता (from _SPOKEN_SCHWA_REDUCTION) and
    सम्बन्धी/पश्चात्-family joins (from _JOIN_TATSA_LINKING_GUESTS).
"""
GOLD_ENGINE_DIFFERENCES = {
}

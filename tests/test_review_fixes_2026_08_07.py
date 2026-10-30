# -*- coding: utf-8 -*-
"""
tests/test_review_fixes_2026_08_07.py
=====================================================================
Regression tests for the native-speaker-reviewed fixes applied on
2026-08-07 (user review of the G2P rules). Each case encodes the
CORRECT (native-confirmed) output so a future regression is caught.

Fixes covered:
  1. Removed "कार" from _COMPOUND_SUFFIXES -> सरकार/सुजीकार delete final schwa
     (root cause: join-finder treated कार as a compound suffix and wrongly
      KEPT the final /a/).
  2. तर/तिर homograph INVERTED per native fact:
       तर conjunction 'but'  -> tar  (DELETE, default)
       तर noun 'cream' (तरको) -> tara (RETAIN, R8 Rule 3b)
       तिर postposition      -> tira (RETAIN, CLR)
       तिर noun 'arrow'      -> tir  (DELETE, CLR genitive-prev)
  3. Removed ("स","ल") from _DELETE_SCHWA -> मसला keeps its schwa (masala),
     while उसले -> usle is preserved via its lexicon entry.
  4. OOV tatsama-deleters added to curated lexicon: देश/विकास/विश्वास -> delete.
  5. साउन/फागुन/सञ्चालन added to HALANTA_FINAL -> delete final schwa.
  6. Lexicon entries: स्कुल/स्कूल (skul), वन (ban), नरेन/कालेन (proper nouns),
     and सिंह homograph (Singh=singh delete / lion=singha retain).
"""
import sys, os
import pytest
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex

lx = _lex.default()

# (word, prev, nxt, expected_tokens, expected_retain, note)
CASES = [
    # 1. कार removal -> final schwa deletes
    ("सरकार",  None, None, ["s", "a", "r", "k", "a:", "r"], False, "sarka:r (final र closes)"),
    ("सुजीकार", None, None, ["s", "u", "j", "i", "k", "a:", "r"], False, "suji:ka:r (suji+kar, final deletes)"),
    ("सरकारहरू", None, None, ["s", "a", "r", "k", "a:", "r", "h", "a", "r", "u"], True, "sarka:rharu: (host deletes, हरू keeps)"),

    # 2. तर / तिर homographs (inverted)
    ("तर", None, None, ["t", "a", "r", "a"], True, "tara (conjunction 'but' retains — the frequent reading; 2026-08-09)"),
    ("तर", None, "को", ["t", "a", "r"], False, "tar (noun 'cream' deletes — reversed 2026-08-09)"),
    ("तिर", None, None, ["t", "i", "r", "a"], True, "tira (postposition retains)"),
    ("तिर", "धनुषको", None, ["t", "i", "r"], False, "tir (arrow noun, genitive-prev deletes)"),

    # 3. (स,ल) removal -> मसला retains; उसले preserved
    ("मसला", None, None, ["m", "a", "s", "a", "l", "a:"], True, "masala (was wrongly masla)"),
    ("उसले", None, None, ["u", "s", "l", "e"], True, "usle (case-suffix join, preserved)"),

    # 4. OOV tatsama deleters
    ("देश",   None, None, ["d", "e", "s"], False, "desh (tatsama delete)"),
    ("विकास", None, None, ["b", "i", "k", "a:", "s"], False, "bikas (व->b)"),
    ("विश्वास", None, None, ["b", "i", "s", "w", "a:", "s"], False, "bishwaas (व->b; श्+व keeps w, native review 2026-08-12)"),

    # 5. month / derived halanta
    ("साउन",   None, None, ["s", "a:", "u", "n"], False, "saun"),
    ("फागुन",  None, None, ["ph", "a:", "g", "u", "n"], False, "fa:gun"),
    ("सञ्चालन", None, None, ["s", "a", "n", "c", "a:", "l", "a", "n"], False, "sanchalan (final न deletes)"),

    # 6. lexicon entries
    ("स्कुल",  None, None, ["s", "k", "u", "l"], False, "skul (school)"),
    ("स्कूल",  None, None, ["s", "k", "u", "l"], False, "skul (school ऊ-spelling)"),
    ("वन",    None, None, ["b", "a", "n"], False, "ban (व->b)"),
    ("नरेन",  None, None, ["n", "a", "r", "e", "n"], False, "naren (proper noun)"),
    ("कालेन", None, None, ["k", "a:", "l", "e", "n"], False, "ka:len (proper noun)"),

    # 6b. सिंह homograph
   ("सिंह", None, None, ["s", "i", "ng", "h", "a"], True, "singha (lion default retain; surname with a name-prev)"),
   ("सिंह", "राजाको", None, ["s", "i", "ng", "h", "a"], True, "singha (lion, genitive-prev retains)"),

    # 7. मै emphatic postposition (native review 2026-08-08): the host-final
    # schwa must drop at the मै join exactly as it does at मा/कै
    # (कानुनमा -> ka:nunma:, कानुनकै -> ka:nunkai, कानुनमै -> ka:nunmai).
    # The suffix keeps its own final vowel, so the joined word ends in a vowel
    # -> retain True.
    ("कानुनमै",   None, None, ["k", "a:", "n", "u", "n", "m", "ai"], True, "ka:nunmai (host न final drops)"),
    ("न्यूयोर्कमै", None, None, ["n", "y", "u", "y", "o", "r", "k", "m", "ai"], True, "nyu:yorkmai (host क final drops)"),
    ("देशमै",     None, None, ["d", "e", "s", "m", "ai"], True, "deshmai (host sh final drops)"),
    ("घरमै",      None, None, ["gh", "a", "r", "m", "ai"], True, "gharmai (liquid र retains peak)"),
    ("समयमै",     None, None, ["s", "a", "m", "a", "y", "a", "m", "ai"], True, "samayamai (liquid य retains peak)"),
    ("कानुनमा",   None, None, ["k", "a:", "n", "u", "n", "m", "a:"], True, "ka:nunma: (control, मा join)"),
    ("कानुनकै",   None, None, ["k", "a:", "n", "u", "n", "k", "ai"], True, "ka:nunkai (control, कै join)"),

    # 8. English -र्स loan coda (native review 2026-08-08): a word-final
    # र्+स (dead र + live dental स) is UNIQUE to English loans (nurse, masters,
    # computers, dollars); the final स is a coda -> DELETE. Native र्ष (वर्ष,
    # कर्ष) is untouched.
    ("नर्स",      None, None, ["n", "a", "r", "s"], False, "nars (nurse, coda स)"),
    ("मास्टर्स",  None, None, ["m", "a:", "s", "T", "a", "r", "s"], False, "maastars (masters, coda स)"),
    ("कम्प्युटर्स", None, None, ["k", "a", "m", "p", "y", "u", "T", "a", "r", "s"], False, "kamphyuTars (computers, coda स)"),
    ("डलर्स",     None, None, ["D", "a", "l", "a", "r", "s"], False, "Dalars (dollars, coda स)"),
    ("कोर्स",     None, None, ["k", "o", "r", "s"], False, "kors (course, coda स)"),
    ("वर्ष",      None, None, ["b", "a", "r", "s", "a"], True, "barsa (native र्ष, RETAIN — control)"),
    ("कर्ष",      None, None, ["k", "a", "r", "s", "a"], True, "karsa (native र्ष, RETAIN — control)"),

    # 9. रत compound suffix (native review 2026-08-08): "engaged in" suffix —
    # the HOST's final schwa drops at the join (अध्ययनरत -> adhyayanrat).
    # कसरत (Arabic loan) also drops -> kasrat. अनवरत (Tatsama, रत is part of
    # the stem) is excluded and keeps its schwas -> anavarat.
    ("अध्ययनरत", None, None, ["a", "dh", "y", "a", "y", "a", "n", "r", "a", "t"], False, "adhyayanrat (न closes before रत)"),
    ("कसरत",    None, None, ["k", "a", "s", "r", "a", "t"], False, "kasrat (Arabic loan, स-र closes)"),
    ("अनवरत",   None, None, ["a", "n", "a", "b", "a", "r", "a", "t"], False, "anabarat (Tatsama, रत in stem — protected; व=b gold ruling 2026-09-12)"),
    ("भारत",    None, None, ["bh", "a:", "r", "a", "t"], False, "bhaarat (proper noun, रत not suffix — control)"),

    # 10. -ता abstract-noun suffix (native review 2026-08-08): the HOST keeps
    # its final peak when live-final (glide य, conjunct, aspirate) and only
    # closes when dead-final. लोकप्रियता -> lokpriyata (य peak, क coda).
    ("लोकप्रियता", None, None, ["l", "o", "k", "p", "r", "i", "y", "a", "t", "a:"], True, "lokpriyata (लोक क closes, य peak)"),
    ("लोकप्रिय",  None, None, ["l", "o", "k", "p", "r", "i", "y", "a"], True, "lokpriya (compound join)"),
    ("प्रियता",   None, None, ["p", "r", "i", "y", "a", "t", "a:"], True, "priyata (य peak retained)"),
    ("सक्रियता",  None, None, ["s", "a", "k", "r", "i", "y", "a", "t", "a:"], True, "sakriyata (य peak retained)"),
    ("प्रतिबद्धता", None, None, ["p", "r", "a", "t", "i", "b", "a", "d", "dh", "a", "t", "a:"], True, "pratibaddhata (conjunct-final peak retained)"),
    ("तीव्रता",   None, None, ["t", "i", "b", "r", "a", "t", "a:"], True, "ti:v rata (र peak retained)"),
    ("वैधानिकता", None, None, ["b", "ai", "dh", "a:", "n", "i", "k", "t", "a:"], True, "baidha:nikta (dead क closes)"),
    ("मौलिकता",   None, None, ["m", "au", "l", "i", "k", "t", "a:"], True, "maulikta (dead क closes)"),
    ("गतिशीलता",  None, None, ["g", "a", "t", "i", "s", "i", "l", "t", "a:"], True, "gatishi:lta (dead ल closes)"),

    # 11. Number-compound host (native review 2026-08-08): the prefix keeps its
    # peak when live standalone — बहत्तर -> bahattar (ब single live C keeps its
    # /a/), NOT bhattar. Dead-final prefixes still close (एकहत्तर -> ekhattar).
    ("बहत्तर",   None, None, ["b", "a", "h", "a", "t", "t", "a", "r"], False, "bahattar (ब keeps peak)"),
    ("एकहत्तर",  None, None, ["e", "k", "h", "a", "t", "t", "a", "r"], False, "ekhattar (क coda closes)"),
    ("सतहत्तर",  None, None, ["s", "a", "t", "h", "a", "t", "t", "a", "r"], False, "sathattar (त coda closes)"),
    ("त्रिहत्तर", None, None, ["t", "r", "i", "h", "a", "t", "t", "a", "r"], False, "trihattar (vowel-final host)"),
    ("चौहत्तर",  None, None, ["c", "au", "h", "a", "t", "t", "a", "r"], False, "chauhattar (vowel-final host)"),

    # 12. English -न्स loan coda (native review 2026-08-08): word-final न्+स
    # is UNIQUE to English loans (-ence/-ance/-ense/-ns); the final स is a
    # coda -> DELETE. Native words use anusvara ं (हंस) instead.
    ("इन्टेलिजेन्स", None, None, ["i", "n", "T", "e", "l", "i", "j", "e", "n", "s"], False, "intelijens (intelligence, coda स)"),
    ("एम्बुलेन्स", None, None, ["e", "m", "b", "u", "l", "e", "n", "s"], False, "ambulens (ambulance, coda स)"),
    ("लाइसेन्स",  None, None, ["l", "a:", "i", "s", "e", "n", "s"], False, "laisens (licence, coda स; Option A: ा+इ = a: i)"),
    ("डान्स",     None, None, ["D", "a:", "n", "s"], False, "Da:ns (dance, coda स)"),
    ("कन्फरेन्स", None, None, ["k", "a", "n", "ph", "a", "r", "e", "n", "s"], False, "kanpharens (conference, coda स)"),
    ("हंस",       None, None, ["h", "a", "m", "s"], False, "hams (native anusvara — canonical m before non-stop)"),
    ("संस्कृति",  None, None, ["s", "a", "n", "s", "k", "ri", "t", "i"], False, "sanskriti (2026-09-10 per-word ruling: n)"),

    # 13. -वाद/-वादी suffix (native review 2026-08-08): the "-ism/-ist" suffix
    # onset व is ALWAYS /b/ (राष्ट्रवाद -> raaStrabad, not the accidental /v/
    # from a "रवा/जवा" Perso-Arabic root match). Root lexemes where वाद is the
    # "speech/word" root (अपवाद -> apabad) keep the host-final schwa.
    ("राष्ट्रवाद", None, None, ["r", "a:", "s", "T", "r", "a", "b", "a:", "d"], False, "raaStrabad (-ism suffix, व->b)"),
    ("राष्ट्रवादी", None, None, ["r", "a:", "s", "T", "r", "a", "b", "a:", "d", "i"], False, "raaStrabadii (-ism suffix, व->b; conjunct host राष्ट्र keeps its peak like राष्ट्रवाद)"),
    ("समाजवाद",  None, None, ["s", "a", "m", "a:", "j", "b", "a:", "d"], False, "samaajbad (-ism suffix, ज closes, व->b)"),
    ("हिन्दुत्ववादी", None, None, ["h", "i", "n", "d", "u", "t", "w", "a", "b", "a:", "d", "i"], False, "hindutvavaadii (-ism suffix, व->b)"),
    ("अपवाद",    None, None, ["a", "p", "a", "b", "a:", "d"], False, "apabad (root वाद, प keeps schwa)"),
    ("विवाद",    None, None, ["b", "i", "b", "a:", "d"], False, "bibad (root वाद)"),
    ("अनुवाद",   None, None, ["a", "n", "u", "b", "a:", "d"], False, "anubad (root वाद)"),
    ("धन्यवाद",  None, None, ["dh", "a", "n", "y", "a", "b", "a:", "d"], False, "dhanyabad (root वाद)"),
    ("ध्रुव",     None, None, ["dh", "r", "u", "b"], False, "dhruv -> dhrub (default व->b, native-confirmed)"),

    # 14. English loan codas/diphthongs (native review 2026-08-08, कपिलवस्तु
    # news text): GENERAL rule — word-final र्ट/न्ट/ल्ड/स्ट (dead र/न/ल/स +
    # retroflex ट/ड) is loan-unique (native uses dental त/द: र्त/न्त/ल्द/स्त)
    # -> final ट/ड is a coda. मोटरसाइकल/सेकेन्ड/माइन्ड stay curated (न्ड is
    # excluded — native झुन्ड; ण्ड also native). Native controls preserve schwa.
    ("मोटरसाइकल", None, None, ["m", "o", "T", "a", "r", "s", "a:", "i", "k", "a", "l"], False, "moTarsaikal (motorcycle, ा+इ = a: i — Option A)"),
    ("सेकेन्ड",  None, None, ["s", "e", "k", "e", "n", "D"], False, "sekend (second, न्ड coda — curated)"),
    ("माइन्ड",   None, None, ["m", "a:", "i", "n", "D"], False, "mainD (mind, न्ड coda + ा+इ = a: i — curated)"),
    ("रिसोर्ट",  None, None, ["r", "i", "s", "o", "r", "T"], False, "risorT (resort, र्ट coda — general rule)"),
    ("कोर्ट",    None, None, ["k", "o", "r", "T"], False, "korT (court, र्ट coda)"),
    ("स्पोर्ट",  None, None, ["s", "p", "o", "r", "T"], False, "sporT (sport, र्ट coda)"),
    ("डकुमेन्ट", None, None, ["D", "a", "k", "u", "m", "e", "n", "T"], False, "DakumeNT (document, न्ट coda)"),
    ("अपार्टमेन्ट", None, None, ["a", "p", "a:", "r", "T", "m", "e", "n", "T"], False, "apa:rTmeNT (apartment, न्ट coda; Gold 2026-09-15 drops the ट schwa)"),
    ("चाइल्ड",  None, None, ["c", "a:", "i", "l", "D"], False, "cailD (child, ल्ड coda + ा+इ = a: i)"),
    ("गोल्ड",    None, None, ["g", "o", "l", "D"], False, "golD (gold, ल्ड coda)"),
    ("गोल्डकोस्ट", None, None, ["g", "o", "l", "D", "a", "k", "o", "s", "T"], False, "golDakosT (Gold Coast, स्ट coda)"),
    ("कम्युनिस्ट", None, None, ["k", "a", "m", "y", "u", "n", "i", "s", "T"], False, "kamyunisT (communist, स्ट coda)"),
    ("असिस्ट",   None, None, ["a", "s", "i", "s", "T"], False, "asisT (assist, स्ट coda)"),
    ("झुन्ड",    None, None, ["jh", "u", "n", "D", "a"], True, "jhuNDa (native न्ड — control, keeps schwa)"),
    ("खण्ड",     None, None, ["kh", "a", "N", "D", "a"], True, "khaNDa (native ण्ड — control, keeps schwa)"),
    ("शान्त",    None, None, ["s", "a:", "n", "t", "a"], True, "sha:nta (native न्त — control, keeps schwa)"),
    ("अर्थ",     None, None, ["a", "r", "th", "a"], True, "artha (native र्त — control, keeps schwa)"),
    ("वस्तु",    None, None, ["b", "a", "s", "t", "u"], False, "vastu (native स्त — control, no conjunct coda)"),

    # 15. -म्स loan coda (native review 2026-08-08, हर्मुज text): word-final
    # म्+स is loan-unique (native uses anusvara ं before स) -> टाइम्स -> Taims.
    # General rule. Also: inflected loan-coda hosts drop the join schwa
    # (नर्सको -> narsko, लाइसेन्सका -> laisenska:). The ा+इ stays TWO vowels
    # a: i in every position (Option A 2026-09-15 repealed the ai coalescence).
    ("टाइम्स",   None, None, ["T", "a:", "i", "m", "s"], False, "Taims (Times, म्स coda + ा+इ = a: i)"),
    ("गेम्स",    None, None, ["g", "e", "m", "s"], False, "gems (games, म्स coda)"),
    ("ड्रिम्स",  None, None, ["D", "r", "i", "m", "s"], False, "Dr i ms (dreams, म्स coda)"),
    ("टाइम्सले", None, None, ["T", "a:", "i", "m", "s", "l", "e"], True, "Taimsle (Times+ले, a: i + coda inflected)"),
    ("लाइसेन्सका", None, None, ["l", "a:", "i", "s", "e", "n", "s", "k", "a:"], True, "laisenska: (licence+का, a: i + coda inflected)"),
    ("नर्सको",   None, None, ["n", "a", "r", "s", "k", "o"], True, "narsko (nurse+को, coda at join)"),
    ("मास्टर्सको", None, None, ["m", "a:", "s", "T", "a", "r", "s", "k", "o"], True, "maastarsko (masters+को, coda at join)"),
    ("गोल्डकोस्टमा", None, None, ["g", "o", "l", "D", "a", "k", "o", "s", "T", "m", "a:"], True, "golDakosTma: (Gold Coast+मा, coda at join)"),
    ("हंस",      None, None, ["h", "a", "m", "s"], False, "hams (native anusvara — canonical m before non-stop)"),
    ("संस्कार",  None, None, ["s", "a", "n", "s", "k", "a:", "r"], False, "sanska:r (2026-09-10 per-word ruling: n)"),

    # 16. र्ड loan coda (native review 2026-08-08, एआई text): word-final र्+ड
    # (retroflex) is loan-unique (native uses र्द dental) -> Stanford, Ford,
    # card, guard delete the final ड. डिपमाइन्ड (DeepMind) is curated (न्ड
    # excluded from the general rule); its ा+इ is a: i (Option A 2026-09-15).
    ("स्ट्यानफोर्ड", None, None, ["s", "T", "y", "a:", "n", "a", "ph", "o", "r", "D"], False, "sTy:anaphorD (Stanford, र्ड coda)"),
    ("फोर्ड",    None, None, ["ph", "o", "r", "D"], False, "phorD (Ford, र्ड coda)"),
    ("कार्ड",    None, None, ["k", "a:", "r", "D"], False, "ka:rD (card, र्ड coda)"),
    ("गार्ड",    None, None, ["g", "a:", "r", "D"], False, "ga:rD (guard, र्ड coda)"),
    ("पासवर्ड",  None, None, ["p", "a:", "s", "w", "a", "r", "D"], False, "pa:sward (password: स closes, व->w, र्ड coda; 2026-08-09)"),
    ("डिपमाइन्ड", None, None, ["D", "i", "p", "m", "a:", "i", "n", "D"], False, "DipmainD (DeepMind, curated न्ड + ा+इ = a: i; 2026-09-07 (प,म) loan cluster closes डिप before माइन्ड)"),
    ("विश्वर्द", None, None, ["b", "i", "s", "w", "a", "r", "d", "a"], True, "bishwarda (native र्द — control; श्व->w)"),
    ("अर्द्ध",   None, None, ["a", "r", "d", "dh", "a"], True, "arddha (native र्द — control)"),
]


@pytest.mark.parametrize("word,prev,nxt,expected,retain,note", CASES)
def test_review_fixes(word, prev, nxt, expected, retain, note):
    toks, tags, br, ret, src = lx.process(word, prev=prev, nxt=nxt)
    assert toks == expected, f"{note}: {word} expected {expected}, got {toks}"
    assert ret == retain, f"{note}: {word} expected retain={retain}, got {ret}"


def test_batch4_native_corrections():
    lx = _lex.default()
    cases = {
        'बंगलादेश': ['b', 'a', 'ng', 'l', 'a:', 'd', 'e', 's'],
        'परराष्ट्र': ['p', 'a', 'r', 'a', 'r', 'a:', 's', 'T', 'r', 'a'],
    }
    fails = []
    for w, want in cases.items():
        got = lx.process(w)[0]
        if got != want:
            fails.append('%s: got %s, expected %s' % (w, got, want))
    assert not fails, 'Batch-4 native corrections failed: %s' % fails


def test_batch5_native_corrections():
    lx = _lex.default()
    cases = {
        'संक्रमणकालीन': ['s','a','ng','k','r','a','m','a','N','k','a:','l','i','n'],
        'उम्मेदवार': ['u','m','m','e','d','w','a:','r'],
    }
    fails = []
    for w, want in cases.items():
        got = lx.process(w)[0]
        if got != want:
            fails.append('%s: got %s, expected %s' % (w, got, want))
    assert not fails, 'Batch-5 native corrections failed: %s' % fails

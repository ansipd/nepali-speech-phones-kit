# -*- coding: utf-8 -*-
"""
tests/test_f2_compound_family.py
=====================================================================
2026-09-04 — F2 curated compound second-elements (user-ruled families).

Native rulings (user, 2026-09-04): कुनै दोस्रो तत्वले host को schwa बन्द
गर्छ — खोर, घोर, फल, स्थल, थाप, छेक, गढी, चर्या, धुप, तीर्थ, वृक्ष, शील,
पर्छ, हरा, राज, गायक, गार्ड, जसो close the host; शेर/सेन ALSO delete
their own final schwa (शमशेर sham-sher, भीमसेन bhim-sen, होसेन hose-n);
राज keeps the HOST's own lexical vowel (owner re-audit 2026-12-05):
गहत→gahat + राज = gahatraj, पदम→padam + राज = padamraj, but युव→yuba
+ राज = yubaraj and नव→naba + राज = nabaraj; धनगढी = dhan-gadhi.

Families deliberately NOT added (deferred / already correct):
- तन्त्र (गणतन्त्र RETAINS internal schwa), बद्ध (host schwa already
  kept), मान (mixed: तापमान closes, सरसामान/वर्तमान keep), दत्त
  (mixed: केशवदत्त drops, निमदत्त keeps), गरी (pending ruling).
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

import unittest
from nspc import phonemize_word


def phones(w):
    return phonemize_word(w)["phones"]


class F2GoldTargets(unittest.TestCase):
    """Every word from audit/gold_derived_fixed_words.tsv that the F2
    element set fixes — engine output must equal the Gold phones."""

    def test_khor_ghor(self):
        self.assertEqual(phones("हाडखोर"), "h a: D kh o r")
        self.assertEqual(phones("घनघोर"), "gh a n gh o r")

    def test_phal(self):
        # छलफल family — the flagship case (multiple inflections)
        self.assertEqual(phones("छलफल"), "ch a l ph a l")
        self.assertEqual(phones("छलफलमा"), "ch a l ph a l m a:")
        self.assertEqual(phones("छलफलले"), "ch a l ph a l l e")
        self.assertEqual(phones("छलफलका"), "ch a l ph a l k a:")
        self.assertEqual(phones("छलफलप्रति"), "ch a l ph a l p r a t i")
        self.assertEqual(phones("असफल"), "a s ph a l")          # control
        self.assertEqual(phones("सफल"), "s a ph a l")           # control

    def test_sthal(self):
        self.assertEqual(phones("जलस्थल"), "j a l s th a l")
        self.assertEqual(phones("विमानस्थल"), "b i m a: n s th a l")
        self.assertEqual(phones("स्थल"), "s th a l")             # control

    def test_thap_chhek_gadhi(self):
        self.assertEqual(phones("हानथाप"), "h a: n th a: p")
        self.assertEqual(phones("थुनछेक"), "th u n ch e k")
        self.assertEqual(phones("गमगढी"), "g a m g a Dh i")
        self.assertEqual(phones("धनगढी"), "dh a n g a Dh i")   # user-ruled

    def test_charya_dhup_tirtha_vriksha(self):
        self.assertEqual(phones("दिनचर्या"), "d i n c a r y a:")
        self.assertEqual(phones("दौडधुप"), "d au D dh u p")
        self.assertEqual(phones("राजतीर्थ"), "r a: j t i r th a")
        self.assertEqual(phones("राजवृक्ष"), "r a: j b ri ch y a")

    def test_shil(self):
        self.assertEqual(phones("संवेदनशील"), "s a m b e d a n s i l")
        self.assertEqual(phones("विवेकशील"), "b i b e k s i l")
        self.assertEqual(phones("उद्यमशीलता"), "u d y a m s i l t a:")
        self.assertEqual(phones("सुशील"), "s u s i l")          # control

    def test_parchha_hara(self):
        self.assertEqual(phones("भरपर्छ"), "bh a r p a r ch a")
        self.assertEqual(phones("बेलहरा"), "b e l h a r a:")

    def test_raj(self):
        # OWNER RE-AUDIT 2026-12-05: राज keeps the HOST's own lexical vowel.
        # गहत/पदम are independent words with no final schwa -> gahat/padam.
        self.assertEqual(phones("पदमराज"), "p a d a m r a: j")
        self.assertEqual(phones("गहतराज"), "g a h a t r a: j")
        # युव is bound (no standalone meaning) but pronounced yuba; नव is
        # naba. Both keep the host vowel: yubaraj / nabaraj.
        self.assertEqual(phones("युवराज"), "y u b a r a: j")
        self.assertEqual(phones("नवराज"), "n a b a r a: j")

    def test_gayak_gard_jaso(self):
        self.assertEqual(phones("पपगायक"), "p a p g a: y a k")
        self.assertEqual(phones("रेडगार्ड"), "r e D g a: r D")
        self.assertEqual(phones("दिनजसो"), "d i n j a s o")

    def test_sher_sen_final_delete(self):
        # शेर/सेन additionally DELETE their own final schwa
        self.assertEqual(phones("शमशेर"), "s a m s e r")
        self.assertEqual(phones("भीमसेन"), "bh i m s e n")
        self.assertEqual(phones("मंगलसेन"), "m a ng g a l s e n")
        self.assertEqual(phones("होसेन"), "h o s e n")           # user-ruled
        self.assertEqual(phones("हुसेन"), "h u s e n")


class F2Guards(unittest.TestCase):
    """Words that must NOT be touched by the F2 element rules."""

    def test_deferred_families_unchanged(self):
        # तन्त्र internal schwa RETAINS
        self.assertEqual(phones("गणतन्त्र"), "g a N a t a n t r a")
        # बद्ध host schwa keeps
        self.assertEqual(phones("आबद्ध"), "a: b a d dh a")
        self.assertEqual(phones("सम्बद्ध"), "s a m b a d dh a")
        # मान mixed family untouched
        self.assertEqual(phones("सरसामान"), "s a r s a: m a: n")
        self.assertEqual(phones("वर्तमान"), "b a r t a m a: n")
        # दत्त mixed family untouched
        self.assertEqual(phones("केशवदत्त"), "k e s a b d a t t a")
        self.assertEqual(phones("निमदत्त"), "n i m d a t t a")

    def test_verb_parchha_family_unchanged(self):
        # pinned post-loop (probe-verified 2026-09-04):
        self.assertEqual(phones("गर्नुपर्छ"),
                         "g a r n u p a r ch a")
        self.assertEqual(phones("हुनुपर्छ"),
                         "h u n u p a r ch a")

    def test_gari_family(self):
        """2026-09-04 native ruling: खासगरी = khas-ga-ri (host closes).
        Same for the demonstrative गरी adverbs; verbal गर्+ई gerunds and
        गर्नु-inflections keep their shape (host guards)."""
        self.assertEqual(phones("खासगरी"), "kh a: s a g a r i")
        self.assertEqual(phones("यसैगरी"), "y a s ai g a r i")
        self.assertEqual(phones("त्यसैगरी"), "t y a s ai g a r i")
        self.assertEqual(phones("यस्तैगरी"), "y a s t ai g a r i")
        self.assertEqual(phones("विशेषगरी"), "b i s e s g a r i")
        # verbal hosts (गर् + gerund ई) keep their shape
        self.assertEqual(phones("हुनेगरी"), "h u n e g a r i")
        self.assertEqual(phones("गर्नेगरी"), "g a r n e g a r i")
        # गर्नु participle inflections are NOT गरी compounds
        self.assertEqual(phones("गरीएको"), "g a r i e k o")
        self.assertEqual(phones("गरीरहेको"), "g a r i r a h e k o")
        # city adjectives नगरी/नागरीक/महानगरीय unchanged
        self.assertEqual(phones("नगरी"), "n a g a r i")
        self.assertEqual(phones("नागरीक"), "n a: g a r i k")
        self.assertEqual(phones("महानगरीय"), "m a h a: n a g a r i y a")

    def test_sen_single_root_open(self):
        # bare सेन is a surname/noun, not a verb-negative: the single-onset
        # -ेन guard deletes the final schwa (Silver: सेन = s e n). The old
        # pin enforced the pre-merge verb-negative retain behaviour.
        self.assertEqual(phones("सेन"), "s e n")

    def test_khasto_unchanged(self):
        # खासगरी/यसैगरी pending user ruling — must stay OLD (open)
        self.assertNotEqual(phones("खासगरी")[-1], "a:")


if __name__ == "__main__":
    unittest.main()

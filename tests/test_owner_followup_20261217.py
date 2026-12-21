# -*- coding: utf-8 -*-
"""Owner followup 2026-12-17: compound suffixes, c+l guard, long-token joins,
and resolution of the 67 pending strict-review HOLDs.

Owner rulings applied:
  * -हीन/-विहीन, रत्न, -देव are host-preserving compound suffixes
    (registering them in _COMPOUND_SUFFIXES deletes the junction /a/).
  * c+l schwa deletion: नचलाउन / कामचलाउ keep the च onset schwa.
  * long-token segmenter: धाम/वर्थ/दुत/जी/ज्यू/ज्यु joins.
  * Silver is cross-check only; resolve_findings_auto.py never rewrites it
    without an explicit --apply-silver opt-in.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import rules as R  # noqa: E402
from nspc.core.text import phonemize_text, phonemize_word  # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
EXT = os.path.join(ROOT, "data", "gold", "gold_extended.tsv")


def _tokens(word):
    return " ".join(phonemize_word(word)["phones"].split())


def _rule_tokens(word):
    return " ".join(R.segment(word)[0])


def _rows(path):
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        rs = [ln.rstrip("\r\n").split("\t") for ln in fh if ln.strip()]
    return rs[0], rs[1:]


OWNER_SUFFIX_EXAMPLES = {
    "सेनरत्न": "s e n r a t n a",
    "सेनरत्नले": "s e n r a t n a l e",
    "सहयोगहीन": "s a h a y o g h i n",
    "आख्यानहीन": "a: kh y a: n h i n",
    "आतंकहीन": "a: t a ng k h i n",
    "प्रकाशहीन": "p r a k a: s h i n",
    "विज्ञापनहीन": "b i g y a: p a n h i n",
    "इन्टरनेटविहीन": "i n T a r n e T b i h i n",
    "दृष्टिकोणविहीन": "d ri s T i k o N b i h i n",
    "बजारविहीन": "b a j a: r b i h i n",
    "श्रमविहीन": "s r a m b i h i n",
    "दिपेशरत्न": "d i p e s r a t n a",
    "प्रसुनरत्न": "p r a s u n r a t n a",
    "गोविंददेव": "g o b i n d d e b",
    "राजदूतविहीन": "r a: j d u t b i h i n",
    "रामदेव": "r a: m d e b",
}

LONG_TOKEN_EXAMPLES = {
    "जनकपुरधाम": "j a n a k p u r dh a: m",
    "नेटवर्थ": "n e T b a r th a",
    "राजदुत": "r a: j d u t",
    "राजदुतज्युहरु": "r a: j d u t j y u h a r u",
    "मदनज्यु": "m a d a n j y u",
    "मेयरज्यु": "m e y a r j y u",
}

C_L_EXAMPLES = {
    "नचलाउन": "n a c a l a: u n a",
    "नचलाउने": "n a c a l a: u n e",
    "नचलाइकन": "n a c a l a: i k a n a",
    "कामचलाउ": "k a: m a c a l a: u",
    "बचलाउ": "b a c a l a: u",
    # coda च before ल (virama / matra / nasal before it) still closes
    "पाँचलाख": "p a:~ c l a: kh",
    "टर्चलाइट": "T a r c l a: i T",
    "खर्चलाइ": "kh a r c l a: i",
}


def test_owner_suffix_examples_exact():
    for w, want in OWNER_SUFFIX_EXAMPLES.items():
        assert _tokens(w) == want, (w, _tokens(w), want)


def test_suffix_registrations_present():
    for suf in ("हीन", "विहीन", "रत्न", "देव", "धाम", "वर्थ", "दुत",
                "ज्यू", "ज्यु"):
        assert suf in R._COMPOUND_SUFFIXES, suf
    # जी stays out: Gold सहजीकर्ता must keep the सहज /a/
    assert "जी" not in R._COMPOUND_SUFFIXES
    assert _tokens("सहजीकर्ता") == "s a h a j i k a r t a:"


def test_long_token_examples_exact():
    for w, want in LONG_TOKEN_EXAMPLES.items():
        assert _rule_tokens(w) == want, (w, _rule_tokens(w), want)
        # not every honorific name is pinned; the rule itself must produce it
        assert _tokens(w) == want, (w, _tokens(w), want)


def test_c_l_schwa_guard():
    for w, want in C_L_EXAMPLES.items():
        assert _rule_tokens(w) == want, (w, _rule_tokens(w), want)
    for w in ("नचलाउन", "नचलाउने", "नचलाइकन", "कामचलाउ", "बचलाउ"):
        assert _tokens(w) == C_L_EXAMPLES[w], (w, _tokens(w))


def test_silver_is_not_rewritten_by_routine_resolver(tmp_path):
    src = io.open(os.path.join(ROOT, "tools", "resolve_findings_auto.py"),
                  encoding="utf-8").read()
    assert "--apply-silver" in src
    assert "if fixes and args.apply_silver:" in src

    # The canonical unattended runner must not turn archived Silver into Gold.
    import hashlib
    import subprocess
    import sys
    silver = os.path.join(ROOT, "data", "gold", "Google Gold.tsv")
    before = hashlib.sha256(io.open(silver, "rb").read()).hexdigest()
    corpus = os.path.join(ROOT, ".pytest_tmp", "silver_readonly_corpus.txt")
    os.makedirs(os.path.dirname(corpus), exist_ok=True)
    io.open(corpus, "w", encoding="utf-8").write("नगर\nअज्ञात\nकिताब\n")
    env = dict(os.environ, NSPC_DISABLE_NEURAL="1")
    res = subprocess.run([sys.executable,
                          os.path.join(ROOT, "tools", "forever_loop.py"),
                          "--once", "--resume-corpus", corpus,
                          "--run-dir", str(tmp_path / "isolated_readonly_run")],
                         cwd=ROOT, env=env, capture_output=True,
                         text=True, encoding="utf-8", timeout=120)
    assert res.returncode == 0, res.stderr
    after = hashlib.sha256(io.open(silver, "rb").read()).hexdigest()
    assert after == before
    safe = io.open(os.path.join(ROOT, "tools", "automation_review.py"),
                   encoding="utf-8").read()
    assert "Google Gold.tsv" not in safe


_GE_SUFFIX_ROWS = {
    "आख्यानहीन", "आतंकहीन", "प्रकाशहीन", "विज्ञापनहीन",
    "इन्टरनेटविहीन", "दृष्टिकोणविहीन", "बजारविहीन", "श्रमविहीन",
    "दिपेशरत्न", "प्रसुनरत्न", "गोविंददेव", "राजदूतविहीन",
}


def test_followup_review_ledger_decisions_in_extended():
    _, rows = _rows(EXT)
    idx = {r[0]: r[1] for r in rows}
    for w, want in OWNER_SUFFIX_EXAMPLES.items():
        if w in _GE_SUFFIX_ROWS:
            assert idx.get(w) == want, (w, idx.get(w), want)
    for w in ("राजदुतज्युहरु", "मदनज्यु", "मेयरज्यु"):
        assert idx.get(w) == LONG_TOKEN_EXAMPLES[w], (w, idx.get(w))
    # 67 pending words resolved: CORRUPT words absent, corrections present
    for w in ("हस्स", "अनुसन्धानक", "अन्तरलंगी", "ट्रेडडमिलमा", "त्यसनिम्ती",
              "देशप्रेमि", "राजगद्द", "रिजल्", "आलवा", "केवलन", "रूहर",
              "आन्दकुमार", "नेक्रविक्रम", "अभिभस्थित", "पेटकु", "पेटफम",
              "इन्डर्स", "भागभवेत्", "प्रतिशतजचि", "अचिभमेण्ट", "सरदर्दी",
              "राजभानीको", "पोष्टमर्टमको", "नामवलीमा", "रिटन्ड",
              "झक्शेर", "ठठेर", "बहुभत्तेर", "भूटेर", "राथेर", "जेनजीओ",
              "मिरेर"):
        assert w not in idx, w
    for w in ("राजधानीको", "भुटेर", "शरदचन्द्र"):
        assert w in idx, w
    # KEEP words are admitted with the engine reading
    for w in ("राजबल्लभको", "ट्रान्समीटर", "हुनअघिनै", "फ्लेक्सनरले",
              "बेजर्डे", "बेजर्डेसँगको", "बेनकेनस्टनले", "बेनकेन्स्टेनले",
              "ओलकप्रसाद", "कन्दकलाकुमारी", "नुसान्तारा", "कल्टवासेर",
              "किल्लेर", "जेननीहरू"):
        assert w in idx, w


def test_bramharaj_owner_suggestion():
    assert _tokens("ब्रम्हराज") == "b r a h m a r a: j"
    _, rows = _rows(EXT)
    idx = {r[0]: r[1] for r in rows}
    assert idx["ब्रम्हराज"] == "b r a h m a r a: j"


def test_followup_lexicon_census():
    data = []
    with io.open(LEX, encoding="utf-8-sig", newline="") as fh:
        for ln in fh:
            if not ln.strip() or ln.startswith("#"):
                continue
            q = ln.rstrip("\r\n").split("\t")
            if q and q[0] not in ("word",):
                data.append(q)
    assert len(data) == 14557, len(data)

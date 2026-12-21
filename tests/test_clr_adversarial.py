# -*- coding: utf-8 -*-
"""
tests/test_clr_adversarial.py — Deep adversarial validation of all existing
CLR cases (task 2026-08-02).

Covers the adversarial families A–S for all 29 task surfaces (registered CLR
roots + R8 stems + VERIFIED generic roots) AND the registered CLR surfaces:
    registered CLR: बस, तार, खोल, भर, झर, छुट, दल, बालेन, तिर
    R8 stems:        खेल, मान, दिन
    generic roots:   नाच, जित, हार, सोच, खोज, दौड, नाप, तौल, लुट, ठग,
                     बोल, लेख, सुन, रोक, मिल, भेट, राख

Each assertion runs the FULL engine pipeline (lexicon.process with prev/nxt)
exactly as cli._process_text does, so the tests prove token-local resolution:
repeated identical spellings in one sentence resolve independently.

Families encoded here:
  A  isolated defaults                     (all roots)
  B  clear imperative context              (tier-4 semantic classes)
  C  clear noun context (genitive prev)    (all roots)
  D  attached nominal morphology           (को/का/की/ले/लाई/मा/बाट/सँग/सित/कै/हरू)
  E  separate postpositions                (सम्म/देखि/तर्फ/विरुद्ध/पछि/बाट/सँग)
  F  extended adjective/adverb pairs       (राम्रो/राम्ररी, लामो/छिटो, ...)
  G  copular continuation (हो/छ/थियो/होइन)  incl. demonstrative-prev guard
  H  finite-verb-after                     (सुरु भयो, सकियो, लाग्यो, ...)
  I  location/direction classes            (यहाँ बस, घर तिर, नदी तार)
  J  demonstratives and numbers            (यो/त्यो/ती, दुई/एउटा)
  K  negated forms and negated imperatives (ननाच, नठग, ठग नगर)
  L  questions                             (के, कहाँ, ...?)
  M  punctuation boundaries                (!, , ; —)
  N  coordination                          (र conjunction)
  O  mixed occurrences in one sentence     (noun then verb)
  P  misleading evidence                   (बत्ती बालेन, शाहले दियो बालेन)
  Q  compounds                             (बसपार्क, खेलकुद, ...)
  R  R8 aux paths                          (सक्छु/पर्छ/चाहिन्छ)
  S  mixed-script                          (school -> स्कुल, dance, Balen)
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex
from nspc.core.normalize_text import tokenize_with_numbers as _tokenize


def _tok(word, prev=None, nxt=None):
    toks, _tags, br, ret, src = _lex.default().process(word, prev=prev, nxt=nxt)
    return "".join(toks), br, ret, src


def _sent(text):
    out = []
    toks = _tokenize(text)
    for i, t in enumerate(toks):
        if t["kind"] != "devanagari":
            continue
        prev = toks[i - 1]["surface"] if i > 0 and toks[i - 1]["kind"] == "devanagari" else None
        nxt = toks[i + 1]["surface"] if i + 1 < len(toks) and toks[i + 1]["kind"] == "devanagari" else None
        r, br, ret, src = _tok(t["surface"], prev=prev, nxt=nxt)
        out.append((t["surface"], r, br))
    return out


def _expect_tok(word, prev, nxt, want, note):
    got, _br, ret, _src = _tok(word, prev=prev, nxt=nxt)
    assert got == want, f"{note}: {word} (prev={prev}, nxt={nxt}) expected {want}, got {got}"


def _expect_ret(word, prev, nxt, want_ret, note):
    got, br, ret, src = _tok(word, prev=prev, nxt=nxt)
    assert ret == want_ret, f"{note}: {word} (prev={prev}, nxt={nxt}) retain expected {want_ret}, got {ret} ({br}/{src})"


def _expect_sent(text, expectations):
    got = _sent(text)
    assert len(got) == len(expectations), \
        f"{text}: token count {len(got)} != expected {len(expectations)} (full: {got})"
    for (surf, phones, _b), (exp_surf, exp_phones) in zip(got, expectations):
        assert surf == exp_surf, f"{text}: expected surface {exp_surf}, got {surf} (full: {got})"
        assert phones == exp_phones, \
            f"{text}: {surf} expected {exp_phones}, got {phones} (full: {got})"


# --- A. Isolated defaults (all 29 surfaces) --------------------------------
def test_a_isolated_all_29():
    cases = {
        "बस": "bas", "तार": "ta:r", "खोल": "khol", "भर": "bhar",
        "झर": "jhar", "छुट": "chuT", "दल": "dal", "बालेन": "ba:len",
        "तिर": "tira",
        "खेल": "khel", "मान": "ma:n", "दिन": "din",
        # Imperative-frequent stems default to the MIDDLE-POLITE imperative
        # when bare (register principle 2026-08-09): "only X -> middle-polite
        # Xa". This is the universal default for verb-only / imperative-heavy
        # stems (कुद कुदा, सोच सोचा, नाच नाचा, दौड दौडा, ...).
        # OWNER RULING 2026-12-05: isolated खोज is the NOUN khoj, the same
        # shape as the 2026-11-06 लुट ruling. The imperative is not lost:
        # `तिमी खोज` still RETAINS khoja (test_bc_context_matrix_all_29).
        "नाच": "na:ca", "जित": "jit", "हार": "ha:ra", "सोच": "soca",
        "खोज": "khoj", "दौड": "dauDa", "नाप": "na:pa", "तौल": "taula",
        # लुट — OWNER RULING 2026-11-06 (Daily Gold #5): "as a plain word"
        # is the NOUN luT, not the bare imperative luTa. The imperative is
        # NOT lost: test_bc_context_matrix_all_29 still asserts that
        # `तिमी लुट` RETAINS (luTa, branch C2-IMP), and `उसको लुट` DELETES.
        # Only the ISOLATED default moved, by the owner's ear — this is an
        # evidence update, not a test relaxed to match the engine.
        "लुट": "luT", "ठग": "Thag", "बोल": "bola", "लेख": "lekh",
        "सुन": "sun", "रोक": "roka", "मिल": "mila", "भेट": "bheTa",
        "राख": "ra:kha",
    }
    for w, want in cases.items():
        _expect_tok(w, None, None, want, f"A.isolated {w}")


# --- B/C. Cross product: genitive->DELETE, तिमी imperative->RETAIN ----------
def test_bc_context_matrix_all_29():
    # Genitive prev -> noun head -> DELETE (registered, R8, and generic).
    _expect_ret("बस", "उसको", None, False, "B.gen बस")
    _expect_ret("तार", "उसको", None, False, "B.gen तार")
    _expect_ret("खोल", "उसको", None, False, "B.gen खोल")
    _expect_ret("भर", "उसको", None, False, "B.gen भर")
    _expect_ret("झर", "उसको", None, False, "B.gen झर")
    _expect_ret("छुट", "उसको", None, False, "B.gen छुट")
    _expect_ret("दल", "उसको", None, False, "B.gen दल")
    _expect_ret("तिर", "धनुषको", "हरायो", False, "B.gen तिर (arrow)")
    _expect_ret("खेल", "उसको", None, False, "B.gen खेल")
    _expect_ret("मान", "उसको", None, False, "B.gen मान")
    _expect_ret("दिन", "उसको", None, False, "B.gen दिन")
    for w in ("नाच", "जित", "हार", "सोच", "खोज", "दौड", "नाप", "तौल",
              "लुट", "ठग", "बोल", "लेख", "सुन", "रोक", "मिल", "भेट", "राख"):
        _expect_ret(w, "उसको", None, False, f"B.gen {w}")
    # तिमी imperative -> RETAIN (R8 stems via R8 Rule 1, generic via classifier).
    for w in ("बस", "तार", "खोल", "भर", "झर", "छुट", "दल",
              "खेल", "मान", "दिन",
              "नाच", "जित", "हार", "सोच", "खोज", "दौड", "नाप", "तौल",
              "लुट", "ठग", "बोल", "लेख", "सुन", "रोक", "मिल", "भेट", "राख"):
        _expect_ret(w, "तिमी", None, True, f"B.imp {w}")


# --- D. Attached nominal morphology (all roots where it applies) ------------
def test_d_attached_morphology():
    # F-1 invariant (owner ruling 2026-09-19): a production-LIVE verb-stem host
    # KEEPS its inherent schwa before an oblique postposition (नाच -> na:ca:
    # नाचको -> na:cko). Owner ruling 2026-11-22 supersedes F-1 here: in
    # "उसको नाचको", नाच is a noun, not a production-live verb stem.
    # Production-dead stems still close (लेख/खेल/दिन/बस/तार).
    for stem, want in [("नाच", "na:cko"), ("सोच", "socako"),
                       ("दौड", "dauDako"),
                       ("लेख", "lekhko"), ("खेल", "khelko"), ("दिन", "dinko"),
                       ("बस", "basko"), ("तार", "ta:rko")]:
        _expect_tok(stem + "को", "उसको", None, want,
                    f"D.attach {stem}को -> {want} (noun phrase)")
        # नाचको is now a governed noun override (retain=False); the other
        # F-1 hosts still keep their schwa (retain=True).
        _expect_ret(stem + "को", "उसको", None, stem != "नाच",
                    f"D.attach {stem}को retain")


# --- E. Separate postpositions (nominal head -> DELETE) ---------------------
def test_e_separate_postpositions():
    _expect_ret("खेल", None, "सम्म", False, "E खेल सम्म")
    _expect_ret("बस", None, "देखि", False, "E बस देखि")
    _expect_ret("नाच", None, "तर्फ", False, "E नाच तर्फ")
    _expect_ret("तार", None, "विरुद्ध", False, "E तार विरुद्ध")
    _expect_ret("खोल", None, "सम्म", False, "E खोल सम्म")
    _expect_ret("दल", None, "पछि", False, "E दल पछि")
    _expect_ret("बस", None, "बाट", False, "E बस बाट")
    _expect_ret("खेल", None, "सँग", False, "E खेल सँग")


# --- F. Extended adjective/adverb pairs (adjective noun / adverb imperative) -
def test_f_adjective_adverb_pairs():
    # adjective -> noun head DELETE
    _expect_tok("सोच", "राम्रो", None, "soc", "F राम्रो सोच -> soc")
    _expect_tok("दौड", "लामो", None, "dauD", "F लामो दौड -> dauD")
    _expect_tok("हार", "ठूलो", None, "ha:r", "F ठूलो हार -> ha:r")
    _expect_tok("नाच", "सानो", None, "na:c", "F सानो नाच -> na:c")
    _expect_tok("लेख", "नयाँ", None, "lekh", "F नयाँ लेख -> lekh")
    _expect_tok("लेख", "पुरानो", None, "lekh", "F पुरानो लेख -> lekh")
    _expect_tok("खेल", "राम्रो", None, "khel", "F राम्रो खेल -> khel")
    _expect_tok("बस", "राम्रो", None, "bas", "F राम्रो बस -> bas (CLR adjective blocker)")
    _expect_tok("तार", "राम्रो", None, "ta:r", "F राम्रो तार -> ta:r")
    _expect_tok("खोल", "राम्रो", None, "khol", "F राम्रो खोल -> khol")
    # adverbial modifier -> imperative RETAIN
    _expect_tok("सोच", "राम्ररी", None, "soca", "F राम्ररी सोच -> soca")
    _expect_tok("दौड", "छिटो", None, "dauDa", "F छिटो दौड -> dauDa")
    _expect_tok("नाच", "बिस्तारै", None, "na:ca", "F बिस्तारै नाच -> na:ca")
    _expect_tok("तौल", "ठीकसँग", None, "taula", "F ठीकसँग तौल -> taula")
    _expect_tok("भर", "पूरै", None, "bhara", "F पूरै भर -> bhara")
    _expect_tok("बस", "चुपचाप", None, "basa", "F चुपचाप बस -> basa")


# --- G. Copular continuation ------------------------------------------------
def test_g_copular_continuation():
    for stem in ("सोच", "दौड", "नाच", "लेख"):
        _expect_ret(stem, "यो", "हो", False, f"G यो {stem} हो")
        _expect_ret(stem, "यो", "छ", False, f"G यो {stem} छ")
        _expect_ret(stem, "यो", "थियो", False, f"G यो {stem} थियो")
        _expect_ret(stem, "यो", "होइन", False, f"G यो {stem} होइन")
    # R8 stems with demonstrative-prev + copula -> noun head DELETE (guard).
    _expect_tok("खेल", "यो", "छ", "khel", "G यो खेल छ -> khel (demonstrative guard)")
    _expect_tok("खेल", "त्यो", "छ", "khel", "G त्यो खेल छ -> khel")
    _expect_tok("मान", "यो", "छ", "ma:n", "G यो मान छ -> maan")
    _expect_tok("दिन", "यो", "छ", "din", "G यो दिन छ -> din")
    # ...but genuine verb-before-modal-aux stays RETAIN even with demonstrative
    # prev (demonstrative object: "can play this").
    _expect_tok("खेल", "यो", "सक्छु", "khela", "G यो खेल सक्छु -> khela (modal aux)")
    _expect_tok("दिन", "यो", "सक्छु", "dina", "G यो दिन सक्छु -> dina (modal aux)")


# --- H. Finite-verb-after (verb runs in first position) ---------------------
def test_h_finite_verb_after():
    _expect_tok("बस", "छिटो", "आयो", "bas", "H छिटो बस आयो -> bas")
    _expect_tok("दौड", None, "सुरु", "dauD", "H दौड सुरु भयो -> dauD")
    _expect_tok("खोज", None, "सकियो", "khoj", "H खोज सकियो -> khoj")
    _expect_tok("नाच", None, "राम्रो", "na:c", "H नाच राम्रो लाग्यो -> na:c")
    _expect_tok("ठग", None, "पक्राउ", "Thag", "H ठग पक्राउ पर्यो -> Thag")
    _expect_tok("तार", "बिजुलीको", "काटियो", "ta:r", "H तार काटियो -> ta:r")


# --- I. Location/direction classes ------------------------------------------
def test_i_location_direction():
    _expect_tok("बस", "यहाँ", None, "basa", "I यहाँ बस -> basa")
    _expect_tok("तार", "नदी", None, "ta:ra", "I नदी तार -> tara")
    _expect_tok("तिर", "घर", "जाऊ", "tira", "I घर तिर -> tira (postposition)")
    _expect_tok("तिर", "नदी", "गयो", "tira", "I नदी तिर -> tira")


# --- J. Demonstratives and numbers ------------------------------------------
def test_j_demonstratives_numbers():
    _expect_ret("खेल", "यो", "राम्रो", False, "J यो खेल राम्रो छ")
    _expect_ret("दल", "दुई", "मिले", False, "J दुई दल मिले")
    _expect_ret("लेख", "एउटा", "हेर", False, "J एउटा लेख हेर")
    _expect_ret("सोच", "त्यो", "राम्रो", False, "J त्यो सोच राम्रो छ")
    _expect_ret("दौड", "यो", "लामो", False, "J यो दौड लामो छ")
    _expect_ret("दिन", "ती", "हराए", False, "J ती दिन हराए")


# --- K. Negated forms and negated imperatives -------------------------------
def test_k_negated():
    _expect_tok("ननाच", None, None, "nana:c", "K ननाच (negative verb)")
    _expect_tok("नहार", None, None, "naha:r", "K नहार")
    _expect_tok("नठग", None, None, "naThag", "K नठग")
    _expect_tok("नदौड", None, None, "nadauDa", "K नदौड")
    _expect_tok("नबस", None, None, "nabasa", "K नबस (Gold default nabasa; तँ नबस nabas is rare/intimate)")
    # negated imperative: ठग नगर -> ठग noun + नगर imperative.
    _expect_tok("ठग", None, "नगर", "Thag", "K ठग नगर -> Thag (noun)")


# --- L. Questions -----------------------------------------------------------
def test_l_questions():
    _expect_tok("खेल", "तिमी", "राम्रो", "khela", "L तिमी खेल राम्रो? (mid-reg imp)")
    _expect_ret("खेल", "के", "हो", False, "L के यो खेल हो?")
    _expect_ret("दल", "कहाँ", "छ", False, "L दल कहाँ छ?")
    _expect_ret("सोच", "के", "सोच्यो", False, "L के सोच्यो?")


# --- M. Punctuation boundaries ----------------------------------------------
def test_m_punctuation():
    _expect_sent("खेल! छिटो नाच, हेर।", [
        ("खेल", "khel"), ("छिटो", "chiTo"), ("नाच", "na:c"), ("हेर", "hera"),
    ])
    _expect_sent("उसको सोच—राम्रो छ।", [
        ("उसको", "usko"), ("सोच", "soc"), ("राम्रो", "ra:mro"), ("छ", "cha"),
    ])


# --- N. Coordination --------------------------------------------------------
def test_n_coordination():
    # खेल हेर र पछि खेल। -> first खेल noun (object of हेर), second imperative.
    _expect_sent("खेल हेर र पछि खेल।", [
        ("खेल", "khel"), ("हेर", "hera"), ("र", "ra"), ("पछि", "pachi"),
        ("खेल", "khela"),
    ])
    # Natural Nepali: participle + verb (सोचेर कुद, सोचेर दौड) has no bare-stem
    # ambiguity — कुद here is the imperative verb, and the bare imperative
    # defaults to the MIDDLE-POLITE register (register principle 2026-08-09:
    # only कुद -> कुदा, त कुद -> कुद, तिमी कुद -> कुदा). काम गर। ("do work!")
    # exercises the same imperative-after-noun (-> गरा).
    _expect_sent("सोचेर कुद।", [("सोचेर", "socera"), ("कुद", "kuda")])
    _expect_sent("काम गर।", [("काम", "ka:m"), ("गर", "gara")])


# --- O. Mixed occurrences (independent token-local resolution) --------------
def test_o_mixed_occurrences():
    _expect_sent("उसको सोच सुनेर राम्ररी सोच।", [
        ("उसको", "usko"), ("सोच", "soc"), ("सुनेर", "sunera"), ("राम्ररी", "ra:mrri"),
        ("सोच", "soca"),
    ])
    _expect_sent("दौड हेरेर छिटो दौड।", [
        ("दौड", "dauD"), ("हेरेर", "herera"), ("छिटो", "chiTo"), ("दौड", "dauDa"),
    ])
    _expect_sent("बालेन शाहले बत्ती बालेन।", [
        ("बालेन", "ba:len"), ("शाहले", "sa:hle"), ("बत्ती", "batti"),
        ("बालेन", "ba:lena"),
    ])
    _expect_sent("तार काटेर नदी तार।", [
        ("तार", "ta:r"), ("काटेर", "ka:Tera"), ("नदी", "nadi"), ("तार", "ta:ra"),
    ])
    _expect_sent("किताबको खोल हटाएर किताब खोल।", [
        ("किताबको", "kita:bko"), ("खोल", "khol"), ("हटाएर", "haTa:era"),
        ("किताब", "kita:b"), ("खोल", "khola"),
    ])
    # V-O double: bare stem twice in a row (Phase-2 fix). Object noun before a
    # bare verb stem must DELETE its schwa; the sentence-final imperative keeps
    # it. Also V-O adjacency: bas-noun + bas-verb (bus / stay).
    _expect_sent("तिमी खेल खेल ।", [
        ("तिमी", "timi"), ("खेल", "khel"), ("खेल", "khela"),
    ])
    _expect_sent("बसबाट ओर्लेर यहाँ बस ।", [
        ("बसबाट", "basba:Ta"), ("ओर्लेर", "orlera"), ("यहाँ", "yaha:~"),
        ("बस", "basa"),
    ])


# --- P. Misleading evidence -------------------------------------------------
def test_p_misleading_evidence():
    # बालेन after proper-name evidence -> proper noun; as negated verb -> RETAIN.
    _expect_sent("मेयरले बत्ती बालेन।", [
        ("मेयरले", "meyarle"), ("बत्ती", "batti"), ("बालेन", "ba:lena"),
    ])
    _expect_sent("शाहले दियो बालेन।", [
        ("शाहले", "sa:hle"), ("दियो", "diyo"), ("बालेन", "ba:lena"),
    ])


# --- Q. Compounds (no standalone CLR leakage) -------------------------------
def test_q_compounds():
    # बसपार्कमा = bas-pa:rk-ma (native ruling 2026-09-03: loan पार्क join is
    # cluster-faithful; स keeps its dead-final state at the प onset). Pin
    # re-synced 2026-09-03 (loan-suffix gate fix): the R7 join now lands on
    # the conjunct-final क and drops the spurious schwa (was baspa:rkama:,
    # now baspa:rkma: — matching पार्कमा = pa:rkma:).
    _expect_sent("बसपार्कमा बस रुक्यो।", [
        ("बसपार्कमा", "baspa:rkma:"), ("बस", "bas"), ("रुक्यो", "rukyo"),
    ])
    _expect_sent("खेलकुद हेर।", [("खेलकुद", "khelkud"), ("हेर", "hera")])
    _expect_sent("लेखक आयो।", [("लेखक", "lekhak"), ("आयो", "a:yo")])
    _expect_sent("दौडधुप गर।", [("दौडधुप", "dauDdhup"), ("गर", "gara")])
    _expect_sent("सोचाइ राम्रो छ।", [
        ("सोचाइ", "soca:i"), ("राम्रो", "ra:mro"), ("छ", "cha"),
    ])
    _expect_sent("दलपति आयो।", [("दलपति", "dalpati"), ("आयो", "a:yo")])
    _expect_sent("तारजाली बनेको छ।", [
        ("तारजाली", "ta:rja:li"), ("बनेको", "baneko"), ("छ", "cha"),
    ])
    _expect_sent("नापजाँच भयो।", [("नापजाँच", "na:paja:~c"), ("भयो", "bhayo")])
    _expect_sent("तौलमेसिन मिल्यो।", [
        ("तौलमेसिन", "taulmesin"), ("मिल्यो", "milyo"),
    ])
    _expect_sent("खोजकर्ताले हेरे।", [("खोजकर्ताले", "khojkarta:le"), ("हेरे", "here")])


# --- R. R8 aux paths --------------------------------------------------------
def test_r_r8_aux_paths():
    _expect_tok("दिन", "तिमीलाई", "सक्छु", "dina", "R म तिमीलाई दिन सक्छु -> dina")
    _expect_tok("दिन", "तिमी", "सक्छौ", "dina", "R तिमी दिन सक्छौ -> dina")
    _expect_tok("मान", "उसले", "सक्छ", "ma:na", "R उसले मान सक्छ -> maana")
    _expect_tok("खेल", "म", "सक्छु", "khela", "R म खेल सक्छु -> khela")
    _expect_tok("दिन", None, "पर्यो", "dina", "R दिन पर्यो -> dina")
    _expect_tok("खेल", None, "चाहिन्छ", "khela", "R खेल चाहिन्छ -> khela")


# --- S. Mixed-script --------------------------------------------------------
def test_s_mixed_script():
    # Roman tokens are pre-converted to Devanagari by the pipeline
    # (tokenize_with_numbers), so the surfaces below are already normalized.
    _expect_sent("यो school राम्रो हो।", [
        ("यो", "yo"), ("स्कुल", "skul"), ("राम्रो", "ra:mro"), ("हो", "ho"),
    ])
    _expect_sent("नाच dance राम्रो छ।", [
        ("नाच", "na:c"), ("डान्स", "Da:ns"), ("राम्रो", "ra:mro"), ("छ", "cha"),
    ])


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("PASS:", name)
    print("ALL ADVERSARIAL CHECKS PASS.")

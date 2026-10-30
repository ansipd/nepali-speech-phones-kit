# -*- coding: utf-8 -*-
"""
tests/test_numbers.py
=========================================================================
Verify the Nepali number verbalization module (nspc.core.numbers) and its
integration into the sentence tokenizer (normalize_text.tokenize_with_numbers).

Native-validated expectations:
  - १ / 1      -> एक
  - 2026        -> दुई हजार छब्बिस   (year == count; no "बिस सय" form)
  - 1990        -> एक हजार नौ सय नब्बे  (standard math, no context)
  - 1990साल     -> उन्नाइस सय नब्बे साल (date context -> grouped by hundreds)
  - 12.5        -> बाह्र पोइन्ट पाँच  (modern point word)
  - 12.55       -> बाह्र पोइन्ट पाँच पाँच (fractional digits read individually)
  - 12.5 formal -> बाह्र दशमलव पाँच  (formal separator)
  - Devanagari digits १२.५ behave identically to ASCII 12.5
  - -15        -> माइनस पन्ध्र          (direct API: clean_numeric handles minus)
  - 1,50,000   -> एक लाख पचास हजार    (grouping separators consumed)
  - .5         -> शून्य पोइन्ट पाँच  (bare fraction -> शून्य)
  - 0.5        -> शून्य पोइन्ट पाँच  (leading zero accepted)
  - -१५ (deva)-> माइनस पन्ध्र          (direct API: Devanagari digits + minus)
  - 9849658494 / ९८४९६५८४९४ -> नौं आठ चार नौं छ पाँच आठ चार नौं चार
    (10-digit run starting with 9 -> mobile number, read digit-by-digit;
     bypasses all thousand/lakh/crore math)
  - १/२ / 1/2   -> एक बाइ दुई        (fraction: "a बाइ b", modern spoken)
  - 50% / ५०%    -> पचास प्रतिशत     (percentage symbol -> प्रतिशत)
"""
import sys, os

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import numbers as N
from nspc.core import normalize_text as T


def check(name, got, expected):
    ok = got == expected
    print("  %-22s -> %s   %s" % (name, " ".join(got), "OK" if ok else "FAIL (exp %s)" % " ".join(expected)))
    return ok


def main():
    fails = 0
    print("=== (Numbers) cardinal / year / decimal ===")

    fails += 0 if check("१", N.verbalize_int("१"), ["एक"]) else 1
    fails += 0 if check("1", N.verbalize_int("1"), ["एक"]) else 1
    fails += 0 if check("2026", N.verbalize_int("2026"), ["दुई", "हजार", "छब्बिस"]) else 1
    fails += 0 if check("1990 (no ctx)", N.verbalize_int("1990"),
                        ["एक", "हजार", "नौ", "सय", "नब्बे"]) else 1
    fails += 0 if check("1990 (date)", N.verbalize_int("1990", is_date=True),
                        ["उन्नाइस", "सय", "नब्बे"]) else 1
    fails += 0 if check("12.5", N.verbalize_decimal("12.5"),
                        ["बाह्र", "पोइन्ट", "पाँच"]) else 1
    fails += 0 if check("12.55", N.verbalize_decimal("12.55"),
                        ["बाह्र", "पोइन्ट", "पाँच", "पाँच"]) else 1
    fails += 0 if check("12.5 formal", N.verbalize_decimal("12.5", formal=True),
                        ["बाह्र", "दशमलव", "पाँच"]) else 1
    fails += 0 if check("१२.५ (deva)", N.verbalize_decimal("१२.५"),
                        ["बाह्र", "पोइन्ट", "पाँच"]) else 1

    # ---- edge cases: minus, separators, bare/zero fractions ----
    print("\n=== (Numbers) edge cases ===")
    fails += 0 if check("-15", N.verbalize_digit_run("-15"),
                        ["माइनस", "पन्ध्र"]) else 1
    fails += 0 if check("1,50,000", N.verbalize_digit_run("1,50,000"),
                        ["एक", "लाख", "पचास", "हजार"]) else 1
    fails += 0 if check(".5", N.verbalize_digit_run(".5"),
                        ["शून्य", "पोइन्ट", "पाँच"]) else 1
    fails += 0 if check("0.5", N.verbalize_digit_run("0.5"),
                        ["शून्य", "पोइन्ट", "पाँच"]) else 1
    fails += 0 if check("-१५ (deva)", N.verbalize_digit_run("-१५"),
                        ["माइनस", "पन्ध्र"]) else 1

    # ---- mobile phone number fallback (10 digits, leading 9) ----
    mob = ["नौं", "आठ", "चार", "नौं", "छ", "पाँच", "आठ", "चार", "नौं", "चार"]
    fails += 0 if check("9849658494", N.verbalize_digit_run("9849658494"), mob) else 1
    fails += 0 if check("९८४९६५८४९४ (deva)",
                        N.verbalize_digit_run("९८४९६५८४९४"), mob) else 1
    # a 10-digit run NOT starting with 9 must NOT be treated as a mobile number
    not_mob = N.verbalize_digit_run("1234567890")
    ok = not_mob != ["एक", "दुई", "तीन", "चार", "पाँच", "छ", "सात", "आठ", "नौ", "शून्य"]
    print("  %-22s -> NOT digit-by-digit: %s   %s" % ("1234567890", ok, "OK" if ok else "FAIL"))
    fails += 0 if ok else 1

    # ---- opaque multi-part numbers: phone / ID / date (owner ruling 2026-09-24) ----
    # A phone number, registry ID, fiscal code or full date is read
    # DIGIT-BY-DIGIT, never as a lakh/crore quantity.
    print("\n=== (Numbers) opaque multi-part numbers ===")

    def check_text(name, src, expected):
        got = N.normalize_numbers_in_text(src)
        ok = got == expected
        print("  %-22s -> %s   %s" % (name, got, "OK" if ok else "FAIL (exp %s)" % expected))
        return ok

    fails += 0 if check_text("landline 01-5429319", "01-5429319",
                             "शून्य एक पाँच चार दुई नौं तीन एक नौं") else 1
    fails += 0 if check_text("intl 977-01-5135000", "977-01-5135000",
                             "नौं सात सात शून्य एक पाँच एक तीन पाँच शून्य शून्य शून्य") else 1
    fails += 0 if check_text("fiscal+slash १४१७/०७६-२०७७", "१४१७/०७६-२०७७",
                             "एक चार एक सात शून्य सात छ दुई शून्य सात सात") else 1
    # YYYY-MM-DD: final (day) chunk reads as a single paired quantity
    fails += 0 if check_text("date 2026-09-24", "2026-09-24",
                             "दुई शून्य दुई छ शून्य नौं चौबिस") else 1

    # GUARD: the 2026-09-20 fiscal-range ruling must survive — a 2-part range
    # without a leading zero stays a QUANTITY, not digit-by-digit.
    fails += 0 if check_text("fiscal range २०८३-८४", "२०८३-८४",
                             "दुई हजार त्रियासी चौरासी") else 1
    fails += 0 if check_text("short range १-५", "१-५", "एक पाँच") else 1

    # ---- fractions and percentages ----
    print("\n=== (Numbers) fractions / percentages ===")
    fails += 0 if check("१/२", N.verbalize_fraction("१/२"),
                        ["एक", "बाइ", "दुई"]) else 1
    fails += 0 if check("1/2", N.verbalize_fraction("1/2"),
                        ["एक", "बाइ", "दुई"]) else 1
    fails += 0 if check("३/४", N.verbalize_fraction("३/४"),
                        ["तीन", "बाइ", "चार"]) else 1
    # text-level
    fr = N.normalize_numbers_in_text("ब्याज 5% र १/२ भाग")
    ok = fr == "ब्याज पाँच प्रतिशत र एक बाइ दुई भाग"
    print("  %-22s -> %s   %s" % ("normalize frac/percent", fr, "OK" if ok else "FAIL"))
    fails += 0 if ok else 1

    # text-level: minus and separators survive full sentence normalization.
    # NOTE: " -15" (minus sign) is treated as bare punctuation in text mode
    # and silently removed by the tokenizer (PUNCT strips "-"). No माइनस word.
    txt2 = N.normalize_numbers_in_text("तल 1,50,000 मानिस थिए। -15 डिग्री")
    ok = txt2 == "तल एक लाख पचास हजार मानिस थिए। -पन्ध्र डिग्री"
    print("  %-22s -> %s   %s" % ("normalize sentence", txt2, "OK" if ok else "FAIL"))
    fails += 0 if ok else 1

    # tokenizer: "-" is stripped as PUNCT, "15" -> पन्ध्र (no माइनस in text mode)
    toks2 = T.tokenize_with_numbers("तापमान -15 डिग्री")
    kinds2 = [(t["surface"], t["kind"]) for t in toks2]
    ok = kinds2 == [("तापमान", "devanagari"), ("पन्ध्र", "devanagari"),
                    ("डिग्री", "devanagari")]
    print("  %-22s -> %s   %s" % ("tokenize -15", kinds2, "OK" if ok else "FAIL"))
    fails += 0 if ok else 1

    # text-level date-context grouping
    txt = N.normalize_numbers_in_text("1990साल")
    ok = txt == "उन्नाइस सय नब्बे साल"
    print("  %-22s -> %s   %s" % ("normalize 1990साल", txt, "OK" if ok else "FAIL"))
    fails += 0 if ok else 1

    # tokenizer integration: digit -> devanagari word tokens
    toks = T.tokenize_with_numbers("2026 साल 12.5")
    kinds = [(t["surface"], t["kind"]) for t in toks]
    expected_kinds = [("दुई", "devanagari"), ("हजार", "devanagari"),
                      ("छब्बिस", "devanagari"), ("साल", "devanagari"),
                      ("बाह्र", "devanagari"), ("पोइन्ट", "devanagari"),
                      ("पाँच", "devanagari")]
    ok = kinds == expected_kinds
    print("  %-22s -> %s   %s" % ("tokenize_with_numbers", kinds, "OK" if ok else "FAIL"))
    fails += 0 if ok else 1

    print("\n" + "=" * 60)
    if fails:
        print("FAILED (%d)" % fails)
        sys.exit(1)
    print("ALL NUMBER CHECKS PASS.")
    sys.exit(0)


if __name__ == "__main__":
    main()

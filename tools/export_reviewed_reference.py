"""Export explicit reviewed references separately from derived training rows.

This is not a new authoritative Gold set. Gold remains data/gold/gold.tsv.
Reviewed statements are kept with provenance; raw engine matches, derived
lexicon expansion, and external Google/Silver agreement never count as review.
"""
import argparse
import csv
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REVIEWED = {
    "verified",
    "owner_ruling", "owner_correction", "owner_confirmation",
    "audit_correction", "audit_confirmation",
}
HEADER = ["word", "phones", "ipa", "word_type", "provenance", "source", "freq"]


def export(source, target):
    from nspc.core import inventory as inv

    rows = {}
    corrupted = []
    with io.open(source, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        if reader.fieldnames != HEADER:
            raise ValueError("extended-data schema changed; explicit review required")
        for row in reader:
            if row["provenance"] not in REVIEWED:
                continue
            w, phones = row["word"], " ".join(row["phones"].split())
            if not phones or any(t not in inv.VALID for t in phones.split()):
                corrupted.append(w)
                continue
            if w in rows and rows[w]["phones"] != phones:
                raise ValueError("conflicting reviewed reading: " + w)
            rows[w] = dict(zip(HEADER, [w, phones, inv.to_ipa(phones.split()),
                                       row["word_type"], row["provenance"],
                                       row["source"], ""]))
    if corrupted:
        raise ValueError("invalid reviewed rows: %r" % corrupted[:10])
    if not rows:
        raise ValueError("reviewed reference export is empty")
    with io.open(target, "w", encoding="utf-8-sig", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER, delimiter="\t",
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows[w] for w in sorted(rows))
    return len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=os.path.join(
        ROOT, "data", "gold", "gold_extended.tsv"))
    ap.add_argument("--out", default=os.path.join(
        ROOT, "data", "gold", "reviewed_reference.tsv"))
    args = ap.parse_args()
    count = export(args.source, args.out)
    print("reviewed_reference:", count, "rows ->", args.out)


if __name__ == "__main__":
    main()

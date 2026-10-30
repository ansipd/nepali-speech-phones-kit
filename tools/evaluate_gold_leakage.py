# -*- coding: utf-8 -*-
"""
tools/evaluate_gold_leakage.py
=====================================================================
Leakage-free Gold evaluation tool.

Runs Gold evaluation in multiple modes:

MODE A: NORMAL
    Current production behavior unchanged.

MODE B: NO_GOLD_DERIVED  
    Ignore TOKEN_OVERRIDE entries with phones_source=GOLD_DERIVED.
    All normal rule processing runs.

MODE C: RULE_GENERALIZATION
    Disable all whole-word overrides except entries explicitly
    classified as genuinely necessary lexical/policy exceptions.

For each Gold word reports:
    word
    Gold phones
    NORMAL phones  
    NO_GOLD_DERIVED phones
    branch NORMAL
    branch NO_GOLD_DERIVED
    match NORMAL
    match NO_GOLD_DERIVED

Calculates:
    total Gold words
    NORMAL accuracy
    NO_GOLD_DERIVED accuracy
    words whose correctness depends on GOLD_DERIVED override
    error counts by branch/mechanism
"""
import sys
import os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex
from nspc.core import normalize as _nz
from nspc.core import rules as _rules
from nspc.core import inventory as _inv
import csv
from collections import defaultdict

# Load verified lexicon for provenance checking
_VERIFIED_LEXICON_PATH = os.path.join(_here, "..", "nspc", "data", "verified_lexicon.tsv")

def load_verified_lexicon_provenance():
    """Load provenance info from verified_lexicon.tsv."""
    provenance = {}  # word -> {phones_source, entry_kind, exception_type, verified_phones}
    
    with open(_VERIFIED_LEXICON_PATH, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 11:
                continue
            word = parts[0]
            verified_phones = parts[1] if len(parts) > 1 else ""
            exception_type = parts[3] if len(parts) > 3 else ""
            entry_kind = parts[8] if len(parts) > 8 else ""
            phones_source = parts[10] if len(parts) > 10 else ""
            
            provenance[word] = {
                "phones_source": phones_source,
                "entry_kind": entry_kind,
                "exception_type": exception_type,
                "verified_phones": verified_phones,
            }
    
    return provenance


class LeakageAwareLexicon:
    """Lexicon wrapper that respects evaluation mode."""
    
    def __init__(self, mode="NORMAL"):
        """
        mode:
            NORMAL: Standard production behavior
            NO_GOLD_DERIVED: Skip TOKEN_OVERRIDE with phones_source=GOLD_DERIVED
            RULE_GENERALIZATION: Skip all TOKEN_OVERRIDE except genuine exceptions
        """
        self.mode = mode
        self.provenance = load_verified_lexicon_provenance()
        self._base_lexicon = _lex.default()
        
        # Define genuine exception categories for RULE_GENERALIZATION mode
        self._genuine_exception_types = {
            "LEXICAL_PRONUNCIATION",  # Genuine lexical exception
            "VA_EXCEPTION",  # va->w policy decisions
            "LOANWORD_PRONUNCIATION",  # Loan pronunciation policy
        }
    
    def _should_skip_override(self, word, entry):
        """Determine if override should be skipped based on mode."""
        if self.mode == "NORMAL":
            return False
        
        if entry.get("tokens") is None:
            return False  # Not a TOKEN_OVERRIDE
        
        prov = self.provenance.get(word, {})
        phones_source = prov.get("phones_source", "")
        entry_kind = prov.get("entry_kind", "")
        exception_type = prov.get("exception_type", "")
        
        if self.mode == "NO_GOLD_DERIVED":
            # Skip if this is a GOLD_DERIVED TOKEN_OVERRIDE
            if phones_source == "GOLD_DERIVED" and entry_kind == "TOKEN_OVERRIDE":
                return True
            return False
        
        if self.mode == "RULE_GENERALIZATION":
            # Only allow genuine exceptions
            if entry_kind == "TOKEN_OVERRIDE":
                # Allow if marked as genuine exception type
                if exception_type in self._genuine_exception_types:
                    return False
                # Allow if phones_source is NATIVE (not derived from Gold)
                if phones_source == "NATIVE":
                    return False
                # Skip all other overrides
                return True
            return False
        
        return False
    
    def process(self, word, mode='default', prev=None, nxt=None):
        """Process word respecting evaluation mode."""
        s = _nz.canonicalize(word)
        entry = self._base_lexicon._entries.get(s)
        
        # Check if we should skip the override
        if entry is not None and self._should_skip_override(word, entry):
            # Force rule-only processing
            tags = _nz.auto_tag(s, **entry.get("tags", {}))
            tokens, steps = _rules.segment(s, tags)
            from nspc.core.u5_reference import u5
            branch, retain, note = u5(s, tags)
            if mode == 'phonetic':
                tokens = _rules._apply_phonetic_cleanup(tokens)
            return (tokens, tags, branch, retain, "rule")
        
        # Normal processing. eval_mode threads the mode INTO the engine
        # (promotion 2026-08-25, N1 fix) so internal compositions (morph-stem
        # hosts, relational hosts) honor the same override permissions as
        # this external skip check.
        return self._base_lexicon.process(word, mode=mode, prev=prev,
                                          nxt=nxt, eval_mode=self.mode)


def load_gold_words():
    """Load Gold dataset."""
    # Gold was relocated in-repo to data/gold/gold.tsv (2026-09-14); the old
    # hardcoded `native_pronunciation_gold.tsv` no longer exists.
    from nspc.core import resources as _res
    gold_path = _res.gold_path()
    gold_words = {}
    
    with open(gold_path, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            word = row.get("word", "").strip()
            phones = row.get("phones", "").strip()
            if word and phones:
                gold_words[word] = phones.split()
    
    return gold_words


def phones_match(gold_phones, engine_phones):
    """Check if phones match."""
    return gold_phones == engine_phones


def evaluate_gold(mode="NORMAL"):
    """
    Evaluate Gold dataset in specified mode.
    
    Returns:
        results: list of dicts with evaluation details
        stats: dict with aggregate statistics
    """
    gold_words = load_gold_words()
    lex = LeakageAwareLexicon(mode=mode)
    provenance = load_verified_lexicon_provenance()
    
    results = []
    stats = {
        "total": len(gold_words),
        "matches": 0,
        "mismatches": 0,
        "by_branch": defaultdict(lambda: {"match": 0, "mismatch": 0}),
        "by_exception_type": defaultdict(lambda: {"match": 0, "mismatch": 0}),
        "gold_derived_dependent": 0,  # Words correct only with GOLD_DERIVED
    }
    
    for word, gold_phones in gold_words.items():
        try:
            tokens, tags, branch, retain, source = lex.process(word)
            engine_phones = tokens
            match = phones_match(gold_phones, engine_phones)
            
            prov = provenance.get(word, {})
            phones_source = prov.get("phones_source", "")
            entry_kind = prov.get("entry_kind", "")
            exception_type = prov.get("exception_type", "")
            
            result = {
                "word": word,
                "gold_phones": " ".join(gold_phones),
                "engine_phones": " ".join(engine_phones),
                "branch": branch,
                "source": source,
                "match": match,
                "phones_source": phones_source,
                "entry_kind": entry_kind,
                "exception_type": exception_type,
                "retain": retain,
            }
            
            results.append(result)
            
            if match:
                stats["matches"] += 1
                stats["by_branch"][branch]["match"] += 1
                if exception_type:
                    stats["by_exception_type"][exception_type]["match"] += 1
            else:
                stats["mismatches"] += 1
                stats["by_branch"][branch]["mismatch"] += 1
                if exception_type:
                    stats["by_exception_type"][exception_type]["mismatch"] += 1
                    
        except Exception as e:
            results.append({
                "word": word,
                "gold_phones": " ".join(gold_phones),
                "engine_phones": f"ERROR: {e}",
                "branch": "ERROR",
                "source": "ERROR",
                "match": False,
                "phones_source": "",
                "entry_kind": "",
                "exception_type": "",
                "retain": False,
            })
            stats["mismatches"] += 1
    
    stats["accuracy"] = stats["matches"] / stats["total"] if stats["total"] > 0 else 0.0
    
    return results, stats


def compare_modes():
    """
    Compare NORMAL vs NO_GOLD_DERIVED modes.
    
    Returns comparison analysis.
    """
    print("Evaluating NORMAL mode...")
    results_normal, stats_normal = evaluate_gold("NORMAL")
    
    print("Evaluating NO_GOLD_DERIVED mode...")
    results_no_gold, stats_no_gold = evaluate_gold("NO_GOLD_DERIVED")
    
    # Identify words that depend on GOLD_DERIVED
    gold_derived_words = []
    gold_derived_fixed = []
    
    for r_norm, r_no_gold in zip(results_normal, results_no_gold):
        word = r_norm["word"]
        
        # Word correct in NORMAL but wrong in NO_GOLD_DERIVED
        if r_norm["match"] and not r_no_gold["match"]:
            prov = load_verified_lexicon_provenance().get(word, {})
            if prov.get("phones_source") == "GOLD_DERIVED":
                gold_derived_fixed.append({
                    "word": word,
                    "gold_phones": r_norm["gold_phones"],
                    "normal_phones": r_norm["engine_phones"],
                    "rule_phones": r_no_gold["engine_phones"],
                    "exception_type": prov.get("exception_type", ""),
                })
        
        # Words with GOLD_DERIVED override
        prov = load_verified_lexicon_provenance().get(word, {})
        if prov.get("phones_source") == "GOLD_DERIVED":
            gold_derived_words.append(word)
    
    return {
        "stats_normal": stats_normal,
        "stats_no_gold": stats_no_gold,
        "gold_derived_words": gold_derived_words,
        "gold_derived_fixed": gold_derived_fixed,
        "results_normal": results_normal,
        "results_no_gold": results_no_gold,
    }


def main():
    """Run comprehensive evaluation."""
    print("=" * 70)
    print("GOLD LEAKAGE EVALUATION")
    print("=" * 70)
    
    comparison = compare_modes()
    
    stats_normal = comparison["stats_normal"]
    stats_no_gold = comparison["stats_no_gold"]
    
    print("\n" + "=" * 70)
    print("SUMMARY STATISTICS")
    print("=" * 70)
    
    print(f"\nTotal Gold words: {stats_normal['total']}")
    
    print(f"\n--- NORMAL MODE ---")
    print(f"Matches: {stats_normal['matches']}")
    print(f"Mismatches: {stats_normal['mismatches']}")
    print(f"Accuracy: {stats_normal['accuracy']:.4f} ({stats_normal['accuracy']*100:.2f}%)")
    
    print(f"\n--- NO_GOLD_DERIVED MODE ---")
    print(f"Matches: {stats_no_gold['matches']}")
    print(f"Mismatches: {stats_no_gold['mismatches']}")
    print(f"Accuracy: {stats_no_gold['accuracy']:.4f} ({stats_no_gold['accuracy']*100:.2f}%)")
    
    print(f"\n--- ACCURACY DIFFERENCE ---")
    accuracy_drop = stats_normal["accuracy"] - stats_no_gold["accuracy"]
    print(f"Accuracy drop without GOLD_DERIVED: {accuracy_drop:.4f} ({accuracy_drop*100:.2f}%)")
    
    print(f"\n--- GOLD_DERIVED ANALYSIS ---")
    print(f"Total GOLD_DERIVED words in lexicon: {len(comparison['gold_derived_words'])}")
    print(f"Words correct ONLY with GOLD_DERIVED: {len(comparison['gold_derived_fixed'])}")
    
    # By branch breakdown
    print(f"\n--- ERRORS BY BRANCH (NO_GOLD_DERIVED MODE) ---")
    for branch, counts in sorted(stats_no_gold["by_branch"].items(), 
                                  key=lambda x: x[1]["mismatch"], reverse=True):
        total = counts["match"] + counts["mismatch"]
        if counts["mismatch"] > 0:
            print(f"{branch}: {counts['mismatch']} mismatches / {total} total")
    
    # By exception type breakdown
    print(f"\n--- ERRORS BY EXCEPTION TYPE (NO_GOLD_DERIVED MODE) ---")
    for exc_type, counts in sorted(stats_no_gold["by_exception_type"].items(),
                                    key=lambda x: x[1]["mismatch"], reverse=True):
        if counts["mismatch"] > 0:
            print(f"{exc_type}: {counts['mismatch']} mismatches, {counts['match']} matches")
    
    # Save detailed results
    output_dir = os.path.join(_here, "..", "audit")
    os.makedirs(output_dir, exist_ok=True)
    
    # Save comparison results
    comparison_path = os.path.join(output_dir, "gold_leakage_comparison.tsv")
    with open(comparison_path, "w", encoding="utf-8", newline="") as fh:
        fieldnames = ["word", "gold_phones", "normal_phones", "rule_phones", 
                      "normal_match", "rule_match", "normal_branch", "rule_branch",
                      "phones_source", "entry_kind", "exception_type"]
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        
        for r_norm, r_no_gold in zip(comparison["results_normal"], 
                                      comparison["results_no_gold"]):
            prov = load_verified_lexicon_provenance().get(r_norm["word"], {})
            writer.writerow({
                "word": r_norm["word"],
                "gold_phones": r_norm["gold_phones"],
                "normal_phones": r_norm["engine_phones"],
                "rule_phones": r_no_gold["engine_phones"],
                "normal_match": r_norm["match"],
                "rule_match": r_no_gold["match"],
                "normal_branch": r_norm["branch"],
                "rule_branch": r_no_gold["branch"],
                "phones_source": prov.get("phones_source", ""),
                "entry_kind": prov.get("entry_kind", ""),
                "exception_type": prov.get("exception_type", ""),
            })
    
    print(f"\nDetailed comparison saved to: {comparison_path}")
    
    # Save words fixed only by GOLD_DERIVED
    fixed_path = os.path.join(output_dir, "gold_derived_fixed_words.tsv")
    with open(fixed_path, "w", encoding="utf-8", newline="") as fh:
        fieldnames = ["word", "gold_phones", "normal_phones", "rule_phones", 
                      "exception_type"]
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        writer.writerows(comparison["gold_derived_fixed"])
    
    print(f"Words fixed only by GOLD_DERIVED saved to: {fixed_path}")
    
    return comparison


if __name__ == "__main__":
    main()

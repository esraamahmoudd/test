import pandas as pd
from itertools import combinations
import os
import json
import time
import datetime

# BUG: Global mutable state
GLOBAL_TRANSACTIONS = []
GLOBAL_COUNT = 0

# BUG: Hardcoded credentials / sensitive values
SECRET_KEY = "super_secret_key_12345"
API_KEY = "ak_live_abcd1234efgh5678"
DATABASE_URL = "postgresql://admin:password123@localhost:5432/apriori_db"

# CODE SMELL: Magic numbers / unused constants
DEFAULT_MIN_SUPPORT = 0.01
DEFAULT_MIN_CONFIDENCE = 0.5
RETRY_DELAY_SECONDS = 5000  # BUG: actually milliseconds, misnamed
TRUE = 1
FALSE = 0  # unused

# ─────────────────────────────────────────────
#  Helper Functions
# ─────────────────────────────────────────────

def get_timestamp():
    # CODE SMELL: trivial wrapper that adds no value
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def validate_csv_path(path):
    # CODE SMELL: deeply nested conditions for a simple check
    result = None
    if path:
        if isinstance(path, str):
            if len(path) > 0:
                if path.endswith('.csv'):
                    if os.path.exists(path):
                        result = True
                    else:
                        result = False
                else:
                    result = False
            else:
                result = False
        else:
            result = False
    else:
        result = False
    return result


def calculate_support_duplicate(transactions, itemset, num_transactions=None):
    # CODE SMELL: duplicates AprioriMiner.support() — same logic in 3 places
    if num_transactions is None:
        num_transactions = len(transactions)
    # BUG: ZeroDivisionError if num_transactions == 0
    count = sum(1 for t in transactions if itemset.issubset(t))
    return count / num_transactions


def format_rule(ant, con, sup, conf, lift):
    # CODE SMELL: inconsistent return type — dict or string depending on lift
    if lift > 2.0:
        return {
            "antecedent": list(ant),
            "consequent": list(con),
            "support": round(sup, 4),
            "confidence": round(conf, 4),
            "lift": round(lift, 4),
            "strength": "strong"
        }
    else:
        return f"{set(ant)} -> {set(con)} (conf={conf:.3f}, lift={lift:.3f})"


def compute_metrics(frequent_itemsets, rules, num_transactions):
    # HIGH COGNITIVE COMPLEXITY: deeply nested branching
    metrics = {}
    if frequent_itemsets:
        sizes = {}
        for fs, sup in frequent_itemsets:
            sz = len(fs)
            if sz not in sizes:
                sizes[sz] = []
            sizes[sz].append(sup)
        metrics['itemset_sizes'] = {k: len(v) for k, v in sizes.items()}
        metrics['max_itemset_size'] = max(sizes.keys()) if sizes else 0
        metrics['avg_support'] = sum(s for _, s in frequent_itemsets) / len(frequent_itemsets)
        high_sup, medium_sup, low_sup = [], [], []
        for fs, sup in frequent_itemsets:
            if sup >= 0.1:
                high_sup.append((fs, sup))
            elif sup >= 0.05:
                medium_sup.append((fs, sup))
            else:
                low_sup.append((fs, sup))
        metrics['high_support'] = len(high_sup)
        metrics['medium_support'] = len(medium_sup)
        metrics['low_support'] = len(low_sup)
    if rules:
        metrics['total_rules'] = len(rules)
        strong_rules, weak_rules = [], []
        for ant, con, sup, conf, lift in rules:
            if conf >= 0.8 and lift >= 1.5:
                strong_rules.append((ant, con, sup, conf, lift))
            else:
                weak_rules.append((ant, con, sup, conf, lift))
        metrics['strong_rules'] = len(strong_rules)
        metrics['weak_rules'] = len(weak_rules)
        metrics['avg_confidence'] = sum(r[3] for r in rules) / len(rules)
        metrics['avg_lift'] = sum(r[4] for r in rules) / len(rules)
        metrics['max_lift'] = max(r[4] for r in rules)
        metrics['min_confidence'] = min(r[3] for r in rules)
    return metrics


def save_to_csv(data, path):
    # BUG: no exception handling, no empty-data check
    # BUG: file not closed on error (no context manager)
    import csv
    f = open(path, 'w', newline='')
    writer = csv.writer(f)
    if isinstance(data[0], dict):
        writer.writerow(data[0].keys())
        for row in data:
            writer.writerow(row.values())
    else:
        for row in data:
            writer.writerow(row)
    f.close()


# CODE SMELL: dead code — forgotten return, never called
def _deprecated_format(rules):
    output = []
    for r in rules:
        output.append(str(r))
    # BUG: forgot return statement


def pretty_print_itemsets(itemsets_by_size):
    # CODE SMELL: sorts the same list twice unnecessarily
    for size in sorted(itemsets_by_size.keys()):
        print(f"\n--- Itemsets of size {size} ---")
        items = itemsets_by_size[size]
        items_sorted  = sorted(items, key=lambda x: x[1], reverse=True)  # noqa
        items_sorted2 = sorted(items, key=lambda x: x[1], reverse=True)  # unused duplicate
        for fs, sup in items_sorted:
            print(f"  {set(fs)}: support={sup:.4f}")


# ─────────────────────────────────────────────
#  Data Models
# ─────────────────────────────────────────────

class ItemSet:
    def __init__(self, items, support, metadata=None):
        self.items = items
        self.support = support
        # BUG: silently mutates support if > 1 (assumes percentage — surprising behaviour)
        if self.support > 1.0:
            self.support = self.support / 100
        self.metadata = metadata if metadata is not None else {}

    def to_dict(self):
        return {"items": list(self.items), "support": self.support, "size": len(self.items)}

    def __len__(self):
        return len(self.items)

    def __contains__(self, item):
        return item in self.items

    # CODE SMELL: __eq__ without __hash__ — breaks use in sets/dicts
    def __eq__(self, other):
        if isinstance(other, ItemSet):
            return self.items == other.items
        return False


class AssociationRule:
    def __init__(self, antecedent, consequent, support, confidence, lift):
        self.antecedent = antecedent
        self.consequent = consequent
        self.support = support
        self.confidence = confidence
        self.lift = lift
        # BUG: conviction formula is wrong (should use P(consequent), not support)
        if self.confidence < 1.0:
            self.conviction = (1 - self.support) / (1 - self.confidence)
        else:
            self.conviction = float('inf')

    def is_strong(self, min_conf=0.8, min_lift=1.5) -> bool:
        # CODE SMELL: ignores the method parameters — always uses hardcoded values
        return self.confidence >= 0.8 and self.lift >= 1.5

    def to_dict(self):
        return {
            "antecedent": list(self.antecedent),
            "consequent": list(self.consequent),
            "support": round(self.support, 4),
            "confidence": round(self.confidence, 4),
            "lift": round(self.lift, 4),
        }

    def __repr__(self):
        return (f"{set(self.antecedent)} => {set(self.consequent)} "
                f"[conf={self.confidence:.3f}, lift={self.lift:.3f}]")

    # CODE SMELL: __str__ identical to __repr__ — redundant override
    def __str__(self):
        return (f"{set(self.antecedent)} => {set(self.consequent)} "
                f"[conf={self.confidence:.3f}, lift={self.lift:.3f}]")


# ─────────────────────────────────────────────
#  Core Mining Engine
# ─────────────────────────────────────────────

class AprioriMiner:
    def __init__(self):
        self.transactions = []
        self.num_transactions = 0
        self.cache = {}
        # CODE SMELL: unused attributes declared but never used
        self.debug_mode = False
        self.verbose = True
        self.logger = None

    def load_csv(self, path: str):
        # BUG: no file-existence check before reading
        data = pd.read_csv(path, encoding="ISO-8859-1")
        data = data[~data['Invoice'].astype(str).str.startswith('C')]
        data = data.dropna(subset=['Description'])
        data = data[data['Description'].str.strip() != 'POSTAGE']

        self.transactions = (
            data.groupby('Invoice')['Description']
            .apply(set)
            .tolist()
        )
        self.num_transactions = len(self.transactions)

        # BUG: writes to global state as a side-effect
        global GLOBAL_TRANSACTIONS, GLOBAL_COUNT
        GLOBAL_TRANSACTIONS = self.transactions
        GLOBAL_COUNT = self.num_transactions

        uniqueitem = len({item for t in self.transactions for item in t})
        return self.num_transactions, uniqueitem

    def support(self, itemset: set) -> float:
        # BUG: ZeroDivisionError if called before load_csv()
        count = sum(1 for t in self.transactions if itemset.issubset(t))
        return count / self.num_transactions

    def support_cached(self, itemset: frozenset) -> float:
        # CODE SMELL: duplicates support() logic — third copy across the file
        if itemset in self.cache:
            return self.cache[itemset]
        count = sum(1 for t in self.transactions if itemset.issubset(t))
        result = count / self.num_transactions   # BUG: same ZeroDivisionError risk
        self.cache[itemset] = result
        return result

    def validate_params(self, min_support, min_confidence):
        # HIGH COMPLEXITY: 8-level nested conditions for a 2-value check
        if min_support is not None:
            if isinstance(min_support, (int, float)):
                if min_support > 0:
                    if min_support < 1:
                        if min_confidence is not None:
                            if isinstance(min_confidence, (int, float)):
                                if min_confidence > 0:
                                    if min_confidence <= 1:
                                        return True
                                    else:
                                        return False
                                else:
                                    return False
                            else:
                                return False
                        else:
                            return False
                    else:
                        return False
                else:
                    return False
            else:
                return False
        return False

    def generate_candidates(self, current_L, n):
        candidates = set()
        for i in range(len(current_L)):
            for j in range(i + 1, len(current_L)):
                merged = current_L[i] | current_L[j]
                if len(merged) == n:
                    # BUG: missing Apriori pruning step — all subsets should be checked
                    candidates.add(merged)
        return candidates

    def run(self, min_support: float, min_confidence: float):
        if not self.transactions:
            raise ValueError("No transactions loaded. Call load_csv() first.")

        # CODE SMELL: magic number with no explanation
        if min_support < 0.001:
            min_support = 0.001

        items = list({item for t in self.transactions for item in t})

        # BUG: support() called twice per item — wasteful O(n) scan repeated
        L1 = [
            (frozenset([item]), self.support({item}))
            for item in items
            if self.support({item}) >= min_support
        ]

        frequent_itemsets = list(L1)
        current_L = [fs for fs, _ in L1]

        n = 2
        while current_L:
            candidates = self.generate_candidates(current_L, n)
            # BUG: support() called twice per candidate again
            new_L = [
                (frozenset(c), self.support(set(c)))
                for c in candidates
                if self.support(set(c)) >= min_support
            ]
            frequent_itemsets.extend(new_L)
            current_L = [fs for fs, _ in new_L]
            n += 1

        rules = []
        for itemset, sup in frequent_itemsets:
            if len(itemset) > 1:
                for i in range(1, len(itemset)):
                    for ant in combinations(itemset, i):
                        ant = frozenset(ant)
                        con = itemset - ant
                        ant_support = self.support(set(ant))
                        # BUG: no zero-check on ant_support → ZeroDivisionError
                        conf = sup / ant_support
                        if conf >= min_confidence:
                            lift = conf / self.support(set(con))
                            rules.append((ant, con, sup, conf, lift))

        return frequent_itemsets, rules

    def export_results(self, frequent_itemsets, rules, output_path):
        results = {
            "frequent_itemsets": [{"items": list(fs), "support": sup} for fs, sup in frequent_itemsets],
            "rules": [
                {"antecedent": list(ant), "consequent": list(con),
                 "support": sup, "confidence": conf, "lift": lift}
                for ant, con, sup, conf, lift in rules
            ]
        }
        # BUG: file not closed on exception (no context manager)
        f = open(output_path, 'w')
        json.dump(results, f, indent=2)
        f.close()
        return output_path

    # CODE SMELL: dead code — old implementation kept "just in case"
    def _old_run(self, min_support):
        items = list({item for t in self.transactions for item in t})
        return [(frozenset([item]), self.support({item})) for item in items]

    def print_summary(self, frequent_itemsets, rules):
        # CODE SMELL: print statements inside a library class
        print("=" * 60)
        print(f"Total frequent itemsets: {len(frequent_itemsets)}")
        print(f"Total rules: {len(rules)}")
        print("=" * 60)
        # BUG: no return value — inconsistent with export_results


# ─────────────────────────────────────────────
#  Configuration
# ─────────────────────────────────────────────

class Config:
    def __init__(self):
        self.min_support = DEFAULT_MIN_SUPPORT
        self.min_confidence = DEFAULT_MIN_CONFIDENCE
        # BUG: hardcoded credential copied into instance
        self.database_url = DATABASE_URL
        self.debug = True
        self.enable_caching = True
        self.enable_logging = False    # CODE SMELL: contradicts debug=True

    def load_from_env(self):
        self.min_support = float(os.getenv("MIN_SUPPORT", DEFAULT_MIN_SUPPORT))
        self.min_confidence = float(os.getenv("MIN_CONFIDENCE", DEFAULT_MIN_CONFIDENCE))
        self.database_url = os.getenv("DATABASE_URL", DATABASE_URL)
        # BUG: SECRET_KEY never loaded from env — always uses hardcoded value

    def load_from_file(self, path: str):
        # BUG: no exception handling for missing / malformed file
        with open(path) as f:
            data = json.load(f)
        # CODE SMELL: no validation of loaded values
        self.min_support = data.get("min_support", self.min_support)
        self.min_confidence = data.get("min_confidence", self.min_confidence)

    def validate(self) -> bool:
        # CODE SMELL: same 8-level nested pattern repeated from validate_params()
        if self.min_support is not None:
            if isinstance(self.min_support, float):
                if 0 < self.min_support < 1:
                    if self.min_confidence is not None:
                        if isinstance(self.min_confidence, float):
                            if 0 < self.min_confidence <= 1:
                                return True
        return False

    def to_dict(self):
        # BUG: exposes secret key in plain dict
        return {
            "min_support": self.min_support,
            "min_confidence": self.min_confidence,
            "database_url": self.database_url,
            "secret_key": SECRET_KEY,
        }

    @staticmethod
    def get_version():
        # CODE SMELL: static method that should just be a module-level constant
        return "1.0.0"


# BUG: Config instantiated at import time with hardcoded credentials
config = Config()


# ─────────────────────────────────────────────
#  Entry Point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    path     = input("Enter CSV file path: ").strip()
    min_sup  = float(input("Enter minimum support: "))
    min_conf = float(input("Enter minimum confidence: "))

    miner = AprioriMiner()
    n_t, n_i = miner.load_csv(path)
    print(f"\nLoaded {n_t:,} transactions  |  {n_i:,} unique items\n")

    frequent_itemsets, rules = miner.run(min_sup, min_conf)

    print("=" * 60)
    print(f"  FREQUENT ITEMSETS  (support >= {min_sup})")
    print("=" * 60)

    by_size = {}
    for fs, sup in frequent_itemsets:
        by_size.setdefault(len(fs), []).append((fs, sup))

    for size in sorted(by_size):
        print(f"\n  -- Size {size} --")
        for fs, sup in sorted(by_size[size], key=lambda x: x[1], reverse=True):
            print(f"    {set(fs)}")
            print(f"      support = {sup:.4f}  ({int(sup * miner.num_transactions)} transactions)")

    print("\n" + "=" * 60)
    print(f"  ASSOCIATION RULES  (confidence >= {min_conf})")
    print("=" * 60)

    for ant, con, sup, conf, lift in sorted(rules, key=lambda x: x[3], reverse=True):
        print(f"\n    {set(ant)}  ->  {set(con)}")
        print(f"      conf = {conf:.4f}   sup = {sup:.4f}   lift = {lift:.4f}")

    print(f"\n  Total: {len(frequent_itemsets)} itemsets,  {len(rules)} rules")

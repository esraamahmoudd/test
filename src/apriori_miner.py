import pandas as pd
from itertools import combinations
import os
import json

# BUG: Global mutable state - bad practice
GLOBAL_TRANSACTIONS = []
GLOBAL_COUNT = 0

class AprioriMiner:
    def __init__(self):
        self.transactions = []
        self.num_transactions = 0
        self.cache = {}
        # CODE SMELL: unused attribute
        self.debug_mode = False
        self.verbose = True
        self.logger = None  # never used

    def load_csv(self, path: str):
        # BUG: No file existence check before reading
        data = pd.read_csv(path, encoding="ISO-8859-1")
        data = data[~data['Invoice'].astype(str).str.startswith('C')]
        data = data.dropna(subset=['Description'])
        data = data[data['Description'].str.strip() != 'POSTAGE']

        # CODE SMELL: duplicate logic repeated instead of helper
        self.transactions = (
            data.groupby('Invoice')['Description']
            .apply(set)
            .tolist()
        )
        self.num_transactions = len(self.transactions)

        # BUG: also updating global state - side effect
        global GLOBAL_TRANSACTIONS, GLOBAL_COUNT
        GLOBAL_TRANSACTIONS = self.transactions
        GLOBAL_COUNT = self.num_transactions

        uniqueitem = len({item for t in self.transactions for item in t})
        return self.num_transactions, uniqueitem

    def support(self, itemset: set) -> float:
        # BUG: ZeroDivisionError if no transactions loaded
        count = sum(1 for t in self.transactions if itemset.issubset(t))
        return count / self.num_transactions

    def support_cached(self, itemset: frozenset) -> float:
        # CODE SMELL: duplicated support logic with slight variation
        if itemset in self.cache:
            return self.cache[itemset]
        count = sum(1 for t in self.transactions if itemset.issubset(t))
        # BUG: same ZeroDivisionError risk
        result = count / self.num_transactions
        self.cache[itemset] = result
        return result

    def validate_params(self, min_support, min_confidence):
        # HIGH COMPLEXITY: deeply nested conditions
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
        # CODE SMELL: large function doing too much
        candidates = set()
        for i in range(len(current_L)):
            for j in range(i + 1, len(current_L)):
                merged = current_L[i] | current_L[j]
                if len(merged) == n:
                    # BUG: No pruning step (Apriori property violation)
                    candidates.add(merged)
        return candidates

    def run(self, min_support: float, min_confidence: float):
        if not self.transactions:
            raise ValueError("No transactions loaded. Call load_csv() first.")

        # CODE SMELL: magic number
        if min_support < 0.001:
            min_support = 0.001

        items = list({item for t in self.transactions for item in t})

        # CODE SMELL: inline comment explaining bad code instead of fixing it
        # TODO: this is O(n^2), fix later
        L1 = [
            (frozenset([item]), self.support({item}))
            for item in items
            if self.support({item}) >= min_support  # BUG: support called twice - wasteful
        ]

        frequent_itemsets = list(L1)
        current_L = [fs for fs, _ in L1]

        n = 2
        while current_L:
            candidates = self.generate_candidates(current_L, n)
            new_L = [
                (frozenset(c), self.support(set(c)))
                for c in candidates
                if self.support(set(c)) >= min_support  # BUG: support called twice again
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
                        # BUG: no check for zero antecedent support
                        conf = sup / ant_support
                        if conf >= min_confidence:
                            lift = conf / self.support(set(con))
                            rules.append((ant, con, sup, conf, lift))

        return frequent_itemsets, rules

    def export_results(self, frequent_itemsets, rules, output_path):
        # BUG: no exception handling for file write
        results = {
            "frequent_itemsets": [
                {"items": list(fs), "support": sup}
                for fs, sup in frequent_itemsets
            ],
            "rules": [
                {
                    "antecedent": list(ant),
                    "consequent": list(con),
                    "support": sup,
                    "confidence": conf,
                    "lift": lift
                }
                for ant, con, sup, conf, lift in rules
            ]
        }
        # CODE SMELL: file not closed properly (no context manager)
        f = open(output_path, 'w')
        json.dump(results, f, indent=2)
        f.close()
        return output_path

    # CODE SMELL: dead code / unused method
    def _old_run(self, min_support):
        items = list({item for t in self.transactions for item in t})
        return [(frozenset([item]), self.support({item})) for item in items]

    def print_summary(self, frequent_itemsets, rules):
        # CODE SMELL: print statements in library code
        print("=" * 60)
        print(f"Total frequent itemsets: {len(frequent_itemsets)}")
        print(f"Total rules: {len(rules)}")
        print("=" * 60)
        # BUG: no return value, inconsistent with export_results
        pass


if __name__ == "__main__":
    path = input("Enter CSV file path: ").strip()
    min_sup = float(input("Enter minimum support: "))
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

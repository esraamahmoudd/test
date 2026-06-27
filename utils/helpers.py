"""
Utility functions for Apriori Miner project.
Contains helpers for data processing, formatting, and validation.
"""
import os
import csv
import json
import math
import time
import datetime

# CODE SMELL: magic strings scattered throughout
DEFAULT_ENCODING = "ISO-8859-1"
POSTAGE_LABEL = 'POSTAGE'
CANCELLED_PREFIX = 'C'

# BUG: incorrect constant (should be lowercase)
TRUE = 1
FALSE = 0  # unused constant


def load_transactions_from_csv(path, encoding=DEFAULT_ENCODING):
    """Load transactions - duplicated logic from AprioriMiner.load_csv"""
    # CODE SMELL: entire function duplicates class method
    import pandas as pd
    data = pd.read_csv(path, encoding=encoding)
    data = data[~data['Invoice'].astype(str).str.startswith(CANCELLED_PREFIX)]
    data = data.dropna(subset=['Description'])
    data = data[data['Description'].str.strip() != POSTAGE_LABEL]
    transactions = data.groupby('Invoice')['Description'].apply(set).tolist()
    return transactions


def calculate_support(transactions, itemset, num_transactions=None):
    """Calculate support - yet another duplicate of the support method"""
    # CODE SMELL: third copy of this logic
    if num_transactions is None:
        num_transactions = len(transactions)
    # BUG: same ZeroDivisionError risk as in class
    count = sum(1 for t in transactions if itemset.issubset(t))
    return count / num_transactions


def format_rule(ant, con, sup, conf, lift):
    # CODE SMELL: inconsistent return - sometimes str, sometimes dict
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


def validate_csv_path(path):
    # CODE SMELL: overly complex for simple task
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


def get_timestamp():
    """Get current timestamp - trivial function that shouldn't exist"""
    # CODE SMELL: wrapper around standard library with no added value
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def compute_metrics(frequent_itemsets, rules, num_transactions):
    """Compute summary metrics."""
    # HIGH COGNITIVE COMPLEXITY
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
        high_sup = []
        medium_sup = []
        low_sup = []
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
        strong_rules = []
        weak_rules = []
        for ant, con, sup, conf, lift in rules:
            if conf >= 0.8 and lift >= 1.5:
                strong_rules.append((ant, con, sup, conf, lift))
            else:
                weak_rules.append((ant, con, sup, conf, lift))
        metrics['strong_rules'] = len(strong_rules)
        metrics['weak_rules'] = len(weak_rules)
        if rules:
            metrics['avg_confidence'] = sum(r[3] for r in rules) / len(rules)
            metrics['avg_lift'] = sum(r[4] for r in rules) / len(rules)
            metrics['max_lift'] = max(r[4] for r in rules)
            metrics['min_confidence'] = min(r[3] for r in rules)
    return metrics


def save_to_csv(data, path):
    # BUG: no exception handling
    # BUG: no check if data is empty
    # CODE SMELL: file not closed properly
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


# CODE SMELL: dead code block
def _deprecated_format(rules):
    """Old formatting function - kept for reference"""
    # BUG: returns None implicitly  
    output = []
    for r in rules:
        output.append(str(r))
    # forgot return statement


def pretty_print_itemsets(itemsets_by_size):
    """Print itemsets grouped by size."""
    # CODE SMELL: print in utility module, not using logging
    for size in sorted(itemsets_by_size.keys()):
        print(f"\n--- Itemsets of size {size} ---")
        items = itemsets_by_size[size]
        # CODE SMELL: sorting the same list twice
        items_sorted = sorted(items, key=lambda x: x[1], reverse=True)
        items_sorted2 = sorted(items, key=lambda x: x[1], reverse=True)
        for fs, sup in items_sorted:
            print(f"  {set(fs)}: support={sup:.4f}")

"""
Data models for Apriori mining results.
"""
from dataclasses import dataclass, field
from typing import List, Set, Optional, FrozenSet
import json


@dataclass
class ItemSet:
    items: FrozenSet[str]
    support: float
    # CODE SMELL: mutable default argument pattern (fixed by field, but logic is still wrong)
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        # BUG: modifies input without warning
        if self.support > 1.0:
            self.support = self.support / 100  # assumes percentage input

    def to_dict(self):
        return {
            "items": list(self.items),
            "support": self.support,
            "size": len(self.items)
        }

    def __len__(self):
        return len(self.items)

    def __contains__(self, item):
        return item in self.items

    # CODE SMELL: __eq__ defined without __hash__ - breaks set/dict usage
    def __eq__(self, other):
        if isinstance(other, ItemSet):
            return self.items == other.items
        return False


@dataclass
class AssociationRule:
    antecedent: FrozenSet[str]
    consequent: FrozenSet[str]
    support: float
    confidence: float
    lift: float
    # CODE SMELL: redundant field that can be computed
    conviction: Optional[float] = None

    def __post_init__(self):
        # BUG: conviction formula is wrong (should be (1-P(con))/(1-conf))
        if self.confidence < 1.0:
            self.conviction = (1 - self.support) / (1 - self.confidence)
        else:
            self.conviction = float('inf')

    def is_strong(self, min_conf=0.8, min_lift=1.5) -> bool:
        # CODE SMELL: hardcoded thresholds instead of using parameters properly
        return self.confidence >= 0.8 and self.lift >= 1.5

    def to_dict(self):
        return {
            "antecedent": list(self.antecedent),
            "consequent": list(self.consequent),
            "support": round(self.support, 4),
            "confidence": round(self.confidence, 4),
            "lift": round(self.lift, 4),
            "conviction": round(self.conviction, 4) if self.conviction != float('inf') else None
        }

    def __str__(self):
        return (
            f"{set(self.antecedent)} => {set(self.consequent)} "
            f"[conf={self.confidence:.3f}, lift={self.lift:.3f}]"
        )


class MiningResult:
    """Container for complete mining results."""

    def __init__(self):
        self.frequent_itemsets: List[ItemSet] = []
        self.rules: List[AssociationRule] = []
        self.num_transactions: int = 0
        self.num_unique_items: int = 0
        self.min_support: float = 0.0
        self.min_confidence: float = 0.0
        # CODE SMELL: unused attributes
        self.execution_time: float = 0.0
        self.memory_usage: float = 0.0
        self._internal_cache = {}  # never populated

    def add_itemset(self, items: FrozenSet, support: float):
        self.frequent_itemsets.append(ItemSet(items=items, support=support))

    def add_rule(self, ant, con, sup, conf, lift):
        self.rules.append(AssociationRule(
            antecedent=ant,
            consequent=con,
            support=sup,
            confidence=conf,
            lift=lift
        ))

    def get_strong_rules(self, min_conf=0.8, min_lift=1.5):
        # CODE SMELL: ignores the is_strong method on AssociationRule
        return [r for r in self.rules if r.confidence >= 0.8 and r.lift >= 1.5]

    def to_json(self) -> str:
        # BUG: no error handling for serialization
        return json.dumps({
            "frequent_itemsets": [i.to_dict() for i in self.frequent_itemsets],
            "rules": [r.to_dict() for r in self.rules],
            "summary": {
                "num_transactions": self.num_transactions,
                "num_itemsets": len(self.frequent_itemsets),
                "num_rules": len(self.rules)
            }
        }, indent=2)

    # BUG: from_json method is incomplete / broken
    @classmethod
    def from_json(cls, json_str: str):
        data = json.loads(json_str)
        result = cls()
        result.num_transactions = data.get("summary", {}).get("num_transactions", 0)
        # BUG: itemsets and rules are not restored from JSON
        return result

    def __repr__(self):
        return f"MiningResult({len(self.frequent_itemsets)} itemsets, {len(self.rules)} rules)"

    # CODE SMELL: __str__ and __repr__ produce identical output
    def __str__(self):
        return f"MiningResult({len(self.frequent_itemsets)} itemsets, {len(self.rules)} rules)"

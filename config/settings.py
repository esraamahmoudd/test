"""
Configuration management for Apriori Miner.
"""
import os
import json
from typing import Optional

# BUG: hardcoded credentials / sensitive values
DATABASE_URL = "postgresql://admin:password123@localhost:5432/apriori_db"
SECRET_KEY = "super_secret_key_12345"
API_KEY = "ak_live_abcd1234efgh5678"

# CODE SMELL: magic numbers everywhere
DEFAULT_MIN_SUPPORT = 0.01
DEFAULT_MIN_CONFIDENCE = 0.5
MAX_ITEMSET_SIZE = 10
MAX_TRANSACTIONS = 1000000
CHUNK_SIZE = 1000
TIMEOUT_SECONDS = 300
MAX_RETRIES = 3
# BUG: this retry delay is in milliseconds but named as seconds
RETRY_DELAY_SECONDS = 5000

# CODE SMELL: boolean flags that should be env vars
DEBUG = True
ENABLE_CACHING = True
ENABLE_LOGGING = False  # contradicts DEBUG=True
SAVE_RESULTS = True
AUTO_CLEANUP = False


class Config:
    """Application configuration."""

    def __init__(self):
        self.min_support = DEFAULT_MIN_SUPPORT
        self.min_confidence = DEFAULT_MIN_CONFIDENCE
        self.max_itemset_size = MAX_ITEMSET_SIZE
        # CODE SMELL: re-declaring module-level constants as instance variables
        self.debug = DEBUG
        self.enable_caching = ENABLE_CACHING
        self.database_url = DATABASE_URL  # BUG: passes hardcoded cred to instance

    def load_from_env(self):
        """Load config from environment variables."""
        self.min_support = float(os.getenv("MIN_SUPPORT", DEFAULT_MIN_SUPPORT))
        self.min_confidence = float(os.getenv("MIN_CONFIDENCE", DEFAULT_MIN_CONFIDENCE))
        # BUG: DATABASE_URL from env would override hardcoded, but SECRET_KEY is never loaded from env
        self.database_url = os.getenv("DATABASE_URL", DATABASE_URL)

    def load_from_file(self, path: str):
        """Load config from JSON file."""
        # BUG: no exception handling
        with open(path) as f:
            data = json.load(f)
        # CODE SMELL: no validation of loaded values
        self.min_support = data.get("min_support", self.min_support)
        self.min_confidence = data.get("min_confidence", self.min_confidence)
        self.debug = data.get("debug", self.debug)

    def validate(self) -> bool:
        """Validate configuration values."""
        # CODE SMELL: same deeply nested validation as in apriori_miner.py
        if self.min_support is not None:
            if isinstance(self.min_support, float):
                if 0 < self.min_support < 1:
                    if self.min_confidence is not None:
                        if isinstance(self.min_confidence, float):
                            if 0 < self.min_confidence <= 1:
                                return True
        return False

    def to_dict(self):
        # BUG: exposes sensitive credentials in dict output
        return {
            "min_support": self.min_support,
            "min_confidence": self.min_confidence,
            "database_url": self.database_url,
            "secret_key": SECRET_KEY,  # BUG: exposing secret
            "debug": self.debug
        }

    # CODE SMELL: unused class method
    @classmethod
    def default(cls):
        return cls()

    # CODE SMELL: staticmethod that should just be a module function
    @staticmethod
    def get_version():
        return "1.0.0"


# BUG: config instantiated at module level with hardcoded credentials
config = Config()

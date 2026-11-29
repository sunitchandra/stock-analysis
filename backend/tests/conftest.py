"""Provide isolated test configuration regardless of test collection order."""
import os
import sys
from pathlib import Path

os.environ["APP_PASSWORD"] = "test-password"
os.environ["SESSION_SECRET"] = "test-secret"
os.environ["DATABASE_URL"] = "sqlite://"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

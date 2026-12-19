#!/usr/bin/env python3
"""Drop-in v0.3 entry point delegating to the modular :mod:`arch_qa_gate.v03`.

Usage matches the reference script::

    python arch_qa_gate_v0.3.py --test
    python arch_qa_gate_v0.3.py --benchmark
    python arch_qa_gate_v0.3.py --demo --json --out arch_qa_report_v0.3.json
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from arch_qa_gate.v03 import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Convenience entry point: run the module from this repository root."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "american_lion_mtDNA"))
from animal_aadr.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

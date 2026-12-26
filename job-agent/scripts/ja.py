#!/usr/bin/env python3
"""Entry point: python ja.py <command> ..."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from jobagent.cli import main  # noqa: E402

if __name__ == "__main__":
    main()

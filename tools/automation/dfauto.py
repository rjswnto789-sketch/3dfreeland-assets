#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Direct launcher: python3 tools/automation/dfauto.py <command> [options]."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tools.automation.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())

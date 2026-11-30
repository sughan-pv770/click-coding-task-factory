#!/bin/bash
set -uo pipefail

export PYTHONDONTWRITEBYTECODE=1
find /app/src -name '*.pyc' -delete 2>/dev/null || true

mkdir -p /logs/verifier
python3 /tests/grade.py

#!/usr/bin/env bash
set -euo pipefail
exec python3 -B "$(cd "$(dirname "$0")" && pwd)/guard_test.py"

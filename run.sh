#!/bin/sh
# SwarmDesk — zero-dependency run script (Python 3.12 standard library).
set -e
cd "$(dirname "$0")"
exec python3 -m app.server

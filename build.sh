#!/usr/bin/env bash
# Rebuild everything from data/raw: models + tests, analyses, readout.
set -euo pipefail
cd "$(dirname "$0")"
export DO_NOT_TRACK=1
(cd dbt && DBT_PROFILES_DIR=. dbt build)
for s in questions incrementality root_cause bonus readout; do python analysis/$s.py > /dev/null; echo "ok $s"; done
python docs/make_dictionary.py

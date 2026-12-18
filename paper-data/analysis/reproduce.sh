#!/bin/sh
# Rebuild the paper's numbers from the released data and compare them with analysis/outputs/.
# Needs Python 3.11+ and numpy (pip install -r paper-data/analysis/requirements.txt). No API calls.
#   sh paper-data/analysis/reproduce.sh [workdir]
set -e
A="$(cd "$(dirname "$0")" && pwd)"
W="${1:-$(mktemp -d)/rt-work}"
python3 "$A/make_layout.py" "$W"
export RT_ROOT="$W"
for s in blind_analysis human_stance robustness sensitivity_p2 aggregate_coding; do
  echo "== $s"; python3 "$A/$s.py" > "$W/$s.log" 2>&1 || { tail -20 "$W/$s.log"; exit 1; }
done
status=0
for f in blind-numbers.tex human-numbers.tex robust-numbers.tex sens2-numbers.tex tab-conditions.tex tab-contrib.tex; do
  if cmp -s "$A/outputs/$f" "$W/paper-2-roundtable/figures/$f"; then echo "same: $f"; else echo "DIFFERS: $f"; status=1; fi
done
echo "revision-numbers.tex comes from earlier protocol runs that are not released (see README.md)."
exit $status

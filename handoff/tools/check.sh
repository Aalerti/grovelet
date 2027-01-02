#!/bin/bash
# lint + types + tests in parallel
cd /home/user/grovelet/backend
d=$(mktemp -d)
(uv run --locked ruff check . && uv run --locked ruff format --check .) >$d/ruff 2>&1 & a=$!
uv run --locked mypy src tests >$d/mypy 2>&1 & b=$!
uv run --locked pytest -q --tb=short --ignore tests/test_sync_convergence.py >$d/pytest 2>&1 & c=$!
e=; if [ -f tests/test_sync_convergence.py ]; then for h in "0 or 1" "not (0 or 1)"; do uv run --locked pytest -q --tb=short tests/test_sync_convergence.py -k "$h" >"$d/conv${#e}" 2>&1 & e="$e $!"; done; fi
rc=0; wait $a || { rc=1; cat $d/ruff; }; wait $b || { rc=1; head -30 $d/mypy; }; wait $c || { rc=1; tail -60 $d/pytest; }
for x in $e; do wait $x || { rc=1; tail -40 $d/conv*; }; done; tail -qn1 $d/conv* 2>/dev/null
echo "rc=$rc $(tail -1 $d/mypy) | $(tail -1 $d/pytest)"; exit $rc

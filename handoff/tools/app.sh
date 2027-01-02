#!/bin/bash
# format + analyze + test in parallel; $@ = test args
cd /home/user/grovelet/app; export PATH=/opt/fl/flutter/bin:$PATH
d=$(mktemp -d); dart format lib test >$d/f 2>&1
flutter analyze >$d/a 2>&1 & a=$!
flutter test "$@" >$d/t 2>&1 & t=$!
rc=0
wait $a || { rc=1; grep -E '•' $d/a | head -40; }
wait $t || { rc=1; grep -vE '^\s*$' $d/t | tail -60; }
echo "rc=$rc $(tail -1 $d/f) | $(tail -1 $d/a) | $(tr '\r' '\n' <$d/t | tail -1)"; exit $rc

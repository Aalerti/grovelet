#!/bin/bash
# usage: ci.sh "subject" ["body"] : fix format, check, commit everything
cd /home/user/grovelet/backend; export UV_SYSTEM_CERTS=1; unset UV_NATIVE_TLS
uv run --locked ruff check --fix -q .; uv run --locked ruff format -q .
/tmp/claude-0/s/815064419472/scratchpad/check.sh || exit 1
cd .. && git add -A && git status --short && git commit -q -m "$1" ${2:+-m "$2"} -m "$(cat /tmp/claude-0/s/815064419472/scratchpad/trailer)" && git diff --shortstat HEAD~1

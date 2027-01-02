#!/bin/bash
# server.sh <port>: a fresh backend for tests in a new directory
d=$(mktemp -d); cd $d; GROVELET_VAULT_DIR=$d/vault GROVELET_DB_PATH=$d/g.db GROVELET_API_TOKEN=test GROVELET_SCHEDULER_ENABLED=false exec /home/user/grovelet/backend/.venv/bin/uvicorn grovelet.main:app --port $1 --log-level warning

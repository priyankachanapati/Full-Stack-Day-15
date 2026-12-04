#!/usr/bin/env bash
# Usage: ./scan.sh <label>   Writes reports to ../03-Evidence/scans/<label>. Tools run through uvx/npm, not as project dependencies.
set -u
cd "$(dirname "$0")"; out="$PWD/../03-Evidence/scans/$1"; mkdir -p "$out"
run() { local f=$1; shift; { echo "\$ $*"; "$@" 2>&1; echo "[exit $?]"; } | sed -E "s#$PWD/##g" | tee "$out/$f" | tail -${LINES_SHOWN:-14}; }
run bandit.txt uvx -q bandit -r backend/src backend/migrations backend/agent_eval agent-activities/activities
run semgrep.txt uvx -q semgrep scan --metrics=off --error --config p/python --config p/security-audit --config p/secrets --config p/typescript --config p/react --exclude node_modules --exclude .venv backend/src backend/migrations backend/agent_eval agent-activities/activities frontend/src frontend/scripts
(cd backend && uv export -q --no-hashes --no-emit-project --all-groups) > "$out/requirements-audited.txt"
run pip-audit.txt uvx -q pip-audit --no-deps --disable-pip -r "$out/requirements-audited.txt"
run npm-audit.txt npm --prefix frontend audit

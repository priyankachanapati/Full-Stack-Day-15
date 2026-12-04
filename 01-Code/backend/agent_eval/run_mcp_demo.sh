#!/usr/bin/env bash
# Starts the ticket MCP server (stdio) on the demo database for an MCP client such as the
# MCP Inspector. Secrets are read from private files made by inspector_setup.py, so no secret
# appears in the client's command, arguments or environment fields.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
demo="$here/inspector-demo"
export JWT_SECRET="$(cat "$demo/jwt-secret")"
export DATABASE_URL="sqlite:///$demo/demo.db"
export TICKET_MCP_TOKEN_FILE="$demo/.mcp-token"
export TICKET_MCP_SOURCE="${TICKET_MCP_SOURCE:-mcp-inspector}"
export PYTHONPATH="$here/src"
exec "$here/.venv/bin/python" -m ticket_api.agent.mcp_server

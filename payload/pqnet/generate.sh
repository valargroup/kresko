#!/usr/bin/env bash
# Mines n blocks (default 1) on the primary through its open JSON-RPC.
set -euo pipefail
curl -fsS -H 'content-type: application/json' \
  --data "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"generate\",\"params\":[${1:-1}]}" \
  http://127.0.0.1:18232
echo

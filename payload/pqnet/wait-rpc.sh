#!/usr/bin/env bash
# Waits up to two minutes for a local zakurad JSON-RPC port to answer.
# Usage: wait-rpc.sh <port> [port ...]
set -euo pipefail
for port in "$@"; do
  for _ in $(seq 1 120); do
    curl -fsS --max-time 2 -H 'content-type: application/json' \
      --data '{"jsonrpc":"2.0","id":1,"method":"getblockcount","params":[]}' \
      "http://127.0.0.1:$port" >/dev/null 2>&1 && continue 2
    sleep 1
  done
  echo "zakurad RPC on port $port did not answer within 120s" >&2
  exit 1
done

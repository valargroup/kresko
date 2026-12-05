#!/usr/bin/env bash
# Waits for the primary's RPC, mines to height 101 so coinbase is spendable, and records
# the chain ID: block 2's hash, because the Regtest genesis block never changes.
set -euo pipefail
rpc() {
  curl -fsS -H 'content-type: application/json' \
    --data "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$1\",\"params\":${2:-[]}}" \
    http://127.0.0.1:18232 | jq -r .result
}
for _ in $(seq 1 120); do rpc getblockcount >/dev/null 2>&1 && break; sleep 1; done
tip=$(rpc getblockcount)
if [ "$tip" -lt 101 ]; then rpc generate "[$((101 - tip))]" >/dev/null; fi
chain_id=$(rpc getblockhash '[2]')
echo "$chain_id" > /var/lib/pqnet/chain_id
echo "{\"chain_id\":\"$chain_id\",\"tip\":$(rpc getblockcount)}"

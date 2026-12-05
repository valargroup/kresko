#!/usr/bin/env bash
# Prints the network's state as one JSON object.
set -uo pipefail
ip=$(curl -fsS --max-time 2 http://169.254.169.254/metadata/v1/interfaces/public/0/ipv4/address 2>/dev/null || hostname -I | cut -d' ' -f1)
node() {
  local port=$1
  curl -fsS --max-time 5 -H 'content-type: application/json' \
    --data '{"jsonrpc":"2.0","id":1,"method":"getblockchaininfo","params":[]}' \
    "http://127.0.0.1:$port" | jq -c '.result | {blocks, bestblockhash, chain,
      nu7_1: .upgrades.fffffffe}' 2>/dev/null || echo null
}
lightd=$(/opt/pqnet/bin/grpcurl -plaintext -max-time 5 127.0.0.1:9067 \
  cash.z.wallet.sdk.rpc.CompactTxStreamer/GetLightdInfo 2>/dev/null | jq -c . || echo null)
units=$(for u in pqnet-primary pqnet-peer pqnet-lightwalletd pqnet-miner.timer; do
  printf '"%s":"%s",' "$u" "$(systemctl is-active "$u")"; done)
cat <<JSON | jq .
{
  "builds": {"zakura": "$(cat /opt/pqnet/builds/zakura 2>/dev/null)",
             "lightwalletd": "$(cat /opt/pqnet/builds/lightwalletd 2>/dev/null)"},
  "chain_id": "$(cat /var/lib/pqnet/chain_id 2>/dev/null)",
  "primary": $(node 18232),
  "peer": $(node 18252),
  "lightwalletd": ${lightd:-null},
  "units": {${units%,}},
  "endpoints": {
    "lightwalletd_grpc": "$ip:9067 (plaintext)",
    "primary_rpc": "http://$ip:18232",
    "peer_rpc": "http://$ip:18252",
    "primary_p2p": "$ip:18444",
    "ssh": "root@$ip"
  }
}
JSON

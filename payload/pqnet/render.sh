#!/usr/bin/env bash
# Renders zakurad.toml.in for one pqnet node.
# Usage: render.sh <template> <name> <p2p_port> <rpc_port> [peer ...] > zakurad.toml
set -euo pipefail
template=$1 name=$2 p2p=$3 rpc=$4
shift 4
peers=""
for peer in "$@"; do peers+="${peers:+, }\"${peer}\""; done
sed -e "s|@NAME@|${name}|g" -e "s|@P2P_PORT@|${p2p}|g" -e "s|@RPC_PORT@|${rpc}|g" \
  -e "s|@PEERS@|${peers}|g" "${template}"

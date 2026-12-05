#!/usr/bin/env bash
# Renders the node configs and installs the systemd units. Idempotent.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p /etc/pqnet /var/lib/pqnet/{primary,peer,lightwalletd}
"$here/render.sh" "$here/zakurad.toml.in" primary 18444 18232 > /etc/pqnet/primary.toml
"$here/render.sh" "$here/zakurad.toml.in" peer 18454 18252 127.0.0.1:18444 > /etc/pqnet/peer.toml
# lightwalletd reads the node's RPC address from a zcashd-style file. Zakura ignores the
# credentials because cookie auth is off.
printf 'rpcbind=127.0.0.1\nrpcport=18232\nrpcuser=pqnet\nrpcpassword=pqnet\n' > /etc/pqnet/zcash.conf
cp "$here"/systemd/* /etc/systemd/system/
install -m 0755 "$here/generate.sh" /opt/pqnet/bin/pqnet-generate
systemctl daemon-reload
systemctl enable --quiet pqnet-primary pqnet-peer pqnet-lightwalletd pqnet-miner.timer

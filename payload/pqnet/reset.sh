#!/usr/bin/env bash
# Starts a new chain: stops everything, deletes chain, index and cache state, restarts and
# bootstraps. The builds stay.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
systemctl stop pqnet-miner.timer pqnet-lightwalletd pqnet-peer pqnet-primary
rm -rf /var/lib/pqnet/primary /var/lib/pqnet/peer /var/lib/pqnet/lightwalletd /var/lib/pqnet/chain_id
mkdir -p /var/lib/pqnet/{primary,peer,lightwalletd}
systemctl start pqnet-primary
"$here/bootstrap.sh"
systemctl start pqnet-peer pqnet-lightwalletd pqnet-miner.timer

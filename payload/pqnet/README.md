# pqnet payload

Shipped to `/root/kresko/pqnet` on the pqnet droplet by `fleets/pqnet.py`. The
droplet boots from a `zakura-pr-node-*` image, which has the Rust toolchain, a
clone at `/root/zakura` and a warm cargo cache at `/root/cargo-target`.

| File | Role |
|---|---|
| `build.sh` | Builds pushed Zakura and lightwalletd SHAs into `/opt/pqnet/bin` |
| `install.sh` | Renders configs into `/etc/pqnet` and installs the systemd units |
| `bootstrap.sh` | Waits for RPC, mines to height 101, records the chain ID |
| `reset.sh` | Wipes chain and index state, restarts, bootstraps |
| `wait-rpc.sh` | Waits for local zakurad RPC ports to answer |
| `status.sh` | Prints builds, tips, lightwalletd info and endpoints as JSON |
| `zakurad.toml.in`, `render.sh` | Node config template (open RPC, Regtest params) |
| `systemd/` | Primary, peer, lightwalletd and the 25-second block timer |

Ports, all on `0.0.0.0` with no auth: primary P2P 18444 and JSON-RPC 18232, peer
P2P 18454 and JSON-RPC 18252, lightwalletd gRPC 9067 (plaintext) and HTTP 9068.

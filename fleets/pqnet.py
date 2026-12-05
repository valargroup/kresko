#!/usr/bin/env python3
"""pqnet: the team's from-scratch PQ Regtest network on one DigitalOcean droplet.

Every upgrade through NU7.1, plus post-quantum (PQ) transparent outputs, is active
from block 2. The droplet builds pushed Zakura and lightwalletd SHAs, runs a primary
and a peer zakurad plus lightwalletd, and mines a block every 25 seconds. Everything
listens on 0.0.0.0 without auth or TLS. Only one pqnet exists at a time.

    uv run fleets/pqnet.py up --zakura evan/pqnet --lightwalletd evan/pq-compact
    uv run fleets/pqnet.py deploy --zakura evan/pqnet
    uv run fleets/pqnet.py status | reset | generate 10 | ssh | collect | down

The plan lives in valar's art/inbox/pq-trans/testnet/README.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from kresko import DigitalOcean, Fleet
from kresko.providers import DigitalOceanClient, DigitalOceanProvider
from kresko.sync import sync_provider

FLEET = "pqnet"
ROLE = "pqnet"
# Team members' DigitalOcean account keys. `greg` stays off: he no longer works here.
SSH_KEYS = ["evan", "roman", "adam", "dev"]
DEFAULT_SIZE = "c-8"
# Regions that have a recent zakura-pr-node image, in order of preference.
REGIONS = ["nyc1", "sfo3"]
IMAGE_PREFIX = "zakura-pr-node-"
REPOS = {
    "zakura": "https://github.com/zakura-core/zakura.git",
    "lightwalletd": "https://github.com/valargroup/lightwalletd.git",
}
PAYLOAD = Path(__file__).resolve().parent.parent / "payload" / "pqnet"
REMOTE_PAYLOAD = "/root/kresko/pqnet"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
COLLECT_PATHS = ["/var/lib/pqnet/lightwalletd/server.log", "/root/pqnet-journal.log",
                 "/opt/pqnet/builds", "/var/lib/pqnet/chain_id"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Operate pqnet, the PQ Regtest testnet")
    sub = parser.add_subparsers(dest="action", required=True)
    up = sub.add_parser("up", help="create the droplet, build, start and bootstrap")
    up.add_argument("--zakura", required=True, help="pushed Zakura branch, tag or SHA")
    up.add_argument("--lightwalletd", required=True, help="pushed lightwalletd branch, tag or SHA")
    up.add_argument("--region", choices=REGIONS, help="default: first region with an image")
    up.add_argument("--size", default=DEFAULT_SIZE)
    deploy = sub.add_parser("deploy", help="rebuild refs on the droplet and restart; keeps the chain")
    deploy.add_argument("--zakura", help="pushed Zakura branch, tag or SHA")
    deploy.add_argument("--lightwalletd", help="pushed lightwalletd branch, tag or SHA")
    sub.add_parser("reset", help="wipe chain and index state, restart, mine 101 blocks")
    generate = sub.add_parser("generate", help="mine n blocks now")
    generate.add_argument("n", type=int)
    sub.add_parser("status", help="builds, tips, lightwalletd info, endpoints")
    sub.add_parser("ssh", help="open a shell on the droplet")
    sub.add_parser("collect", help="pull logs into ~/.kresko/fleets/pqnet/data/<timestamp>")
    down = sub.add_parser("down", help="collect, then delete the droplet")
    down.add_argument("--no-collect", action="store_true")
    args = parser.parse_args(argv)

    use_valar_token()
    if args.action == "up":
        return cmd_up(args)
    droplet = require_live()
    ip = droplet["public_ip"]
    if args.action == "deploy":
        return cmd_deploy(ip, args)
    if args.action == "reset":
        return remote(ip, f"bash {REMOTE_PAYLOAD}/reset.sh && bash {REMOTE_PAYLOAD}/status.sh")
    if args.action == "generate":
        return remote(ip, f"/opt/pqnet/bin/pqnet-generate {int(args.n)}")
    if args.action == "status":
        print(f"droplet: {droplet['name']} {ip}, up {age(droplet)}")
        return remote(ip, f"bash {REMOTE_PAYLOAD}/status.sh")
    if args.action == "ssh":
        return subprocess.call(ssh_args(ip))
    if args.action == "collect":
        return cmd_collect(ip)
    if args.action == "down":
        if not args.no_collect:
            cmd_collect(ip)
        result = make_fleet().down()
        print(json.dumps(result, indent=2))
        return 0 if result.get("ok", True) and not result.get("errors") else 1
    raise AssertionError(args.action)


def use_valar_token() -> None:
    """Pins provisioning to the valar DigitalOcean account."""
    token = os.environ.get("VALAR_DO_TOKEN")
    if not token:
        raise SystemExit("VALAR_DO_TOKEN is not set; pqnet lives in the valar DigitalOcean account")
    os.environ["DIGITALOCEAN_TOKEN"] = token


def make_fleet(image: int | str = "", region: str = REGIONS[0], size: str = DEFAULT_SIZE) -> Fleet:
    fleet = Fleet(FLEET, tags=["pqnet"], ssh={"key_names": SSH_KEYS,
                                               "key_path": os.environ.get("KRESKO_SSH_KEY_PATH", "")})
    fleet.add(ROLE, count=1, provider=DigitalOcean(region=region, size=size, image=image))
    return fleet


def live_droplets() -> list[dict[str, Any]]:
    """Every kresko droplet tagged fleet-pqnet, read from DigitalOcean itself.

    The local asset store is per machine, so it is refreshed here: an operator on
    another machine sees, and can drive, a pqnet someone else created.
    """
    sync_provider(DigitalOceanProvider())
    raw = DigitalOceanClient().list_droplets_by_tag(f"fleet-{FLEET}")
    out = []
    for droplet in raw:
        if "kresko" not in (droplet.get("tags") or []):
            continue
        v4 = droplet.get("networks", {}).get("v4", [])
        ip = next((n["ip_address"] for n in v4 if n.get("type") == "public"), "")
        out.append({"name": droplet["name"], "id": droplet["id"], "public_ip": ip,
                    "created_at": droplet.get("created_at", ""), "status": droplet.get("status")})
    return out


def require_live() -> dict[str, Any]:
    droplets = live_droplets()
    if not droplets:
        raise SystemExit("no pqnet is up; start one with `pqnet.py up`")
    return droplets[0]


def age(droplet: dict[str, Any]) -> str:
    try:
        created = dt.datetime.fromisoformat(droplet["created_at"].replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return "unknown"
    return str(dt.datetime.now(dt.timezone.utc) - created).split(".")[0]


def resolve_ref(repo: str, ref: str) -> str:
    """Resolves a pushed branch or tag to its SHA. A full SHA passes through; the
    droplet's fetch fails if it was never pushed."""
    if SHA_RE.match(ref):
        return ref
    out = subprocess.run(["git", "ls-remote", REPOS[repo], f"refs/heads/{ref}", f"refs/tags/{ref}"],
                         capture_output=True, text=True, check=True).stdout.split()
    if not out:
        raise SystemExit(f"{repo} ref {ref!r} is not pushed to {REPOS[repo]}; push it first")
    return out[0]


def newest_image(region: str | None) -> tuple[int, str, str]:
    """The newest zakura-pr-node snapshot: build dependencies and a warm cargo cache."""
    client = DigitalOceanClient()
    body = client._request("GET", "/snapshots?resource_type=droplet&per_page=200")
    snaps = [s for s in body.get("snapshots", []) if s["name"].startswith(IMAGE_PREFIX)]
    for candidate in [region] if region else REGIONS:
        here = [s for s in snaps if candidate in s.get("regions", [])]
        if here:
            best = max(here, key=lambda s: s["created_at"])
            return int(best["id"]), best["name"], candidate
    raise SystemExit(f"no {IMAGE_PREFIX}* image in {region or REGIONS}")


def ssh_args(ip: str, command: str | None = None) -> list[str]:
    args = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
            "-o", "LogLevel=ERROR", "-o", "ServerAliveInterval=30", f"root@{ip}"]
    return args + ([command] if command else [])


def remote(ip: str, command: str) -> int:
    return subprocess.call(ssh_args(ip, command))


def wait_for_ssh(ip: str, timeout: float = 300) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if subprocess.call(ssh_args(ip, "true"), stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL) == 0:
            return
        time.sleep(5)
    raise SystemExit(f"SSH to {ip} did not come up within {timeout:.0f}s")


def build_command(zakura_sha: str, lwd_sha: str) -> str:
    # The image's boot-time cloud-init may still be running; let it finish first.
    return (f"cloud-init status --wait >/dev/null 2>&1; "
            f"bash {REMOTE_PAYLOAD}/build.sh {shlex.quote(zakura_sha)} {shlex.quote(lwd_sha)} "
            f"2>&1 | tee -a /root/pqnet-build.log; test ${{PIPESTATUS[0]}} -eq 0")


def cmd_up(args: argparse.Namespace) -> int:
    existing = live_droplets()
    if existing:
        d = existing[0]
        raise SystemExit(
            f"pqnet is already up: {d['name']} at {d['public_ip']} (droplet {d['id']}), "
            f"up {age(d)}. Use `deploy`, `reset` or `down`.")
    zakura_sha = resolve_ref("zakura", args.zakura)
    lwd_sha = resolve_ref("lightwalletd", args.lightwalletd)
    image, image_name, region = newest_image(args.region)
    print(f"zakura {zakura_sha}, lightwalletd {lwd_sha}")
    print(f"creating {ROLE}-0: {args.size} in {region} from {image_name}")
    fleet = make_fleet(image=image, region=region, size=args.size)
    result = fleet.up()
    if not result.get("ok"):
        print(json.dumps(result, indent=2))
        return 1
    ip = require_live()["public_ip"]
    wait_for_ssh(ip)
    deployed = fleet.deploy(str(PAYLOAD))
    if not deployed.get("ok", True):
        print(json.dumps(deployed, indent=2))
        return 1
    steps = [
        build_command(zakura_sha, lwd_sha),
        f"bash {REMOTE_PAYLOAD}/install.sh",
        "systemctl start pqnet-primary",
        f"bash {REMOTE_PAYLOAD}/bootstrap.sh",
        "systemctl start pqnet-peer pqnet-lightwalletd pqnet-miner.timer",
        f"bash {REMOTE_PAYLOAD}/wait-rpc.sh 18252",
        "sleep 5",
        f"bash {REMOTE_PAYLOAD}/status.sh",
    ]
    return remote(ip, " && ".join(steps))


def cmd_deploy(ip: str, args: argparse.Namespace) -> int:
    if not (args.zakura or args.lightwalletd):
        raise SystemExit("deploy needs --zakura, --lightwalletd or both")
    zakura_sha = resolve_ref("zakura", args.zakura) if args.zakura else "-"
    lwd_sha = resolve_ref("lightwalletd", args.lightwalletd) if args.lightwalletd else "-"
    deployed = make_fleet().deploy(str(PAYLOAD))
    if not deployed.get("ok", True):
        print(json.dumps(deployed, indent=2))
        return 1
    restart = []
    if zakura_sha != "-":
        restart += ["pqnet-primary", "pqnet-peer"]
    if lwd_sha != "-" or zakura_sha != "-":
        restart += ["pqnet-lightwalletd"]
    steps = [
        build_command(zakura_sha, lwd_sha),
        f"bash {REMOTE_PAYLOAD}/install.sh",
        f"systemctl restart {' '.join(restart)}",
        f"bash {REMOTE_PAYLOAD}/wait-rpc.sh 18232 18252",
        "sleep 5",
        f"bash {REMOTE_PAYLOAD}/status.sh",
    ]
    return remote(ip, " && ".join(steps))


def cmd_collect(ip: str) -> int:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = make_fleet().dir / "data" / stamp
    dest.mkdir(parents=True, exist_ok=True)
    remote(ip, "journalctl -u 'pqnet-*' --no-pager -o short-iso > /root/pqnet-journal.log; "
               f"bash {REMOTE_PAYLOAD}/status.sh > /root/pqnet-status.json")
    for path in [*COLLECT_PATHS, "/root/pqnet-status.json", "/root/pqnet-build.log"]:
        subprocess.call(["scp", "-r", "-q", "-o", "StrictHostKeyChecking=no",
                         "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
                         f"root@{ip}:{path}", str(dest)])
    print(f"collected into {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

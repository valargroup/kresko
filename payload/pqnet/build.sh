#!/usr/bin/env bash
# Builds pushed refs into /opt/pqnet/bin. Either component may be skipped by passing "-".
# Usage: build.sh <zakura_sha|-> <lightwalletd_sha|->
set -euo pipefail
zakura_sha=$1 lwd_sha=$2
GO_VERSION=1.27.4
ZAKURA_REPO=https://github.com/zakura-core/zakura.git
LWD_REPO=https://github.com/valargroup/lightwalletd.git
# Features the pqnet node needs, passed only where the checked-out crate still has them:
# `pq` disappears once Zakura builds post-quantum support unconditionally.
ZAKURA_FEATURES=(pq nu7-1-placeholder)
mkdir -p /opt/pqnet/bin /opt/pqnet/builds
export PATH=/root/.cargo/bin:/usr/local/go/bin:$PATH

# Fetches one exact SHA into a clone; GitHub serves any reachable commit by SHA.
checkout() {
  local dir=$1 repo=$2 sha=$3
  [ -d "$dir/.git" ] || git clone --quiet "$repo" "$dir"
  git -C "$dir" remote set-url origin "$repo"
  git -C "$dir" fetch --quiet --no-tags origin "$sha"
  git -C "$dir" checkout --quiet --detach "$sha"
  git -C "$dir" clean -fdq
}

if [ "$zakura_sha" != "-" ]; then
  checkout /root/zakura "$ZAKURA_REPO" "$zakura_sha"
  features=()
  for feature in "${ZAKURA_FEATURES[@]}"; do
    grep -q "^${feature} = " /root/zakura/crates/zakurad/Cargo.toml && features+=("$feature")
  done
  if ! grep -q "^nu7-1-placeholder = " /root/zakura/crates/zakurad/Cargo.toml; then
    echo "zakura $zakura_sha has no nu7-1-placeholder feature; it cannot validate NU7.1" >&2
    exit 1
  fi
  (cd /root/zakura && CARGO_TARGET_DIR=/root/cargo-target \
    cargo build --release --locked -p zakura --features "$(IFS=,; echo "${features[*]}")")
  install -m 0755 /root/cargo-target/release/zakurad /opt/pqnet/bin/zakurad.new
  mv /opt/pqnet/bin/zakurad.new /opt/pqnet/bin/zakurad
  echo "$zakura_sha" > /opt/pqnet/builds/zakura
  /opt/pqnet/bin/zakurad --version
fi

if [ "$lwd_sha" != "-" ]; then
  if ! /usr/local/go/bin/go version 2>/dev/null | grep -q "go${GO_VERSION} "; then
    curl -fsSL "https://go.dev/dl/go${GO_VERSION}.linux-amd64.tar.gz" -o /root/go.tar.gz
    rm -rf /usr/local/go && tar -C /usr/local -xzf /root/go.tar.gz && rm /root/go.tar.gz
  fi
  checkout /root/lightwalletd "$LWD_REPO" "$lwd_sha"
  (cd /root/lightwalletd && GOTOOLCHAIN=auto go build -o /opt/pqnet/bin/lightwalletd.new .)
  mv /opt/pqnet/bin/lightwalletd.new /opt/pqnet/bin/lightwalletd
  echo "$lwd_sha" > /opt/pqnet/builds/lightwalletd
  [ -x /opt/pqnet/bin/grpcurl ] || GOBIN=/opt/pqnet/bin GOTOOLCHAIN=auto \
    go install github.com/fullstorydev/grpcurl/cmd/grpcurl@v1.9.3
fi

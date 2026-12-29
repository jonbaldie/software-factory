#!/usr/bin/env bash
set -euo pipefail

destination=${1:?usage: install-search-tools.sh DESTINATION}
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64)
    target=x86_64-unknown-linux-musl
    fd_checksum=7e2d07fa2b8807642aaec67b7e2972a9fbe4db26fcb340a7372392db42b26694
    rg_checksum=54268ab4643c00a290a29b0086066d64b3f56236dd805ec64629a86f9bd29fd0
    ;;
  Linux-aarch64)
    target=aarch64-unknown-linux-musl
    fd_checksum=63ea52cb31586e6d98efa2f06d73d542f16c7d0c4af0f07b579aaf9714cf907a
    rg_checksum=374f1886be881e8e8683d7107278f7af1b6017fda75eb97de71f5783f42b0110
    ;;
  *)
    echo "::error::Pinned Pi search tools are available only for Linux x86_64 and aarch64." >&2
    exit 1
    ;;
esac

fd_version=10.5.2
rg_version=16.0.0
fd_asset="fd-v${fd_version}-${target}.tar.gz"
rg_asset="ripgrep-${rg_version}-${target}.tar.gz"
temporary=$(mktemp -d)
trap 'rm -rf "$temporary"' EXIT
mkdir -p "$destination"

curl -fsSL "https://github.com/sharkdp/fd/releases/download/v${fd_version}/${fd_asset}" \
  -o "$temporary/$fd_asset"
curl -fsSL "https://github.com/BurntSushi/ripgrep/releases/download/${rg_version}/${rg_asset}" \
  -o "$temporary/$rg_asset"
printf '%s  %s\n' "$fd_checksum" "$temporary/$fd_asset" "$rg_checksum" "$temporary/$rg_asset" \
  | sha256sum -c -

tar -xzf "$temporary/$fd_asset" -C "$temporary"
tar -xzf "$temporary/$rg_asset" -C "$temporary"
install -m 755 "$temporary/${fd_asset%.tar.gz}/fd" "$destination/fd"
install -m 755 "$temporary/${rg_asset%.tar.gz}/rg" "$destination/rg"

"$destination/fd" --version | grep -q "^fd $fd_version"
"$destination/rg" --version | grep -q "^ripgrep $rg_version"

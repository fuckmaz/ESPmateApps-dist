#!/usr/bin/env bash
# Publishes from this computer — there is no CI. Run it after a hand-over
# (ESPmateApps' tools/handover.sh calls it), or on its own to refresh the
# download counts that order the store:
#
#   tools/publish-local.sh       needs gh (logged in), openssl, python3 and the
#                                signing key at ~/.config/espmate/
#
# 1. tools/publish.py: a release for every new build, the counts, the signed
#    catalog, the store's web page.
# 2. The signature is checked against the public key, here, before anything
#    goes out: a catalog that does not verify is refused by every device.
# 3. The site is pushed to the gh-pages branch, which GitHub Pages serves as
#    it is (.nojekyll): one commit, replaced each time.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
keydir="${ESPMATE_KEYS:-$HOME/.config/espmate}"
key="$keydir/appstore-signing-key.pem"
pub="$keydir/appstore-signing-key.pub.pem"
[ -r "$key" ] || { echo "no signing key at $key"; exit 1; }

site="$(mktemp -d)/site"
SIGNING_KEY="$(cat "$key")" GITHUB_REPOSITORY=fuckmaz/ESPmateApps-dist \
    python3 -B "$here/tools/publish.py" "$site"

# r || s back to DER, and verified with the public key, as the device will.
python3 -I - "$site/catalog.sig" "$site/catalog.sig.der" <<'PY'
import sys
raw = open(sys.argv[1], "rb").read()
assert len(raw) == 64, "catalog.sig is %d bytes, not 64" % len(raw)
def integer(b):
    b = b.lstrip(b"\x00") or b"\x00"
    if b[0] & 0x80:
        b = b"\x00" + b
    return b"\x02" + bytes([len(b)]) + b
body = integer(raw[:32]) + integer(raw[32:])
open(sys.argv[2], "wb").write(b"\x30" + bytes([len(body)]) + body)
PY
openssl dgst -sha256 -verify "$pub" -signature "$site/catalog.sig.der" "$site/catalog.json" > /dev/null \
    || { echo "catalog.sig does not verify: nothing published"; exit 1; }
rm "$site/catalog.sig.der"
touch "$site/.nojekyll"

git -C "$site" init -q -b gh-pages
git -C "$site" add -A
git -C "$site" commit -q -m "site: from $(git -C "$here" rev-parse --short HEAD)"
git -C "$site" push -q -f "$(git -C "$here" remote get-url origin)" gh-pages
echo "published: https://fuckmaz.github.io/ESPmateApps-dist/ (Pages takes a minute)"

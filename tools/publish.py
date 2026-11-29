#!/usr/bin/env python3
"""
Publishes what ESPmateApps' CI hands over in incoming/:

    tools/publish.py SITE        (in GitHub Actions: GH_TOKEN, SIGNING_KEY)

1. Every build becomes an asset of a release named <id>-<version>. A build,
   once published, is never replaced: the same version against the same SDK is
   the same file for good, so a device that checked its SHA-256 yesterday checks
   the same one today. A change ships as a new version.
2. Download counts are read back from the releases — GitHub keeps them — and
   summed per app across its versions. That is what orders the Apps list.
3. SITE/catalog.json is written, and SITE/catalog.sig: an ECDSA P-256
   signature (SHA-256) over catalog.json's exact bytes, as the 64 raw bytes
   r || s — the form PSA's psa_verify_message() takes on the device, which
   holds the public key; a catalog that does not verify is not read.
4. Screenshots are copied to SITE/apps/<id>/.

GitHub Pages serves SITE.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INCOMING = os.path.join(ROOT, "incoming")
SITE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "site"))
REPO = os.environ.get("GITHUB_REPOSITORY", "fuckmaz/ESPmateApps-dist")
DRY = "--dry-run" in sys.argv


def gh(*args, check=True):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit("gh %s: %s" % (" ".join(args), r.stderr.strip()))
    return r


def releases():
    """tag -> {asset name -> {"url", "downloads"}}"""
    out = {}
    page = 1
    while True:
        r = gh("api", "repos/%s/releases?per_page=100&page=%d" % (REPO, page))
        batch = json.loads(r.stdout)
        for rel in batch:
            out[rel["tag_name"]] = {a["name"]: {"url": a["browser_download_url"],
                                                "downloads": a["download_count"]}
                                    for a in rel["assets"]}
        if len(batch) < 100:
            return out
        page += 1


def raw_signature(der):
    """DER SEQUENCE { INTEGER r, INTEGER s } -> r || s, 32 bytes each."""
    assert der[0] == 0x30
    i = 2 if der[1] < 0x80 else 3
    out = b""
    for _ in range(2):
        assert der[i] == 0x02
        n = der[i + 1]
        v = der[i + 2:i + 2 + n].lstrip(b"\x00")
        out += v.rjust(32, b"\x00")
        i += 2 + n
    return out


def sha256_of_url(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return hashlib.sha256(r.read()).hexdigest()


def main():
    if os.path.isdir(SITE):
        shutil.rmtree(SITE)
    os.makedirs(SITE)
    have = {} if DRY else releases()

    apps = []
    if not os.path.isdir(os.path.join(INCOMING, "apps")):
        sys.exit("incoming/ is empty: nothing handed over from ESPmateApps yet")
    for app_id in sorted(os.listdir(os.path.join(INCOMING, "apps"))):
        src = os.path.join(INCOMING, "apps", app_id)
        m = json.load(open(os.path.join(src, "manifest.json")))
        tag = "%s-%s" % (m["id"], m["version"])
        if not DRY and tag not in have:
            gh("release", "create", tag, "-R", REPO, "--title", "%s %s" % (m["name"], m["version"]),
               "--notes", m["summary"])
            have[tag] = {}
        builds = []
        for b in m.get("builds", []):
            local = os.path.join(src, b["file"])
            if DRY:
                b["url"] = "file://" + local
            elif b["file"] in have[tag]:
                # Published before: that file stands, whatever was built today.
                b["url"] = have[tag][b["file"]]["url"]
                sha = sha256_of_url(b["url"])
                if sha != b["sha256"]:
                    print("%s: kept the published %s (today's build differs)" % (tag, b["file"]))
                    b["sha256"] = sha
            else:
                gh("release", "upload", tag, local, "-R", REPO)
                b["url"] = "https://github.com/%s/releases/download/%s/%s" % (REPO, tag, b["file"])
                print("%s: published %s" % (tag, b["file"]))
            del b["file"]
            builds.append(b)
        if not builds:
            print("%s: no build to offer, left out" % m["id"])
            continue
        m["builds"] = builds
        m["downloads"] = sum(a["downloads"] for t, assets in have.items()
                             if t.startswith(m["id"] + "-") for a in assets.values())
        glyph = os.path.join(src, "glyph.svg")
        if os.path.isfile(glyph):
            os.makedirs(os.path.join(SITE, "apps", m["id"]), exist_ok=True)
            shutil.copy2(glyph, os.path.join(SITE, "apps", m["id"], "glyph.svg"))
            m["icon"]["svg"] = "apps/%s/glyph.svg" % m["id"]
        png = os.path.join(src, "icon.png")
        if os.path.isfile(png):
            # The icon as the device draws it, a brand's own mark included.
            os.makedirs(os.path.join(SITE, "apps", m["id"]), exist_ok=True)
            shutil.copy2(png, os.path.join(SITE, "apps", m["id"], "icon.png"))
            m["icon"]["png"] = "apps/%s/icon.png" % m["id"]
            # The device fetches it and checks it against the signed catalog.
            with open(png, "rb") as f:
                m["icon"]["png_sha256"] = hashlib.sha256(f.read()).hexdigest()
        shots = os.path.join(src, "screenshots")
        if os.path.isdir(shots):
            shutil.copytree(shots, os.path.join(SITE, "apps", m["id"]), dirs_exist_ok=True)
            m["screenshots"] = ["apps/%s/%s" % (m["id"], s) for s in sorted(os.listdir(shots))]
        apps.append(m)

    apps.sort(key=lambda a: (-a["downloads"], a["name"].lower()))
    catalog = {
        "format": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "popular": json.load(open(os.path.join(INCOMING, "popular.json"))),
        "apps": apps,
    }
    path = os.path.join(SITE, "catalog.json")
    with open(path, "w") as f:
        json.dump(catalog, f, separators=(",", ":"), ensure_ascii=False)

    key = os.environ.get("SIGNING_KEY")
    if key:
        with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as k:
            k.write(key)
        try:
            der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", k.name, path],
                                 check=True, capture_output=True).stdout
        finally:
            os.unlink(k.name)
        with open(os.path.join(SITE, "catalog.sig"), "wb") as f:
            f.write(raw_signature(der))
    elif not DRY:
        sys.exit("SIGNING_KEY is not set: an unsigned catalog would be refused by every device")

    # The store's web page, beside the catalog it reads.
    shutil.copy2(os.path.join(ROOT, "tools", "site", "index.html"), os.path.join(SITE, "index.html"))
    # Built-in wallpapers too big for the firmware: each device fetches them
    # onto its card once and checks the SHA-256 its firmware carries.
    walls = os.path.join(ROOT, "tools", "site", "wallpapers")
    if os.path.isdir(walls):
        shutil.copytree(walls, os.path.join(SITE, "wallpapers"), dirs_exist_ok=True)
    print("catalog: %d app(s), %d bytes" % (len(apps), os.path.getsize(path)))


if __name__ == "__main__":
    main()

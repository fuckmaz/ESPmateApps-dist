# ESPmateApps-dist

What the ESPmate AppStore serves: built apps and the signed catalog. No source
lives here.

- `https://fuckmaz.github.io/ESPmateApps-dist/catalog.json` — every app, its
  builds for each firmware line, and its downloads. `catalog.sig` is an ECDSA
  P-256 signature over it; ESPmate devices refuse a catalog that does not verify.
- Each app version is a release (`<id>-<version>`); its `.app.elf` files are
  the assets the devices download, and their download counts order the store.
- `incoming/` is written by ESPmateApps' CI; `tools/publish.py` turns it into
  the above (`.github/workflows/publish.yml`).

Published builds are never replaced: a change ships as a new version.

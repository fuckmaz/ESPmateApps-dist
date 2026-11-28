# ESPmateApps-dist

What the ESPmate AppStore serves: built apps and the signed catalog. No source
lives here.

- `https://fuckmaz.github.io/ESPmateApps-dist/catalog.json` — every app, its
  builds for each firmware line, and its downloads. `catalog.sig` is an ECDSA
  P-256 signature over it; ESPmate devices refuse a catalog that does not verify.
- Each app version is a release (`<id>-<version>`); its `.app.elf` files are
  the assets the devices download, and their download counts order the store.
- Everything is built and published from the owner's computer; there is no CI.
  ESPmateApps' `tools/handover.sh` builds every app and writes `incoming/`, and
  `tools/publish-local.sh` turns it into the above: releases, counts, the signed
  catalog (checked before it goes out), and the site on the `gh-pages` branch.

Published builds are never replaced: a change ships as a new version.

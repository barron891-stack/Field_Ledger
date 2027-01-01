# PF Map hosting

The public site is the static folder `docs/`. Cloudflare Workers serves that folder as static assets for `pfmap.app`. No Worker script, database, or live API is required.

## Cloudflare Workers

1. Keep `wrangler.toml` at the repo root. It names the Worker `pfmap`, sets the compatibility date, and points `assets.directory` at `docs`.
2. Store `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` as GitHub Actions secrets.
3. Push to `master`. `.github/workflows/deploy.yml` runs `wrangler deploy`.
4. Rebuild the site with `python scripts/build_pfmap.py` before publishing a map or training change, because the training catalog is exported from the local Pokédex database.

The Free plan limits that this site is built to stay inside:

- 20,000 files per deployment
- 25 MiB per file
- static asset requests do not use the Workers quota

`scripts/build_pfmap.py` fails the build if the file count or any file size crosses those limits.

## Caching

`docs/_headers` sets:

- HTML: revalidate on each visit
- hashed or long-lived CSS, JS, and map art: one year, immutable
- map data scripts: revalidate on each visit
- `data/`: five minutes, then revalidate

Cloudflare already compresses JSON and scripts. The map keeps its existing tile grid because each close-up tile is a 2048px image; packing those into atlases would exceed the 25 MiB file limit.

## Player data

Training levels and map filters stay in the browser. Export and Import on the Training page save or restore that local file. Nothing is sent to a server.

## Quota

There is no analytics script and no polling. Search and filters run in the browser against the files loaded at startup.

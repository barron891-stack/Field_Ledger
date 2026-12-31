# PF Map hosting

The public site is the static folder `docs/`. Cloudflare Pages should publish that folder for `pfmap.app`. No Worker, database, or live API is required.

## Cloudflare Pages

1. Connect the Field Ledger GitHub repo.
2. Leave the build command empty if `docs/` is already generated and committed. Run `python scripts/build_pfmap.py` locally first, because the training catalog is exported from the local Pokédex database.
3. Set the output directory to `docs`.
4. Attach the custom domain `pfmap.app`.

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

# Protected asset Worker

`worker.mjs` validates HMAC-signed download URLs issued by `server/core/download.py`, checks `private/asset-manifest.json`, handles `GET` and single `Range` requests, and streams approved files from the bound R2 bucket.

Direct hits to `/private/*` always return `403`. After signature verification passes, complete files up to 32 MB may cache internally in the Worker for 24 hours (signatures are still checked before every cache read; clients receive a private 5-minute `Cache-Control` header). `Range` requests and files over 32 MB read straight from R2. The allowlist manifest reloads automatically within 60 seconds.

Required bindings:

- R2 bucket `AKAINE_ASSETS`
- encrypted secret `ASSET_SIGNING_SECRET` (must match `ASSET_SIGNING_SECRET` in `server/.asset-signing.env`)
- optional text variable `ASSET_MANIFEST_KEY` (defaults to `private/asset-manifest.json`)

Required routes:

```text
assets.example.com/private/*
assets.example.com/protected/songs/*
```

Run the self-contained tests on Node 20+:

```text
node --test cloudflare/protected-assets/worker.test.mjs
```

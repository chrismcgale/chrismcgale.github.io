# Deploying mcgale.dev

Host: GitHub Pages, deployed by `.github/workflows/pages.yml` (see step 0).
Every push to `main` runs the build and the link check, then deploys `_site/`. A broken internal link stops the deploy.

Do the steps in this order. Steps 1 and 2 are on GitHub, step 3 is at Porkbun.

## 0. Install the workflow (once)
The session that built this couldn't push files under `.github/workflows/`, so the workflow sits at `deploy/pages.yml`. Move it:
```bash
mkdir -p .github/workflows && git mv deploy/pages.yml .github/workflows/pages.yml && git commit -m "Add Pages workflow" && git push
```

## 1. Switch Pages to GitHub Actions (once)
GitHub → `chrismcgale/chrismcgale.github.io` → **Settings → Pages → Build and deployment → Source: GitHub Actions**.

Then merge this branch to `main`. Check that **Actions** shows a green run and that https://chrismcgale.github.io serves the new site.

## 2. Verify the domain on your GitHub account (prevents domain takeover)
1. GitHub → your avatar → **Settings → Pages → Add a domain** → `mcgale.dev`.
2. GitHub shows a TXT record: host `_github-pages-challenge-chrismcgale`, plus a value. Keep the tab open.
3. Add that record at Porkbun (step 3a), wait a few minutes, then click **Verify**.

## 3. Porkbun DNS
Porkbun → **Domain Management** → `mcgale.dev` → **DNS**.

**a. Add the verification TXT record**

| Type | Host | Answer |
|---|---|---|
| TXT | `_github-pages-challenge-chrismcgale` | value from step 2 |

**b. Delete the parking records.** By default Porkbun points the domain at its parking page:
- `ALIAS` (or `A`) on the bare domain → `pixie.porkbun.com`
- `CNAME` on `*` → `pixie.porkbun.com`

Delete both. Also turn off **URL Forwarding** for the domain if it is on. Keep any `MX`/`TXT` records you use for email.

**c. Add the GitHub Pages records.** Leave Host blank for the bare domain:

| Type | Host | Answer |
|---|---|---|
| A | (blank) | `185.199.108.153` |
| A | (blank) | `185.199.109.153` |
| A | (blank) | `185.199.110.153` |
| A | (blank) | `185.199.111.153` |
| AAAA | (blank) | `2606:50c0:8000::153` |
| AAAA | (blank) | `2606:50c0:8001::153` |
| AAAA | (blank) | `2606:50c0:8002::153` |
| AAAA | (blank) | `2606:50c0:8003::153` |
| CNAME | `www` | `chrismcgale.github.io` |

## 4. Set the custom domain on the repo
Repo → **Settings → Pages → Custom domain** → `mcgale.dev` → **Save**.

- The DNS check passes once the records propagate (usually under an hour).
- GitHub then issues an HTTPS certificate. When the box unlocks, tick **Enforce HTTPS**.
- `.dev` domains are HTTPS-only in every browser. The site won't load at mcgale.dev until the certificate exists. That's expected; https://chrismcgale.github.io keeps working in the meantime.

No `CNAME` file is needed in the repo when deploying with Actions. Don't add one: the runbook explains the redirect trap.

## 5. Check
```bash
dig +short mcgale.dev
```
```bash
dig +short www.mcgale.dev
```
```bash
curl -sI https://mcgale.dev | head -1
```
Expect the four `185.199.10x.153` addresses, `chrismcgale.github.io.`, and `HTTP/2 200`.

Then paste https://mcgale.dev into LinkedIn's Post Inspector (linkedin.com/post-inspector) to check the preview card.

## Local preview
```bash
python3 scripts/build.py && python3 scripts/linkcheck.py
```
```bash
python3 -m http.server 8000 --directory _site
```

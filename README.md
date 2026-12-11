# Axiom

A novel discovery app designed to connect readers to Webnovels.

## Features

* Filtering based on title, description, tags, genre, and protagonist profile
* Protagonist profiling powered by Gemini API and trait voting
* Reader reviews and reading lists
* Notifications and a personalized inbox, including an email delivery system
* Social features such as friend system and profile customization

## Local frontend

The basic login page lives in `frontend/`.

```bash
cd frontend
npm.cmd run dev
```

Then open http://localhost:3000.

## Local backend

The backend lives in `backend/`.

```bash
cd backend
copy .env.example .env
uvicorn main:app --port 8000
```

## Discover 1,000 additional Wattpad novels

From `backend/`, with `SUPABASE_URL` and `SUPABASE_SECRET_KEY` configured in
`backend/.env`, run:

```powershell
.\.venv\Scripts\python.exe -m scraper.discover_wattpad_popular
```

The command reads the catalog and all staging records without changing the
database. It excludes existing Wattpad IDs, matching title/author pairs across
sources, and URLs in the previous output. Additional JSON URL arrays can be
excluded with `--exclude-file PATH`.

Discovery follows public category and related tag listings, prioritizes their
read counts, and verifies individual story pages. Selection ranks verified
stories by reads, then votes and comments, without genre quotas. The shared
content policy, mature flags, description warnings, missing safety metadata,
short synopses, fewer than five parts, and clearly non-novel formats exclude
candidates. These are metadata checks; they cannot certify undisclosed content
or guarantee subsequent Gemini profiling success.

The default crawl explores up to 400 listings and verifies a pool of 1,250
eligible works before selecting 1,000. This is a popularity ranking within the
discovered and verified pool, not a claim to cover every Wattpad story. Use
`--eligible-pool 0` to inspect every discovered candidate. For a larger search:

```powershell
.\.venv\Scripts\python.exe -m scraper.discover_wattpad_popular --listing-pages 800 --eligible-pool 0
```

Only a complete set replaces `backend/popular_wattpad_urls.txt` (JSON array)
and `backend/popular_wattpad_audit.csv`. The database is checked again before
export. A shortfall or source access failure leaves previous outputs intact.
Successful public HTML is cached for 24 hours under the ignored
`data/raw/wattpad-discovery/` directory; rerunning reuses those pages while
reapplying the current policy and querying the current catalog. `last-run.json`
records completed-run rejection reasons or source access failures.

Uncached requests wait two seconds by default. On a rate limit, the command
stops and reports `Retry-After` when provided. Wait before rerunning, and use
`--request-delay 5` for a slower crawl. Discovery does not stage, publish, or
invoke Gemini.

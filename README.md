# Scraper Template (Python: httpx + Playwright fallback)

A compact pattern for resilient scraping jobs: fast HTTP first, headless browser as fallback,
retry/backoff, rotated user agents, normalized output and deduplication.

## Features
- `fetch()` — httpx client with browser-like headers, timeouts and retry/backoff on 429/5xx
- `render()` — Playwright fallback for JS-heavy pages (optional dependency)
- `parse_items()` — selector-driven parsing into dataclasses/dicts
- Deduplication by URL/key and export to CSV/JSONL
- CLI: `python -m scraper --url ... --out items.csv`

## Quick start
```bash
pip install -r requirements.txt
python -m scraper --url "https://example.com/catalog" --out items.jsonl
```

## Notes
- Respect `robots.txt`, terms of service and rate limits.
- For anti-bot targets keep sessions/cookies, use realistic headers and proxies;
  swap the HTML parser if the page is rendered client-side.

"""Resilient scraper template: httpx first, Playwright fallback, retries, dedupe, JSONL/CSV export."""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import logging
import random
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

log = logging.getLogger("scraper")

USER_AGENTS = [
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15",
]

@dataclass
class Item:
    url: str
    title: str
    price: str | None = None

def headers() -> dict[str, str]:
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

async def fetch(client: httpx.AsyncClient, url: str, attempts: int = 3) -> str:
    delay = 1.0
    for i in range(1, attempts + 1):
        try:
            r = await client.get(url, headers=headers(), follow_redirects=True)
            if r.status_code in (429, 500, 502, 503, 504):
                raise httpx.HTTPStatusError("retryable", request=r.request, response=r)
            r.raise_for_status()
            return r.text
        except Exception as e:
            log.warning("fetch %s failed (%s/%s): %s", url, i, attempts, e)
            if i == attempts:
                raise
            await asyncio.sleep(delay + random.random())
            delay *= 2
    raise RuntimeError("unreachable")

async def render(url: str) -> str:
    """JS fallback. Requires `playwright install chromium`."""
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(user_agent=headers()["User-Agent"])
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(1500)
        html = await page.content()
        await browser.close()
        return html

def parse_items(html: str) -> list[Item]:
    soup = BeautifulSoup(html, "lxml")
    items: list[Item] = []
    # Adjust selectors for the target site.
    for card in soup.select("[data-item], .product, article"):
        link = card.select_one("a[href]")
        title = card.select_one("h1, h2, h3, .title")
        price = card.select_one(".price, [data-price]")
        if not link or not title:
            continue
        price_text = price.get_text(" ", strip=True) if price else None
        if price_text:
            price_text = re.sub(r"\s+", " ", price_text)
        items.append(Item(url=link.get("href", ""), title=title.get_text(" ", strip=True), price=price_text))
    return items

def save(items: list[Item], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix == ".csv":
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(asdict(items[0]).keys()) if items else ["url", "title", "price"])
            w.writeheader()
            for it in items:
                w.writerow(asdict(it))
    else:
        with out.open("w", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(asdict(it), ensure_ascii=False) + "\n")

async def main_async(args: argparse.Namespace) -> None:
    async with httpx.AsyncClient(timeout=25) as client:
        html = await fetch(client, args.url)
    items = parse_items(html)
    if not items and args.render:
        log.info("no items from static HTML, rendering with Playwright")
        items = parse_items(await render(args.url))
    seen: set[str] = set()
    unique = []
    for it in items:
        key = it.url or it.title
        if key in seen:
            continue
        seen.add(key)
        unique.append(it)
    save(unique, Path(args.out))
    log.info("saved %s items -> %s", len(unique), args.out)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", default="items.jsonl")
    ap.add_argument("--render", action="store_true", help="allow Playwright fallback")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(main_async(ap.parse_args()))

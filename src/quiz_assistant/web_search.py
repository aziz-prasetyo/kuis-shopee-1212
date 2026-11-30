"""Fast zero-API-key web search (DuckDuckGo via ddgs + Wikipedia ID/EN fallback)."""

from __future__ import annotations

import html
import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from typing import Any

import httpx

DEFAULT_SEARCH_TIMEOUT_SEC = 1.6
DEFAULT_MAX_RESULTS = 3
DEFAULT_MAX_CHARS = 600

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_WIKI_ENDPOINTS = (
    ("wiki-id", "https://id.wikipedia.org/w/api.php", "https://id.wikipedia.org/wiki/"),
    ("wiki-en", "https://en.wikipedia.org/w/api.php", "https://en.wikipedia.org/wiki/"),
)


def _clean_text(text: str) -> str:
    stripped = _HTML_TAG_RE.sub("", text or "")
    unescaped = html.unescape(stripped)
    return _WS_RE.sub(" ", unescaped).strip()


def _search_ddgs(query: str, max_results: int = DEFAULT_MAX_RESULTS, timeout: float = 1.15) -> list[dict[str, str]]:
    """Query DuckDuckGo via ddgs with a strict wall-clock timeout."""
    if not query.strip() or timeout <= 0.05:
        return []

    def _run() -> list[dict[str, str]]:
        from ddgs import DDGS

        with DDGS(timeout=max(1, int(round(timeout)))) as ddgs:
            raw = ddgs.text(
                query,
                region="wt-wt",
                safesearch="moderate",
                max_results=max_results,
            )
        items: list[dict[str, str]] = []
        for entry in list(raw or [])[:max_results]:
            title = _clean_text(str(entry.get("title", "")))
            snippet = _clean_text(str(entry.get("body", "") or entry.get("snippet", "")))
            url = str(entry.get("href", "") or entry.get("url", "")).strip()
            if title or snippet:
                items.append({"title": title, "snippet": snippet, "url": url, "source": "ddgs"})
        return items

    pool = ThreadPoolExecutor(max_workers=1)
    fut = pool.submit(_run)
    try:
        return fut.result(timeout=timeout)
    except FuturesTimeoutError:
        fut.cancel()
        return []
    except Exception:
        return []
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _search_wikipedia(
    query: str,
    max_results: int = DEFAULT_MAX_RESULTS,
    timeout: float = 1.2,
) -> list[dict[str, str]]:
    """Query Indonesian and English Wikipedia MediaWiki APIs as a fast fallback."""
    if not query.strip() or timeout <= 0.1:
        return []

    deadline = time.time() + timeout
    items: list[dict[str, str]] = []
    seen_titles: set[str] = set()

    with httpx.Client(
        headers={"User-Agent": "KuisShopeeAssistant/7.0 (+https://github.com/aziz-prasetyo/kuis-shopee-1212)"},
        timeout=httpx.Timeout(connect=min(0.6, timeout), read=timeout, write=0.6, pool=0.5),
    ) as client:
        for source_tag, api_url, wiki_base in _WIKI_ENDPOINTS:
            rem = deadline - time.time()
            if rem <= 0.15 or len(items) >= max_results:
                break
            try:
                resp = client.get(
                    api_url,
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": query,
                        "srlimit": str(max_results),
                        "utf8": "1",
                        "format": "json",
                    },
                    timeout=rem,
                )
                if resp.status_code != 200:
                    continue
                hits = ((resp.json() or {}).get("query") or {}).get("search") or []
                for hit in hits:
                    title = _clean_text(str(hit.get("title", "")))
                    snippet = _clean_text(str(hit.get("snippet", "")))
                    norm_key = title.lower()
                    if not title or norm_key in seen_titles:
                        continue
                    seen_titles.add(norm_key)
                    url = wiki_base + title.replace(" ", "_")
                    items.append(
                        {
                            "title": title,
                            "snippet": snippet,
                            "url": url,
                            "source": source_tag,
                        }
                    )
                    if len(items) >= max_results:
                        break
            except Exception:
                continue

    return items[:max_results]


def format_compact_snippets(
    results: list[dict[str, str]],
    max_items: int = DEFAULT_MAX_RESULTS,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """Format top search results into compact numbered lines capped at max_chars."""
    lines: list[str] = []
    used_chars = 0
    for idx, item in enumerate(results[:max_items], start=1):
        title = _clean_text(item.get("title", ""))
        snippet = _clean_text(item.get("snippet", ""))
        line = f"{idx}. [{title}] {snippet}" if title else f"{idx}. {snippet}"
        sep = 1 if lines else 0
        avail = max_chars - used_chars - sep
        if avail <= 12:
            break
        if len(line) > avail:
            line = line[: max(1, avail - 3)].rstrip() + "..."
        lines.append(line)
        used_chars += sep + len(line)
    return "\n".join(lines)[:max_chars]


def web_search(
    query: str,
    max_results: int = DEFAULT_MAX_RESULTS,
    timeout: float = DEFAULT_SEARCH_TIMEOUT_SEC,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> dict[str, Any]:
    """Run DuckDuckGo search with Wikipedia ID+EN fallback under a strict wall-clock cap."""
    t0 = time.time()
    deadline = t0 + max(0.2, float(timeout))
    clean_q = _WS_RE.sub(" ", (query or "").strip())

    if not clean_q:
        return {
            "ok": False,
            "provider": "none",
            "query": clean_q,
            "results": [],
            "summary": "",
            "elapsed_ms": 0,
        }

    ddgs_budget = min(1.15, max(0.2, deadline - time.time()))
    results = _search_ddgs(clean_q, max_results=max_results, timeout=ddgs_budget)
    provider = "ddgs" if results else "none"

    if not results:
        rem = deadline - time.time()
        if rem >= 0.25:
            results = _search_wikipedia(clean_q, max_results=max_results, timeout=rem)
            if results:
                provider = "wikipedia"

    summary = format_compact_snippets(results, max_items=max_results, max_chars=max_chars)
    elapsed_ms = int((time.time() - t0) * 1000)
    return {
        "ok": bool(results),
        "provider": provider,
        "query": clean_q,
        "results": results[:max_results],
        "summary": summary,
        "elapsed_ms": elapsed_ms,
    }

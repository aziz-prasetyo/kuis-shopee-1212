"""Parallel zero-API-key multi-source web search (DuckDuckGo + Indonesian & English Wikipedia)."""

from __future__ import annotations

import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any

import httpx

DEFAULT_SEARCH_TIMEOUT_SEC = 1.35
DDG_TIMEOUT_SEC = 1.2
WIKI_TIMEOUT_SEC = 1.0
DEFAULT_MAX_RESULTS = 3
DEFAULT_MAX_CHARS = 750
WIKIMEDIA_USER_AGENT = "ShopeeQuizAssistant/1.0 (https://github.com/local-dev)"

NO_RESULTS_JSON = json.dumps(
    {
        "status": "no_results",
        "results": [],
        "instruction": (
            "No web results available. Answer immediately using your own knowledge "
            "in the exact required quiz JSON schema."
        ),
    },
    ensure_ascii=False,
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _clean_text(text: str) -> str:
    stripped = _HTML_TAG_RE.sub("", text or "")
    unescaped = html.unescape(stripped)
    return _WS_RE.sub(" ", unescaped).strip()


def _search_ddgs(
    query: str,
    max_results: int = DEFAULT_MAX_RESULTS,
    timeout: float = DDG_TIMEOUT_SEC,
) -> list[dict[str, str]]:
    """Query DuckDuckGo via ddgs (region id-id, fallback wt-wt) within timeout."""
    if not query.strip() or timeout <= 0.1:
        return []

    t_start = time.time()
    deadline = t_start + timeout
    from ddgs import DDGS

    def _run_region(region: str, budget: float) -> list[dict[str, str]]:
        with DDGS(timeout=max(1, int(round(budget)))) as ddgs:
            raw = ddgs.text(
                query,
                region=region,
                safesearch="moderate",
                max_results=max_results,
            )
        items: list[dict[str, str]] = []
        for entry in list(raw or [])[:max_results]:
            title = _clean_text(str(entry.get("title", "")))
            snippet = _clean_text(str(entry.get("body", "") or entry.get("snippet", "")))
            url = str(entry.get("href", "") or entry.get("url", "")).strip()
            if title or snippet:
                items.append(
                    {
                        "title": title,
                        "snippet": snippet,
                        "url": url,
                        "source": "ddgs",
                        "tag": "[DDG]",
                    }
                )
        return items

    try:
        items = _run_region("id-id", timeout)
        if not items:
            rem = deadline - time.time()
            if rem >= 0.35:
                items = _run_region("wt-wt", rem)
        return items[:max_results]
    except Exception:
        return []


def _search_wiki_single(
    query: str,
    lang: str,
    max_results: int = 2,
    timeout: float = WIKI_TIMEOUT_SEC,
) -> list[dict[str, str]]:
    """Query official Wikimedia API for a single language ('id' or 'en')."""
    if not query.strip() or timeout <= 0.1:
        return []

    api_url = f"https://{lang}.wikipedia.org/w/api.php"
    wiki_base = f"https://{lang}.wikipedia.org/wiki/"
    tag = "[Wiki-ID]" if lang == "id" else "[Wiki-EN]"
    source = f"wiki-{lang}"

    try:
        with httpx.Client(
            headers={"User-Agent": WIKIMEDIA_USER_AGENT},
            timeout=httpx.Timeout(connect=min(0.5, timeout), read=timeout, write=0.5, pool=0.5),
        ) as client:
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
                timeout=timeout,
            )
            if resp.status_code != 200:
                return []
            hits = ((resp.json() or {}).get("query") or {}).get("search") or []
    except Exception:
        return []

    items: list[dict[str, str]] = []
    for hit in hits[:max_results]:
        title = _clean_text(str(hit.get("title", "")))
        snippet = _clean_text(str(hit.get("snippet", "")))
        if not title and not snippet:
            continue
        url = wiki_base + title.replace(" ", "_") if title else ""
        items.append(
            {
                "title": title,
                "snippet": snippet,
                "url": url,
                "source": source,
                "tag": tag,
            }
        )
    return items


def _search_wiki_id(
    query: str,
    max_results: int = 2,
    timeout: float = WIKI_TIMEOUT_SEC,
) -> list[dict[str, str]]:
    """Query Indonesian Wikipedia API."""
    return _search_wiki_single(query, lang="id", max_results=max_results, timeout=timeout)


def _search_wiki_en(
    query: str,
    max_results: int = 2,
    timeout: float = WIKI_TIMEOUT_SEC,
) -> list[dict[str, str]]:
    """Query English Wikipedia API."""
    return _search_wiki_single(query, lang="en", max_results=max_results, timeout=timeout)


def _rank_and_dedup(query: str, raw_items: list[dict[str, str]]) -> list[dict[str, str]]:
    """Deduplicate by normalized title/URL and rank by exact phrase + keyword relevance."""
    dedup: dict[str, dict[str, str]] = {}
    for item in raw_items:
        norm_title = re.sub(r"\W+", "", (item.get("title") or "").lower())
        key = norm_title or (item.get("url") or "").strip().lower()
        if not key:
            continue
        existing = dedup.get(key)
        if existing is None or len(item.get("snippet", "")) > len(existing.get("snippet", "")):
            dedup[key] = item

    q_norm = _WS_RE.sub(" ", (query or "").lower()).strip()
    q_tokens = set(_TOKEN_RE.findall(q_norm))
    tiebreak = {"ddgs": 0.3, "wiki-id": 0.2, "wiki-en": 0.1}

    def _score(item: dict[str, str]) -> float:
        title_l = (item.get("title") or "").lower()
        snip_l = (item.get("snippet") or "").lower()
        score = tiebreak.get(item.get("source", ""), 0.0)
        if q_norm and len(q_norm) >= 3:
            if q_norm in title_l:
                score += 10.0
            if q_norm in snip_l:
                score += 10.0
        if q_tokens:
            t_toks = set(_TOKEN_RE.findall(title_l))
            s_toks = set(_TOKEN_RE.findall(snip_l))
            score += 3.0 * len(q_tokens & t_toks)
            score += 1.5 * len(q_tokens & s_toks)
        return score

    return sorted(dedup.values(), key=_score, reverse=True)


def format_compact_snippets(
    results: list[dict[str, str]],
    max_items: int = 6,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """Format ranked results with source tags into compact lines capped at max_chars."""
    lines: list[str] = []
    used_chars = 0
    for idx, item in enumerate(results[:max_items], start=1):
        tag = item.get("tag") or "[Web]"
        title = _clean_text(item.get("title", ""))
        snippet = _clean_text(item.get("snippet", ""))
        if title and snippet:
            line = f"{idx}. {tag} {title}: {snippet}"
        elif title:
            line = f"{idx}. {tag} {title}"
        else:
            line = f"{idx}. {tag} {snippet}"

        sep = 1 if lines else 0
        avail = max_chars - used_chars - sep
        if avail <= 16:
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
    """Run DDG, Wiki-ID, and Wiki-EN concurrently under a strict overall wall-clock budget."""
    t0 = time.time()
    overall_timeout = max(0.25, float(timeout))
    clean_q = _WS_RE.sub(" ", (query or "").strip())

    if not clean_q:
        return {
            "ok": False,
            "provider": "none",
            "sources_ok": [],
            "query": clean_q,
            "results": [],
            "summary": NO_RESULTS_JSON,
            "elapsed_ms": 0,
        }

    ddg_to = min(DDG_TIMEOUT_SEC, overall_timeout)
    wiki_to = min(WIKI_TIMEOUT_SEC, overall_timeout)

    pool = ThreadPoolExecutor(max_workers=3)
    futs = {
        pool.submit(_search_ddgs, clean_q, max_results, ddg_to): "ddgs",
        pool.submit(_search_wiki_id, clean_q, 2, wiki_to): "wiki-id",
        pool.submit(_search_wiki_en, clean_q, 2, wiki_to): "wiki-en",
    }

    collected: list[dict[str, str]] = []
    sources_found: set[str] = set()
    try:
        done, not_done = wait(futs.keys(), timeout=overall_timeout)
        for fut in not_done:
            fut.cancel()
        for fut in done:
            src_name = futs[fut]
            try:
                res_list = fut.result() or []
            except Exception:
                res_list = []
            if res_list:
                sources_found.add(src_name)
                collected.extend(res_list)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    canonical_order = ["ddgs", "wiki-id", "wiki-en"]
    sources_ok = [s for s in canonical_order if s in sources_found]

    if not collected:
        elapsed_ms = int((time.time() - t0) * 1000)
        return {
            "ok": False,
            "provider": "none",
            "sources_ok": [],
            "query": clean_q,
            "results": [],
            "summary": NO_RESULTS_JSON,
            "elapsed_ms": elapsed_ms,
        }

    ranked = _rank_and_dedup(clean_q, collected)
    summary = format_compact_snippets(ranked, max_items=6, max_chars=max_chars)
    elapsed_ms = int((time.time() - t0) * 1000)
    return {
        "ok": True,
        "provider": "+".join(sources_ok),
        "sources_ok": sources_ok,
        "query": clean_q,
        "results": ranked,
        "summary": summary or NO_RESULTS_JSON,
        "elapsed_ms": elapsed_ms,
    }

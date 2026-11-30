"""Parallel zero-API-key multi-source search with Early-Return Quorum and per-source diagnostics."""

from __future__ import annotations

import html
import json
import re
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any

import httpx

DEFAULT_SEARCH_TIMEOUT_SEC = 1.25
QUORUM_DDG_GRACE_SEC = 0.35
DDG_TIMEOUT_SEC = 1.1
WIKI_TIMEOUT_SEC = 0.9
DDG_IA_TIMEOUT_SEC = 0.8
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
    """Query DuckDuckGo via ddgs (fast 'duckduckgo' backend, id-id -> wt-wt fallback)."""
    if not query.strip() or timeout <= 0.1:
        return []

    t_start = time.time()
    deadline = t_start + timeout
    from ddgs import DDGS

    def _run_region(region: str, budget: float) -> list[dict[str, str]]:
        with DDGS(timeout=max(1, int(round(budget)))) as ddgs:
            try:
                raw = ddgs.text(
                    query,
                    region=region,
                    safesearch="moderate",
                    max_results=max_results,
                    backend="duckduckgo",
                )
            except TypeError:
                raw = ddgs.text(
                    query,
                    region=region,
                    safesearch="moderate",
                    max_results=max_results,
                )
            except Exception as exc:
                if "backend" in str(exc).lower():
                    raw = ddgs.text(
                        query,
                        region=region,
                        safesearch="moderate",
                        max_results=max_results,
                    )
                else:
                    raise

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

    items = _run_region("id-id", timeout)
    if not items:
        rem = deadline - time.time()
        if rem >= 0.30:
            items = _run_region("wt-wt", rem)
    return items[:max_results]


def _search_ddg_instant(
    query: str,
    max_results: int = 2,
    timeout: float = DDG_IA_TIMEOUT_SEC,
) -> list[dict[str, str]]:
    """Query DuckDuckGo Instant Answer JSON API."""
    if not query.strip() or timeout <= 0.1:
        return []

    with httpx.Client(
        headers={"User-Agent": WIKIMEDIA_USER_AGENT},
        timeout=httpx.Timeout(connect=min(0.45, timeout), read=timeout, write=0.4, pool=0.4),
    ) as client:
        resp = client.get(
            "https://api.duckduckgo.com/",
            params={
                "q": query,
                "format": "json",
                "no_html": "1",
                "skip_disambig": "1",
            },
            timeout=timeout,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")
        data = resp.json() or {}

    items: list[dict[str, str]] = []
    abstract = _clean_text(str(data.get("AbstractText", "") or ""))
    heading = _clean_text(str(data.get("Heading", "") or ""))
    abstract_url = str(data.get("AbstractURL", "") or "").strip()
    if abstract:
        items.append(
            {
                "title": heading or query,
                "snippet": abstract,
                "url": abstract_url,
                "source": "ddg-ia",
                "tag": "[DDG-IA]",
            }
        )

    for topic in list(data.get("RelatedTopics") or []):
        if len(items) >= max_results:
            break
        if not isinstance(topic, dict):
            continue
        text = _clean_text(str(topic.get("Text", "") or ""))
        first_url = str(topic.get("FirstURL", "") or "").strip()
        if text:
            items.append(
                {
                    "title": heading or text[:48],
                    "snippet": text,
                    "url": first_url,
                    "source": "ddg-ia",
                    "tag": "[DDG-IA]",
                }
            )
    return items[:max_results]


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

    with httpx.Client(
        headers={"User-Agent": WIKIMEDIA_USER_AGENT},
        timeout=httpx.Timeout(connect=min(0.45, timeout), read=timeout, write=0.4, pool=0.4),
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
            raise RuntimeError(f"HTTP {resp.status_code}")
        hits = ((resp.json() or {}).get("query") or {}).get("search") or []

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
    tiebreak = {"ddgs": 0.3, "ddg-ia": 0.25, "wiki-id": 0.2, "wiki-en": 0.1}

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
    quorum_grace: float = QUORUM_DDG_GRACE_SEC,
) -> dict[str, Any]:
    """Run DDG, DDG-IA, Wiki-ID, and Wiki-EN concurrently with Early-Return Quorum."""
    t0 = time.time()
    overall_timeout = max(0.25, float(timeout))
    clean_q = _WS_RE.sub(" ", (query or "").strip())

    if not clean_q:
        return {
            "ok": False,
            "provider": "none",
            "sources_ok": [],
            "source_diag": {},
            "quorum_triggered": False,
            "query": clean_q,
            "results": [],
            "summary": NO_RESULTS_JSON,
            "elapsed_ms": 0,
        }

    ddg_to = min(DDG_TIMEOUT_SEC, overall_timeout)
    wiki_to = min(WIKI_TIMEOUT_SEC, overall_timeout)
    ia_to = min(DDG_IA_TIMEOUT_SEC, overall_timeout)

    pool = ThreadPoolExecutor(max_workers=4)
    fut_to_src: dict[Future[list[dict[str, str]]], str] = {
        pool.submit(_search_ddgs, clean_q, max_results, ddg_to): "ddgs",
        pool.submit(_search_ddg_instant, clean_q, 2, ia_to): "ddg-ia",
        pool.submit(_search_wiki_id, clean_q, 2, wiki_to): "wiki-id",
        pool.submit(_search_wiki_en, clean_q, 2, wiki_to): "wiki-en",
    }

    pending: set[Future[list[dict[str, str]]]] = set(fut_to_src.keys())
    collected: list[dict[str, str]] = []
    sources_found: set[str] = set()
    completed_sources: set[str] = set()
    source_diag: dict[str, dict[str, Any]] = {}

    hard_deadline = t0 + overall_timeout
    active_deadline = hard_deadline
    quorum_triggered = False

    try:
        while pending:
            rem = active_deadline - time.time()
            if rem <= 0:
                break
            done, pending = wait(pending, timeout=rem, return_when=FIRST_COMPLETED)
            if not done:
                break
            now_ms = int((time.time() - t0) * 1000)
            for fut in done:
                src_name = fut_to_src[fut]
                completed_sources.add(src_name)
                try:
                    res_list = fut.result() or []
                    err_str = ""
                except Exception as exc:
                    res_list = []
                    err_str = f"{type(exc).__name__}: {str(exc)[:100]}"
                source_diag[src_name] = {
                    "ok": bool(res_list),
                    "count": len(res_list),
                    "ms": now_ms,
                    "error": err_str,
                }
                if res_list:
                    sources_found.add(src_name)
                    collected.extend(res_list)

            if (
                not quorum_triggered
                and "wiki-id" in completed_sources
                and "wiki-en" in completed_sources
                and len(collected) > 0
            ):
                quorum_triggered = True
                active_deadline = min(hard_deadline, time.time() + max(0.05, float(quorum_grace)))

        cutoff_ms = int((time.time() - t0) * 1000)
        for fut in pending:
            fut.cancel()
            src_name = fut_to_src[fut]
            source_diag[src_name] = {
                "ok": False,
                "count": 0,
                "ms": cutoff_ms,
                "error": "timeout_quorum_cutoff" if quorum_triggered else "timeout",
            }
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    canonical_order = ["ddgs", "ddg-ia", "wiki-id", "wiki-en"]
    sources_ok = [s for s in canonical_order if s in sources_found]

    if not collected:
        elapsed_ms = int((time.time() - t0) * 1000)
        return {
            "ok": False,
            "provider": "none",
            "sources_ok": [],
            "source_diag": source_diag,
            "quorum_triggered": quorum_triggered,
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
        "source_diag": source_diag,
        "quorum_triggered": quorum_triggered,
        "query": clean_q,
        "results": ranked,
        "summary": summary or NO_RESULTS_JSON,
        "elapsed_ms": elapsed_ms,
    }

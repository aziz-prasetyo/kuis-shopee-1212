"""Indonesia/WSL-resilient parallel multi-source search with SSL circuit breaker & Early-Return Quorum."""

from __future__ import annotations

import html
import json
import math
import re
import ssl
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any

import httpx

DEFAULT_SEARCH_TIMEOUT_SEC = 1.25
QUORUM_GRACE_SEC = 0.28
WEB_DDGS_TIMEOUT_SEC = 1.2
WIKI_TIMEOUT_SEC = 0.85
LRCLIB_TIMEOUT_SEC = 1.2
LYRICS_QUORUM_GRACE_SEC = 0.45
WIKTIONARY_TIMEOUT_SEC = 0.85
DDG_IA_TIMEOUT_SEC = 0.75
DEFAULT_MAX_RESULTS = 3
DEFAULT_MAX_CHARS = 750
WIKIMEDIA_USER_AGENT = "ShopeeQuizAssistant/1.0 (https://github.com/aziz-prasetyo/kuis-shopee-1212)"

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
_RELEVANCE_STOPWORDS = frozenset({
    "yang", "dan", "atau", "dari", "pada", "untuk", "dengan", "oleh", "ke", "di", "ini", "itu",
    "the", "and", "for", "with", "from", "that", "this", "not", "are", "was", "were", "all",
    "apa", "siapa", "manakah", "adalah", "akan", "tidak", "bukan",
})

_SEARCH_STATE_LOCK = threading.Lock()
_SSL_DISABLED_SOURCES: set[str] = set()

_LYRICS_CUES = (
    "lirik", "lyrics", "lagu", "song", "penyanyi", "singer", "band",
    "album", "musik", "music", "ost", "soundtrack", "single", "singel",
    "dipopulerkan",
)
_WORD_CUES = (
    "arti", "makna", "idiom", "kbbi", "baku", "sinonim", "antonim",
    "meaning", "definition", "peribahasa", "istilah", "kata",
)


def is_source_ssl_disabled(name: str) -> bool:
    """Return True if source tripped the session SSL circuit breaker."""
    with _SEARCH_STATE_LOCK:
        return name in _SSL_DISABLED_SOURCES


def reset_search_circuit_breakers() -> None:
    """Reset per-source SSL circuit breakers (primarily for tests)."""
    with _SEARCH_STATE_LOCK:
        _SSL_DISABLED_SOURCES.clear()


def _trip_ssl_breaker(name: str) -> None:
    with _SEARCH_STATE_LOCK:
        _SSL_DISABLED_SOURCES.add(name)


def _is_ssl_error(exc: BaseException) -> bool:
    """Detect SSL/TLS certificate verification failures across exception chains."""
    cur: BaseException | None = exc
    seen: set[int] = set()
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, ssl.SSLError):
            return True
        msg = str(cur).lower()
        if (
            "certificate_verify_failed" in msg
            or "certificate verify failed" in msg
            or "sslerror" in msg
            or "ssl:" in msg
        ):
            return True
        cur = cur.__cause__ or cur.__context__
    return False


def _clean_text(text: str) -> str:
    stripped = _HTML_TAG_RE.sub("", text or "")
    unescaped = html.unescape(stripped)
    return _WS_RE.sub(" ", unescaped).strip()


def _is_lyrics_or_music_query(query: str) -> bool:
    low = (query or "").lower()
    if any(q in low for q in ('"', "\u201c", "\u201d")):
        return True
    return any(re.search(rf"\b{cue}\b", low) for cue in _LYRICS_CUES)


def _is_word_or_idiom_query(query: str) -> bool:
    low = (query or "").lower()
    return any(re.search(rf"\b{cue}\b", low) for cue in _WORD_CUES)


def _search_ddgs_web(
    query: str,
    max_results: int = DEFAULT_MAX_RESULTS,
    timeout: float = WEB_DDGS_TIMEOUT_SEC,
) -> list[dict[str, str]]:
    """Query non-DuckDuckGo web backends via ddgs ('yahoo', fallback 'brave')."""
    if not query.strip() or timeout <= 0.1:
        return []

    t_start = time.time()
    deadline = t_start + timeout
    from ddgs import DDGS

    def _run_backend(backend_name: str, budget: float) -> list[dict[str, str]]:
        ddgs_timeout = max(2, int(math.ceil(budget)))
        with DDGS(timeout=ddgs_timeout) as ddgs:
            raw = ddgs.text(
                query,
                region="id-id",
                safesearch="moderate",
                max_results=max_results,
                backend=backend_name,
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
                        "source": "web-ddgs",
                        "tag": "[Web]",
                    }
                )
        return items

    last_exc: Exception | None = None
    for idx, bname in enumerate(("yahoo", "brave")):
        rem = deadline - time.time()
        if idx > 0 and rem < 0.25:
            break
        try:
            items = _run_backend(bname, max(0.3, rem))
            if items:
                return items[:max_results]
        except Exception as exc:
            last_exc = exc
            if _is_ssl_error(exc):
                raise
    if last_exc is not None:
        raise last_exc
    return []


# Backwards-compatible alias
_search_ddgs = _search_ddgs_web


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
    project: str = "wikipedia",
) -> list[dict[str, str]]:
    """Query official Wikimedia API for Wikipedia or Wiktionary."""
    if not query.strip() or timeout <= 0.1:
        return []

    api_url = f"https://{lang}.{project}.org/w/api.php"
    wiki_base = f"https://{lang}.{project}.org/wiki/"
    if project == "wiktionary":
        tag = "[Wikt]"
        source = "wiktionary"
    else:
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


def _search_wiktionary(
    query: str,
    max_results: int = 2,
    timeout: float = WIKTIONARY_TIMEOUT_SEC,
) -> list[dict[str, str]]:
    """Query Indonesian Wiktionary with English Wiktionary fallback."""
    t_end = time.time() + timeout
    items = _search_wiki_single(
        query,
        lang="id",
        max_results=max_results,
        timeout=timeout,
        project="wiktionary",
    )
    if len(items) < max_results and (t_end - time.time()) >= 0.25:
        extra = _search_wiki_single(
            query,
            lang="en",
            max_results=max_results - len(items),
            timeout=max(0.2, t_end - time.time()),
            project="wiktionary",
        )
        items.extend(extra)
    return items[:max_results]


def _search_lrclib(
    query: str,
    max_results: int = 2,
    timeout: float = LRCLIB_TIMEOUT_SEC,
) -> list[dict[str, str]]:
    """Query LRCLIB free JSON API for song lyrics / artist matching."""
    if not query.strip() or timeout <= 0.1:
        return []

    with httpx.Client(
        headers={"User-Agent": WIKIMEDIA_USER_AGENT},
        timeout=httpx.Timeout(connect=min(0.45, timeout), read=timeout, write=0.4, pool=0.4),
    ) as client:
        resp = client.get(
            "https://lrclib.net/api/search",
            params={"q": query},
            timeout=timeout,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")
        rows = resp.json() or []

    items: list[dict[str, str]] = []
    for row in list(rows)[:max_results]:
        if not isinstance(row, dict):
            continue
        track = _clean_text(str(row.get("trackName") or row.get("name") or ""))
        artist = _clean_text(str(row.get("artistName") or ""))
        album = _clean_text(str(row.get("albumName") or ""))
        plain_lyrics = _clean_text(str(row.get("plainLyrics") or ""))
        if not (track or artist):
            continue
        title = f'Track: "{track or "-"}" | Artist: {artist or "-"} | Album: {album or "-"}'
        excerpt = plain_lyrics[:120]
        snippet = excerpt if excerpt else f"{track} - {artist}".strip(" -")
        items.append(
            {
                "title": title,
                "snippet": snippet,
                "track": track or "-",
                "artist": artist or "-",
                "album": album or "-",
                "url": "https://lrclib.net",
                "source": "lrclib",
                "tag": "[LRCLIB]",
            }
        )
    return items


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
    tiebreak = {
        "lrclib": 0.35,
        "web-ddgs": 0.30,
        "ddgs": 0.30,
        "ddg-ia": 0.25,
        "wiki-id": 0.20,
        "wiki-en": 0.15,
        "wiktionary": 0.15,
    }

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
        source = item.get("source") or ""
        title = _clean_text(item.get("title", ""))
        snippet = _clean_text(item.get("snippet", ""))
        if source == "lrclib" and (item.get("track") or item.get("artist")):
            track_v = _clean_text(str(item.get("track") or "-"))
            artist_v = _clean_text(str(item.get("artist") or "-"))
            album_v = _clean_text(str(item.get("album") or "-"))
            line = f'{idx}. [LRCLIB] Track: "{track_v}" | Artist: {artist_v} | Album: {album_v}'
        elif title and snippet:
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


def format_source_diag(diag: dict[str, dict[str, Any]]) -> str:
    """Compact per-source timing/error summary, e.g. 'lrclib:210ms(2), web-ddgs:err=timeout'."""
    parts: list[str] = []
    for name in ("lrclib", "wiki-id", "wiki-en", "web-ddgs", "ddg-ia", "wiktionary"):
        info = diag.get(name)
        if not info:
            continue
        if info.get("error"):
            parts.append(f"{name}:err={str(info['error'])[:40]}")
        else:
            parts.append(f"{name}:{info.get('ms', 0)}ms({info.get('count', 0)})")
    return ", ".join(parts) or "none"


def filter_relevant_results(
    results: list[dict[str, str]],
    candidate_options: list[str] | None = None,
    exact_phrase: str | None = None,
) -> list[dict[str, str]]:
    """Keep only snippets matching at least one candidate option keyword or exact quoted phrase."""
    opts = [_WS_RE.sub(" ", str(o or "")).strip().lower() for o in (candidate_options or []) if str(o or "").strip()]
    phrase = _WS_RE.sub(" ", (exact_phrase or "")).strip().lower()
    if not opts and not phrase:
        return list(results)

    opt_tokens: set[str] = set()
    for opt in opts:
        for tok in _TOKEN_RE.findall(opt):
            if len(tok) >= 3 and tok not in _RELEVANCE_STOPWORDS:
                opt_tokens.add(tok)

    phrase_words = _TOKEN_RE.findall(phrase) if phrase else []
    phrase_grams: list[str] = []
    if len(phrase_words) >= 4:
        phrase_grams = [" ".join(phrase_words[i : i + 4]) for i in range(len(phrase_words) - 3)]

    kept: list[dict[str, str]] = []
    for item in results:
        raw_hay = f"{item.get('title', '')} {item.get('snippet', '')}".lower()
        hay_norm = " ".join(_TOKEN_RE.findall(raw_hay))
        hay_tokens = set(_TOKEN_RE.findall(raw_hay))

        matched = False
        if opts:
            for opt in opts:
                if len(opt) >= 3 and opt in raw_hay:
                    matched = True
                    break
            if not matched and opt_tokens and (opt_tokens & hay_tokens):
                matched = True

        if not matched and phrase:
            phrase_norm = " ".join(phrase_words)
            if phrase_norm and len(phrase_norm) >= 8 and phrase_norm in hay_norm:
                matched = True
            elif phrase_grams and any(gram in hay_norm for gram in phrase_grams):
                matched = True

        if matched:
            kept.append(item)
    return kept


def web_search(
    query: str,
    max_results: int = DEFAULT_MAX_RESULTS,
    timeout: float = DEFAULT_SEARCH_TIMEOUT_SEC,
    max_chars: int = DEFAULT_MAX_CHARS,
    quorum_grace: float = QUORUM_GRACE_SEC,
    lrclib_query: str | None = None,
    candidate_options: list[str] | None = None,
    exact_phrase: str | None = None,
) -> dict[str, Any]:
    """Run resilient multi-source search concurrently with SSL breaker, quorum, and relevance filter."""
    t0 = time.time()
    overall_timeout = max(0.25, float(timeout))
    clean_q = _WS_RE.sub(" ", (query or "").strip())
    clean_lrc_q = _WS_RE.sub(" ", (lrclib_query or "").strip())
    clean_phrase = _WS_RE.sub(" ", (exact_phrase or clean_lrc_q or "").strip())

    if not clean_q and not clean_lrc_q:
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

    if not clean_q:
        clean_q = clean_lrc_q

    is_lyrics = bool(clean_lrc_q) or _is_lyrics_or_music_query(clean_q)
    is_word = _is_word_or_idiom_query(clean_q)

    tasks: list[tuple[str, Any, tuple[Any, ...]]] = [
        ("wiki-id", _search_wiki_id, (clean_q, 2, min(WIKI_TIMEOUT_SEC, overall_timeout))),
        ("wiki-en", _search_wiki_en, (clean_q, 2, min(WIKI_TIMEOUT_SEC, overall_timeout))),
    ]
    source_diag: dict[str, dict[str, Any]] = {}

    if not is_source_ssl_disabled("web-ddgs"):
        tasks.append(("web-ddgs", _search_ddgs_web, (clean_q, max_results, min(WEB_DDGS_TIMEOUT_SEC, overall_timeout))))
    else:
        source_diag["web-ddgs"] = {"ok": False, "count": 0, "ms": 0, "error": "circuit_breaker_ssl_disabled"}

    if not is_source_ssl_disabled("ddg-ia"):
        tasks.append(("ddg-ia", _search_ddg_instant, (clean_q, 2, min(DDG_IA_TIMEOUT_SEC, overall_timeout))))
    else:
        source_diag["ddg-ia"] = {"ok": False, "count": 0, "ms": 0, "error": "circuit_breaker_ssl_disabled"}

    if is_word:
        tasks.append(("wiktionary", _search_wiktionary, (clean_q, 2, min(WIKTIONARY_TIMEOUT_SEC, overall_timeout))))

    active_names = {name for name, _fn, _args in tasks}
    pool = ThreadPoolExecutor(max_workers=len(tasks))
    fut_to_src: dict[Future[list[dict[str, str]]], str] = {
        pool.submit(fn, *args): name for name, fn, args in tasks
    }

    pending: set[Future[list[dict[str, str]]]] = set(fut_to_src.keys())
    collected: list[dict[str, str]] = []
    sources_found: set[str] = set()
    completed_sources: set[str] = set()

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
                    if _is_ssl_error(exc):
                        _trip_ssl_breaker(src_name)
                        err_str = f"ssl_breaker:{str(exc)[:80]}"
                    else:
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

            has_lyric_source = (
                "web-ddgs" in sources_found
                or ("web-ddgs" in completed_sources or "web-ddgs" not in active_names)
            )
            wiki_quorum = (
                "wiki-id" in completed_sources
                and "wiki-en" in completed_sources
                and len(collected) > 0
                and (not is_lyrics or has_lyric_source)
            )
            lyrics_quorum = is_lyrics and ("web-ddgs" in sources_found)
            if not quorum_triggered and (wiki_quorum or lyrics_quorum):
                quorum_triggered = True
                grace = max(0.05, float(quorum_grace))
                if is_lyrics:
                    grace = max(grace, LYRICS_QUORUM_GRACE_SEC)
                active_deadline = min(hard_deadline, time.time() + grace)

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

    filtered = filter_relevant_results(
        collected,
        candidate_options=candidate_options,
        exact_phrase=clean_phrase or None,
    )
    filtered_sources = {item.get("source", "") for item in filtered if item.get("source")}

    canonical_order = ["web-ddgs", "ddg-ia", "wiki-id", "wiki-en", "wiktionary"]
    sources_ok = [s for s in canonical_order if s in filtered_sources]

    if not filtered:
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

    rank_q = f"{clean_q} {clean_lrc_q}".strip() if clean_lrc_q else clean_q
    ranked = _rank_and_dedup(rank_q, filtered)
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

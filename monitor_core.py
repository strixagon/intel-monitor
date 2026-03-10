#!/usr/bin/env python3
"""
Strixagon Monitor — core scanning logic
Scans Reddit, Google News RSS, Hacker News, Wikipedia, Google Trends
"""

import html
import re
import time
import threading
import datetime
import requests
import feedparser
from textblob import TextBlob


# ── HTML helpers ───────────────────────────────────────────────────────────────

def _strip_html(text: str) -> str:
    """Remove all HTML tags and decode entities."""
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _clean_gnews_title(raw: str) -> str:
    """'Article title - Publisher Name' → 'Article title'"""
    # Google News appends ' - Publisher' at the end; strip the last segment
    parts = raw.rsplit(" - ", 1)
    return parts[0].strip() if len(parts) == 2 else raw.strip()


def _extract_gnews_url(summary_html: str, fallback: str) -> str:
    """
    Google News RSS summary HTML:
      <a href="GOOGLE_REDIRECT_URL">Title</a> ...
    The redirect URL is the only URL available without JavaScript execution.
    We follow it with a short HEAD request to resolve the actual article URL.
    Returns the actual article URL, or the fallback Google redirect on failure.
    """
    # Extract the href from the summary <a> tag
    m = re.search(r'<a\s+href="([^"]+)"', summary_html)
    redirect_url = m.group(1) if m else fallback
    try:
        r = requests.get(
            redirect_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                )
            },
            allow_redirects=True,
            timeout=4,
            stream=True,   # don't download the body
        )
        r.close()
        final = r.url
        # Only use if it resolved to a non-Google domain
        if "news.google.com" not in final and final.startswith("http"):
            return final
    except Exception:
        pass
    return fallback

# ── Sentiment ─────────────────────────────────────────────────────────────────

def _sentiment(text: str) -> str:
    if not text:
        return "neutral"
    try:
        pol = TextBlob(text).sentiment.polarity
    except Exception:
        pol = 0.0
    if pol > 0.1:
        return "positive"
    if pol < -0.1:
        return "negative"
    return "neutral"


# ── Reddit ────────────────────────────────────────────────────────────────────

def scan_reddit(query: str, progress_cb=None) -> list:
    if progress_cb:
        progress_cb("Scanning Reddit…")
    results = []
    headers = {"User-Agent": "StrixagonMonitor/1.0"}
    cutoff = time.time() - 86400  # last 24h

    for sort in ("new", "hot"):
        try:
            url = f"https://www.reddit.com/search.json?q={requests.utils.quote(query)}&sort={sort}&limit=25&t=day"
            r = requests.get(url, headers=headers, timeout=10)
            if r.status_code != 200:
                continue
            data = r.json()
            posts = data.get("data", {}).get("children", [])
            for post in posts:
                p = post.get("data", {})
                created = p.get("created_utc", 0)
                if created < cutoff:
                    continue
                text = (p.get("title", "") + " " + p.get("selftext", ""))[:500]
                results.append({
                    "source": "Reddit",
                    "title": p.get("title", "")[:120],
                    "url": "https://reddit.com" + p.get("permalink", ""),
                    "body": p.get("selftext", "")[:300] or p.get("title", ""),
                    "ts": int(created),
                    "sentiment": _sentiment(text),
                    "score": p.get("score", 0),
                    "subreddit": p.get("subreddit_name_prefixed", ""),
                })
        except Exception:
            pass

    seen = set()
    unique = []
    for r in results:
        if r["url"] not in seen:
            seen.add(r["url"])
            unique.append(r)
    return unique


# ── Google News RSS ───────────────────────────────────────────────────────────

def scan_google_news(query: str, progress_cb=None) -> list:
    if progress_cb:
        progress_cb("Scanning Google News…")
    results = []
    rss_url = (
        f"https://news.google.com/rss/search"
        f"?q={requests.utils.quote(query)}&hl=en&gl=US&ceid=US:en"
    )
    try:
        feed = feedparser.parse(rss_url)
        entries = feed.entries[:25]

        # Resolve redirect URLs in parallel (tight timeout per entry)
        raw_items = []
        for entry in entries:
            summary_html = entry.get("summary", "")
            link = entry.get("link", "")
            published = entry.get("published_parsed")
            ts = int(time.mktime(published)) if published else int(time.time())
            title = _clean_gnews_title(_strip_html(entry.get("title", "")))
            body = _strip_html(summary_html)
            raw_items.append((title, body, summary_html, link, ts))

        resolved_urls = [None] * len(raw_items)

        def _resolve(idx, summary_html, fallback):
            resolved_urls[idx] = _extract_gnews_url(summary_html, fallback)

        threads = [
            threading.Thread(
                target=_resolve,
                args=(i, item[2], item[3]),
                daemon=True,
            )
            for i, item in enumerate(raw_items)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        for i, (title, body, _summary_html, fallback, ts) in enumerate(raw_items):
            url = resolved_urls[i] or fallback
            text = title + " " + body
            results.append({
                "source": "Google News",
                "title": title[:120],
                "url": url,
                "body": body[:300],
                "ts": ts,
                "sentiment": _sentiment(text),
                "score": 0,
                "subreddit": "",
            })
    except Exception:
        pass
    return results


# ── Hacker News ───────────────────────────────────────────────────────────────

def scan_hackernews(query: str, progress_cb=None) -> list:
    if progress_cb:
        progress_cb("Scanning Hacker News…")
    results = []
    try:
        url = f"https://hn.algolia.com/api/v1/search?query={requests.utils.quote(query)}&tags=story&hitsPerPage=30"
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            for hit in data.get("hits", []):
                title = hit.get("title", "") or hit.get("story_title", "") or ""
                body = hit.get("story_text", "") or ""
                created_at = hit.get("created_at_i", int(time.time()))
                hn_id = hit.get("objectID", "")
                text = title + " " + body
                results.append({
                    "source": "Hacker News",
                    "title": title[:120],
                    "url": f"https://news.ycombinator.com/item?id={hn_id}",
                    "body": body[:300] or title,
                    "ts": int(created_at),
                    "sentiment": _sentiment(text),
                    "score": hit.get("points", 0) or 0,
                    "subreddit": "",
                })
    except Exception:
        pass
    return results


# ── Wikipedia ─────────────────────────────────────────────────────────────────

def scan_wikipedia(query: str, progress_cb=None) -> dict:
    if progress_cb:
        progress_cb("Fetching Wikipedia summary…")
    try:
        slug = query.strip().replace(" ", "_")
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{requests.utils.quote(slug)}"
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            return {
                "title": data.get("title", ""),
                "extract": data.get("extract", ""),
                "page_url": data.get("content_urls", {}).get("desktop", {}).get("page", ""),
                "thumbnail": data.get("thumbnail", {}).get("source", ""),
            }
    except Exception:
        pass
    return {}


# ── Google Trends ─────────────────────────────────────────────────────────────

def scan_trends(query: str, progress_cb=None) -> dict:
    if progress_cb:
        progress_cb("Checking Google Trends…")
    try:
        from pytrends.request import TrendReq
        pt = TrendReq(hl="en-US", tz=0, timeout=(10, 25))
        pt.build_payload([query], timeframe="now 7-d")
        df = pt.interest_over_time()
        if df is None or df.empty:
            return {"labels": [], "values": [], "direction": "flat"}
        if query not in df.columns:
            col = df.columns[0]
        else:
            col = query
        df = df[df["isPartial"] == False] if "isPartial" in df.columns else df
        labels = [str(idx.date()) for idx in df.index[-14:]]
        values = [int(v) for v in df[col].values[-14:]]
        if len(values) >= 3:
            recent = sum(values[-3:]) / 3
            earlier = sum(values[:3]) / 3
            if recent > earlier * 1.15:
                direction = "rising"
            elif recent < earlier * 0.85:
                direction = "falling"
            else:
                direction = "stable"
        else:
            direction = "flat"
        return {"labels": labels, "values": values, "direction": direction}
    except Exception:
        return {"labels": [], "values": [], "direction": "unknown"}


# ── Relevance filter ──────────────────────────────────────────────────────────

def _is_relevant(result: dict, query: str) -> bool:
    """
    Return True if every meaningful query token appears somewhere in the result.
    Tokens shorter than 3 chars are skipped (too common to be discriminating).
    If no meaningful tokens remain, every result is kept.
    """
    tokens = [
        t.lower()
        for t in re.split(r"[\s\-_/]+", query.strip())
        if len(t) >= 3
    ]
    if not tokens:
        return True
    haystack = " ".join([
        result.get("title") or "",
        result.get("body") or "",
        result.get("subreddit") or "",
    ]).lower()
    return all(tok in haystack for tok in tokens)


# ── Alert level ───────────────────────────────────────────────────────────────

def compute_alert_level(results: list, trend_dir: str) -> str:
    n = len(results)
    neg_count = sum(1 for r in results if r.get("sentiment") == "negative")
    neg_ratio = neg_count / n if n > 0 else 0

    if n >= 50 or (n >= 20 and neg_ratio > 0.4) or trend_dir == "rising" and n >= 30:
        return "HIGH"
    if n >= 15 or neg_ratio > 0.3 or trend_dir == "rising":
        return "MEDIUM"
    return "LOW"


# ── Main scan ─────────────────────────────────────────────────────────────────

def run_monitor(query: str, progress_cb=None) -> dict:
    all_results = []
    wiki_data = {}
    trend_data = {}

    def _reddit():
        all_results.extend(scan_reddit(query, progress_cb))

    def _gnews():
        all_results.extend(scan_google_news(query, progress_cb))

    def _hn():
        all_results.extend(scan_hackernews(query, progress_cb))

    def _wiki():
        nonlocal wiki_data
        wiki_data = scan_wikipedia(query, progress_cb)

    def _trends():
        nonlocal trend_data
        trend_data = scan_trends(query, progress_cb)

    threads = [
        threading.Thread(target=_reddit, daemon=True),
        threading.Thread(target=_gnews, daemon=True),
        threading.Thread(target=_hn, daemon=True),
        threading.Thread(target=_wiki, daemon=True),
        threading.Thread(target=_trends, daemon=True),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    # Filter out results where query terms don't appear in title/body
    all_results = [r for r in all_results if _is_relevant(r, query)]

    # Sort by timestamp descending
    all_results.sort(key=lambda x: x.get("ts", 0), reverse=True)

    # Source breakdown
    source_counts = {}
    for r in all_results:
        src = r.get("source", "Unknown")
        source_counts[src] = source_counts.get(src, 0) + 1

    # Sentiment totals
    sentiment_counts = {"positive": 0, "negative": 0, "neutral": 0}
    for r in all_results:
        s = r.get("sentiment", "neutral")
        sentiment_counts[s] = sentiment_counts.get(s, 0) + 1

    alert_level = compute_alert_level(all_results, trend_data.get("direction", "flat"))

    # Convert ts to human-readable
    for r in all_results:
        ts = r.get("ts", 0)
        try:
            r["time_str"] = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
        except Exception:
            r["time_str"] = ""

    if progress_cb:
        progress_cb("Done")

    return {
        "query": query,
        "results": all_results,
        "source_counts": source_counts,
        "sentiment_counts": sentiment_counts,
        "alert_level": alert_level,
        "trend": trend_data,
        "wikipedia": wiki_data,
        "total": len(all_results),
    }

"""
strategy/news_sentiment.py
───────────────────────────
Fetches live forex news from Finnhub and uses Google Gemini AI
to score sentiment as BUY / SELL / HOLD.

Acts as the 5th voter in the signal engine.
Also hard-blocks trading during high-impact economic events (NFP, CPI, FOMC).

To switch to Anthropic Claude later:
  - Replace _analyze_gemini() with _analyze_claude()
  - Change get_news_signal() to call _analyze_claude() instead
"""

import json
import logging
from datetime import datetime, timezone, timedelta

import requests

logger = logging.getLogger(__name__)

_FINNHUB_BASE = "https://finnhub.io/api/v1"

# Keywords to filter news relevant to each trading pair
_KEYWORDS = {
    "EURUSD": ["EUR", "euro", "ECB", "eurozone", "dollar", "Fed", "Federal Reserve", "inflation"],
    "GBPUSD": ["GBP", "pound", "sterling", "BOE", "Bank of England", "dollar", "Fed"],
    "XAUUSD": ["gold", "XAU", "bullion", "safe haven", "dollar", "Fed", "inflation", "yields"],
}

# Finnhub impact levels treated as high-impact
_HIGH_IMPACT_LEVELS = {"high", "3"}


# ── Finnhub: news ─────────────────────────────────────────────────────────────

def fetch_forex_news(symbol: str, api_key: str, hours_back: int = 6) -> list[str]:
    """Return recent headline strings relevant to the symbol (last N hours)."""
    if not api_key:
        return []
    try:
        resp = requests.get(
            f"{_FINNHUB_BASE}/news",
            params={"category": "forex", "token": api_key},
            timeout=10,
        )
        resp.raise_for_status()
        articles = resp.json()
    except Exception as exc:
        logger.warning(f"Finnhub news fetch failed: {exc}")
        return []

    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours_back)
    keywords = _KEYWORDS.get(symbol, ["forex", "currency", "dollar"])

    headlines = []
    for article in articles:
        if article.get("datetime", 0) < cutoff.timestamp():
            continue
        headline = article.get("headline", "")
        if any(kw.lower() in headline.lower() for kw in keywords):
            headlines.append(headline)

    return headlines[:10]


# ── Finnhub: economic calendar ────────────────────────────────────────────────

def is_high_impact_event_soon(api_key: str, hours_ahead: int = 2) -> tuple[bool, str]:
    """
    Return (True, event_name) if a high-impact economic event is within hours_ahead.
    Return (False, "") if clear.
    """
    if not api_key:
        return False, ""
    try:
        now = datetime.now(timezone.utc)
        resp = requests.get(
            f"{_FINNHUB_BASE}/calendar/economic",
            params={
                "from": now.strftime("%Y-%m-%d"),
                "to": (now + timedelta(days=1)).strftime("%Y-%m-%d"),
                "token": api_key,
            },
            timeout=10,
        )
        resp.raise_for_status()
        events = resp.json().get("economicCalendar", [])
    except Exception as exc:
        logger.warning(f"Finnhub calendar fetch failed: {exc}")
        return False, ""

    window_end = now + timedelta(hours=hours_ahead)
    for event in events:
        if str(event.get("impact", "")).lower() not in _HIGH_IMPACT_LEVELS:
            continue
        try:
            event_time_str = event.get("time", "")
            event_time = datetime.fromisoformat(event_time_str.replace("Z", "+00:00"))
            if now <= event_time <= window_end:
                return True, event.get("event", "Unknown high-impact event")
        except Exception:
            continue

    return False, ""


# ── AI sentiment: Google Gemini ───────────────────────────────────────────────

def _analyze_gemini(headlines: list[str], symbol: str, api_key: str) -> dict:
    """Send headlines to Google Gemini and return sentiment dict."""
    try:
        import google.generativeai as genai
    except ImportError:
        logger.warning("google-generativeai not installed — run: pip install google-generativeai")
        return {"action": "HOLD", "confidence": 0, "reason": "Gemini package not installed"}

    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")

        headlines_text = "\n".join(f"- {h}" for h in headlines)
        prompt = f"""You are a professional forex market analyst.
Analyze these recent news headlines about the {symbol} currency pair and determine the overall short-term market sentiment.

Headlines:
{headlines_text}

Respond ONLY with valid JSON (no markdown, no extra text):
{{"action": "BUY", "confidence": 75, "reason": "one-line reason"}}

Rules:
- action must be exactly "BUY", "SELL", or "HOLD"
- confidence is 0-100 (how confident you are in the direction)
- reason is one sentence max
- Use HOLD when headlines are mixed, unclear, or unrelated to {symbol}
- Focus on short-term (next few hours) impact only"""

        response = model.generate_content(prompt)
        text = response.text.strip()

        # Strip markdown code fences if Gemini adds them
        if "```" in text:
            parts = text.split("```")
            for part in parts:
                part = part.strip()
                if part.startswith("json"):
                    part = part[4:].strip()
                try:
                    result = json.loads(part)
                    break
                except Exception:
                    continue
            else:
                result = {}
        else:
            result = json.loads(text)

        action = result.get("action", "HOLD").upper()
        if action not in ("BUY", "SELL", "HOLD"):
            action = "HOLD"

        return {
            "action"    : action,
            "confidence": float(result.get("confidence", 50)),
            "reason"    : result.get("reason", ""),
        }

    except json.JSONDecodeError:
        logger.warning("Gemini returned invalid JSON — defaulting to HOLD")
        return {"action": "HOLD", "confidence": 0, "reason": "JSON parse error"}
    except Exception as exc:
        logger.warning(f"Gemini analysis failed: {exc}")
        return {"action": "HOLD", "confidence": 0, "reason": str(exc)}


# ── AI sentiment: Anthropic Claude (plug in later) ────────────────────────────

def _analyze_claude(headlines: list[str], symbol: str, api_key: str) -> dict:
    """
    Anthropic Claude sentiment — plug this in when you get your API key.
    Replace _analyze_gemini() call in get_news_signal() with _analyze_claude().
    """
    try:
        import anthropic
    except ImportError:
        logger.warning("anthropic not installed — run: pip install anthropic")
        return {"action": "HOLD", "confidence": 0, "reason": "Anthropic package not installed"}

    try:
        client = anthropic.Anthropic(api_key=api_key)
        headlines_text = "\n".join(f"- {h}" for h in headlines)
        message = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=200,
            messages=[{
                "role": "user",
                "content": f"""Analyze these {symbol} news headlines for short-term forex sentiment.
Headlines:
{headlines_text}

Reply ONLY with JSON: {{"action":"BUY|SELL|HOLD","confidence":0-100,"reason":"one line"}}"""
            }]
        )
        result = json.loads(message.content[0].text.strip())
        action = result.get("action", "HOLD").upper()
        if action not in ("BUY", "SELL", "HOLD"):
            action = "HOLD"
        return {
            "action"    : action,
            "confidence": float(result.get("confidence", 50)),
            "reason"    : result.get("reason", ""),
        }
    except Exception as exc:
        logger.warning(f"Claude analysis failed: {exc}")
        return {"action": "HOLD", "confidence": 0, "reason": str(exc)}


# ── Public API ────────────────────────────────────────────────────────────────

def get_news_signal(symbol: str, finnhub_key: str, gemini_key: str) -> dict:
    """
    Main entry point called by main.py.

    Returns
    -------
    {
        "action"    : "BUY" | "SELL" | "HOLD",
        "confidence": 0-100,
        "reason"    : str,
        "blocked"   : bool,   # True = high-impact event nearby → skip trade entirely
        "headlines" : int,    # number of headlines analyzed
    }
    """
    # 1. Hard block: high-impact economic event coming up
    blocked, event_name = is_high_impact_event_soon(finnhub_key)
    if blocked:
        logger.info(f"{symbol}: BLOCKED — high-impact event soon: {event_name}")
        return {
            "action"    : "HOLD",
            "confidence": 0,
            "reason"    : f"High-impact event: {event_name}",
            "blocked"   : True,
            "headlines" : 0,
        }

    # 2. Fetch relevant headlines
    headlines = fetch_forex_news(symbol, finnhub_key)
    if not headlines:
        logger.info(f"{symbol}: No relevant news — news voter abstains")
        return {
            "action"    : "HOLD",
            "confidence": 0,
            "reason"    : "No relevant news found",
            "blocked"   : False,
            "headlines" : 0,
        }

    logger.info(f"{symbol}: Sending {len(headlines)} headlines to Gemini ...")

    # 3. AI sentiment — swap _analyze_gemini for _analyze_claude when ready
    result = _analyze_gemini(headlines, symbol, gemini_key)
    result["blocked"]   = False
    result["headlines"] = len(headlines)

    logger.info(
        f"{symbol} news: {result['action']} ({result['confidence']:.0f}%) — {result['reason']}"
    )
    return result

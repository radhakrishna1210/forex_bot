"""Quick test — Finnhub news + Gemini sentiment (no MT5 needed)."""

from config import Config
from strategy.news_sentiment import (
    fetch_forex_news,
    is_high_impact_event_soon,
    get_news_signal,
)

cfg = Config()

print("=" * 54)
print("  NEWS SENTIMENT TEST")
print("=" * 54)

# 1. Economic calendar
print("\n[1] Checking for high-impact events in next 2 hours...")
blocked, event = is_high_impact_event_soon(cfg.FINNHUB_API_KEY)
if blocked:
    print(f"  !! BLOCKED — {event}")
else:
    print("  Clear — no high-impact events soon.")

# 2. News headlines per pair
for pair in cfg.TRADING_PAIRS:
    print(f"\n[2] Fetching news for {pair}...")
    headlines = fetch_forex_news(pair, cfg.FINNHUB_API_KEY)
    if headlines:
        for h in headlines:
            print(f"  • {h}")
    else:
        print("  No relevant headlines found.")

# 3. Full signal (Gemini analysis)
print("\n[3] Running full news signal (Gemini AI)...")
for pair in cfg.TRADING_PAIRS:
    result = get_news_signal(pair, cfg.FINNHUB_API_KEY, cfg.GEMINI_API_KEY)
    print(
        f"  {pair}: {result['action']:4s} | "
        f"confidence={result['confidence']:.0f}% | "
        f"blocked={result['blocked']} | "
        f"headlines={result['headlines']} | "
        f"{result['reason']}"
    )

print("\n" + "=" * 54)
print("  Done.")
print("=" * 54)

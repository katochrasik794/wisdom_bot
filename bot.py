import feedparser
import requests
import schedule
import time
import sqlite3
import os
from datetime import datetime, timedelta, timezone
import calendar

# ================= CONFIG =================
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID")

if not BOT_TOKEN or not CHANNEL_ID:
    raise RuntimeError("❌ BOT_TOKEN or CHANNEL_ID not set")

# RSS feeds
RSS_FEEDS = [
    "https://www.investing.com/rss/news_25.rss",
    "https://www.actionforex.com/rss.xml",
    "https://www.fxempire.com/api/v1/en/articles/rss/news",
    "https://www.litefinance.org/rss/",
    "https://www.ifxlive.com/forex_rss"
]

KEYWORDS = [
    "forex", "fx", "usd", "eur", "gbp", "jpy",
    "aud", "cad", "chf", "nzd", "currency",
    "interest rate", "inflation", "central bank",
    "federal reserve", "ecb", "boj", "boe"
]

# Fetch news from last N days
DAYS_BACK = 3
CUTOFF_TIME = datetime.now(timezone.utc) - timedelta(days=DAYS_BACK)

# ================= DATABASE =================
conn = sqlite3.connect("news.db", check_same_thread=False)
cur = conn.cursor()
cur.execute("""
CREATE TABLE IF NOT EXISTS posted_news (
    id TEXT PRIMARY KEY
)
""")
conn.commit()

# ================= TELEGRAM =================
def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHANNEL_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    return requests.post(url, json=payload, timeout=10).ok

# ================= UTILS =================
def is_posted(news_id):
    cur.execute("SELECT 1 FROM posted_news WHERE id = ?", (news_id,))
    return cur.fetchone() is not None

def mark_posted(news_id):
    cur.execute("INSERT OR IGNORE INTO posted_news VALUES (?)", (news_id,))
    conn.commit()

def keyword_match(text):
    text = text.lower()
    return any(k in text for k in KEYWORDS)

def get_entry_datetime(entry):
    """
    Safely extract published time from RSS entry
    """
    if hasattr(entry, "published_parsed") and entry.published_parsed:
       return datetime.fromtimestamp(
    calendar.timegm(entry.published_parsed),
    tz=timezone.utc
)

    if hasattr(entry, "updated_parsed") and entry.updated_parsed:
        return datetime.utcfromtimestamp(calendar.timegm(entry.updated_parsed))
    return None

# ================= FETCH & POST =================
def fetch_and_post():
    print("🔍 Checking forex news (last 3 days)...")

    for feed_url in RSS_FEEDS:
        feed = feedparser.parse(feed_url)

        for entry in feed.entries:
            news_id = entry.get("id") or entry.get("link")
            title = entry.get("title", "")
            link = entry.get("link", "")

            if not news_id or is_posted(news_id):
                continue

            if not keyword_match(title):
                continue

            published_time = get_entry_datetime(entry)
            if not published_time:
                continue

            # ⏱ Date filter (last 3 days)
            if published_time < CUTOFF_TIME:
                continue

            message = f"""
📊 <b>Forex News Update</b>

📰 {title}

🔗 <a href="{link}">Read more</a>
🕒 {published_time.strftime('%d %b %Y | %H:%M UTC')}
""".strip()

            try:
                if send_message(message):
                    mark_posted(news_id)
                    time.sleep(2)
            except Exception as e:
                print("Telegram error:", e)

# ================= SCHEDULER =================
schedule.every(10).minutes.do(fetch_and_post)

print("🚀 Forex Telegram RSS Bot Started")
fetch_and_post()  # ✅ first run: last 3 days

while True:
    schedule.run_pending()
    time.sleep(1)

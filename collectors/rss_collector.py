
import json
import feedparser
import requests
import html
import hashlib
import os
import time


from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone


HEADERS = {
    "User-Agent": "BanglaPulse/1.0"
}

OUTPUT_FILE = "logs/news_articles.json"


def clean_html(text):
    soup = BeautifulSoup(text or "", "html.parser")
    return html.unescape(soup.get_text(" ", strip=True))


def generate_article_id(article):

    unique_value = article.get("url") or article.get("title", "")

    return hashlib.sha256(
        unique_value.strip().lower().encode("utf-8")
    ).hexdigest()


def collect_feed(source):

    response = requests.get(
        source["feed_url"],
        headers=HEADERS,
        timeout=20
    )

    response.raise_for_status()

    feed = feedparser.parse(response.content)

    articles = []

    for entry in feed.entries:

        article = {
            "source": source["name"],
            "title": clean_html(entry.get("title", "")),
            "url": entry.get("link", ""),
            "published": entry.get("published", ""),
            "summary": clean_html(entry.get("summary", "")),
            "language": source.get("language", "unknown"),
            "collected_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

        article["article_id"] = generate_article_id(article)

        articles.append(article)

    return articles


def load_existing_articles():

    if not os.path.exists(OUTPUT_FILE):
        return []

    with open(OUTPUT_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_articles(articles):

    os.makedirs("logs", exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            articles,
            file,
            ensure_ascii=False,
            indent=4
        )


def collect_once():

    with open("logs/source_report.json", "r", encoding="utf-8") as file:
        report = json.load(file)

    working_sources = [
        {
            "name": item["name"],
            "feed_url": item["feed_url"],
            "language": item.get("language", "unknown")
        }
        for item in report
        if item["rss_status"] == "Working"
    ]

    existing_articles = load_existing_articles()

    existing_ids = {
        article.get("article_id") or generate_article_id(article)
        for article in existing_articles
    }

    new_articles = []

    with ThreadPoolExecutor(max_workers=5) as executor:

        tasks = {
            executor.submit(collect_feed, source): source
            for source in
            working_sources
        }

        for task in as_completed(tasks):

            source = tasks[task]

            try:
                articles = task.result()
                source_new = 0

                for article in articles:

                    article_id = article["article_id"]

                    if article_id in existing_ids:
                        continue

                    existing_ids.add(article_id)
                    new_articles.append(article)
                    source_new += 1

                print(
                    f"{source['name']}: "
                    f"{len(articles)} checked, "
                    f"{source_new} new"
                )

            except Exception as error:
                print(f"{source['name']}: Failed - {error}")

    all_articles = existing_articles + new_articles

    save_articles(all_articles)

    print("\nExisting articles:", len(existing_articles))
    print("New articles:", len(new_articles))
    print("Total articles:", len(all_articles))
    print("Saved:", OUTPUT_FILE)


def main():

    while True:

        print("\n========== BanglaPulse Monitoring ==========")

        try:
            collect_once()

        except Exception as error:
            print("Monitoring error:", error)

        print("\nNext check in 5 minutes...")

        time.sleep(300)


if __name__ == "__main__":
    main()
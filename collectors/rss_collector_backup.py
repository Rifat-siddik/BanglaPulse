import json
import feedparser
import requests
import html

from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone


HEADERS = {
    "User-Agent": "BanglaPulse/1.0"
}


def clean_html(text):
    soup = BeautifulSoup(text or "", "html.parser")
    return html.unescape(soup.get_text(" ", strip=True))


def collect_feed(source):

    feed_url = source["feed_url"]

    response = requests.get(
        feed_url,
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

        articles.append(article)

    return articles


def main():

    with open("logs/source_report.json", "r") as file:
        report = json.load(file)

    working_sources = [
        {
            "name": item["name"],
            "feed_url": item["feed_url"],
            "language": "unknown"
        }
        for item in report
        if item["rss_status"] == "Working"
    ]

    all_articles = []

    with ThreadPoolExecutor(max_workers=5) as executor:

        tasks = {
            executor.submit(collect_feed, source): source
            for source in working_sources
        }

        for task in as_completed(tasks):

            source = tasks[task]

            try:
                articles = task.result()
                all_articles.extend(articles)

                print(
                    f"{source['name']}: "
                    f"{len(articles)} articles collected"
                )

            except Exception as error:

                print(
                    f"{source['name']}: Failed - {error}"
                )

    with open("logs/news_articles.json", "w") as file:

        json.dump(
            all_articles,
            file,
            ensure_ascii=False,
            indent=4
        )

    print("\nTotal articles:", len(all_articles))
    print("Saved: logs/news_articles.json")


if __name__ == "__main__":
    main()
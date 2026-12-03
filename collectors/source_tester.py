import json
import requests
import feedparser

from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed


HEADERS = {
    "User-Agent": "BanglaPulse/1.0 (News Research Project)"
}

TIMEOUT = 15


def check_website(url):
    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=TIMEOUT
        )

        return {
            "status": response.status_code,
            "html": response.text,
            "final_url": response.url
        }

    except requests.RequestException as error:
        return {
            "status": "Failed",
            "html": "",
            "error": str(error)
        }


def discover_feeds(html, website):
    feeds = []

    soup = BeautifulSoup(html, "html.parser")

    for link in soup.find_all("link"):
        rel = link.get("rel", [])
        rel = [item.lower() for item in rel]

        feed_type = link.get("type", "").lower()

        if "alternate" in rel and (
            "rss" in feed_type or "atom" in feed_type
        ):
            href = link.get("href")

            if href:
                feeds.append(
                    requests.compat.urljoin(website, href)
                )

    common_paths = [
        "/feed",
        "/feed/",
        "/rss",
        "/rss.xml",
        "/feed.xml",
        "/atom.xml"
    ]

    for path in common_paths:
        feeds.append(
            requests.compat.urljoin(website, path)
        )

    return list(dict.fromkeys(feeds))


def test_feed(feed_url):
    try:
        response = requests.get(
            feed_url,
            headers=HEADERS,
            timeout=TIMEOUT
        )

        if response.status_code != 200:
            return None

        parsed = feedparser.parse(response.content)

        if parsed.entries:
            return {
                "feed_url": feed_url,
                "articles_found": len(parsed.entries),
                "sample_title": parsed.entries[0].get(
                    "title", "Unknown"
                )
            }

    except requests.RequestException:
        pass

    return None


def test_source(source):

    result = {
        "name": source["name"],
        "website": source["website"],
        "website_status": "Failed",
        "rss_status": "Not Found",
        "feed_url": "",
        "articles_found": 0,
        "sample_title": ""
    }

    website_data = check_website(source["website"])

    if website_data["status"] != 200:
        result["website_status"] = website_data["status"]
        return result

    result["website_status"] = website_data["status"]

    feed_urls = []

    if source.get("rss_url"):
        feed_urls.append(source["rss_url"])

    discovered = discover_feeds(
        website_data["html"],
        website_data["final_url"]
    )

    feed_urls.extend(discovered)

    feed_urls = list(dict.fromkeys(feed_urls))

    for feed_url in feed_urls:

        feed_result = test_feed(feed_url)

        if feed_result:
            result["rss_status"] = "Working"
            result["feed_url"] = feed_result["feed_url"]
            result["articles_found"] = feed_result["articles_found"]
            result["sample_title"] = feed_result["sample_title"]
            break

    return result


def main():

    with open("config/sources.json", "r") as file:
        sources = json.load(file)

    results = []

    print("\nBanglaPulse - Bulk Source Testing")
    print("=" * 65)

    with ThreadPoolExecutor(max_workers=5) as executor:

        tasks = [
            executor.submit(test_source, source)
            for source in sources
        ]

        for task in as_completed(tasks):
            result = task.result()
            results.append(result)

            print(
                f"{result['name']:<25}"
                f"Website: {str(result['website_status']):<10}"
                f"RSS: {result['rss_status']}"
            )

    with open("logs/source_report.json", "w") as file:
        json.dump(results, file, indent=4, ensure_ascii=False)

    print("\n" + "=" * 65)
    print(f"Total sources tested: {len(results)}")
    print("Full report saved: logs/source_report.json")


if __name__ == "__main__":
    main()
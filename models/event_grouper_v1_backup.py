import json
import re
from datetime import timedelta, timezone
from email.utils import parsedate_to_datetime

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


INPUT_FILE = "logs/unique_articles.json"
OUTPUT_FILE = "logs/events.json"

SIMILARITY_THRESHOLD = 0.45
MAX_DATE_DIFFERENCE = 7


def clean_text(text):
    text = (text or "").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse_date(published):
    try:
        date = parsedate_to_datetime(published)

        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        return date.astimezone(timezone.utc)

    except (TypeError, ValueError, OverflowError):
        return None


def load_articles():
    with open(INPUT_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def group_events(articles):

    if not articles:
        return []

    titles = [
        clean_text(article.get("title", ""))
        for article in articles
    ]

    dates = [
        parse_date(article.get("published", ""))
        for article in articles
    ]

    vectorizer = TfidfVectorizer(
        analyzer="char",
        ngram_range=(2, 5),
        min_df=1
    )

    matrix = vectorizer.fit_transform(titles)
    similarity_matrix = cosine_similarity(matrix)

    visited = set()
    events = []

    for i in range(len(articles)):

        if i in visited:
            continue

        group = [i]
        visited.add(i)

        for j in range(i + 1, len(articles)):

            if j in visited:
                continue

            if dates[i] is None or dates[j] is None:
                continue

            date_difference = abs(dates[i] - dates[j])

            if date_difference > timedelta(days=MAX_DATE_DIFFERENCE):
                continue

            similarity = similarity_matrix[i, j]

            if similarity >= SIMILARITY_THRESHOLD:
                group.append(j)
                visited.add(j)

        if len(group) >= 2:

            event_articles = [
                articles[index]
                for index in group
            ]

            events.append({
                "event_id": len(events) + 1,
                "main_title": event_articles[0]["title"],
                "article_count": len(event_articles),
                "sources": sorted(set(
                    article.get("source", "")
                    for article in event_articles
                )),
                "articles": event_articles
            })

    return events


def main():

    articles = load_articles()

    print("Total articles:", len(articles))
    print("Date difference limit:", MAX_DATE_DIFFERENCE, "days")
    print("Grouping events...")

    events = group_events(articles)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            events,
            file,
            ensure_ascii=False,
            indent=4
        )

    print("\nTotal common events:", len(events))
    print("Saved:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
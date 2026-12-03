import json
import hashlib


def normalize(text):
    return " ".join((text or "").lower().strip().split())


def generate_hash(article):
    source = normalize(article.get("source", ""))
    title = normalize(article.get("title", ""))

    content = source + "|" + title

    return hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()


def remove_duplicates(articles):
    unique_articles = []
    seen_hashes = set()
    
    duplicate_count = 0

    for article in articles:
        article_hash = generate_hash(article)

        if article_hash in seen_hashes:
            duplicate_count += 1
            continue

        seen_hashes.add(article_hash)
        unique_articles.append(article)

    return unique_articles, duplicate_count


def main():
    with open("logs/news_articles.json", "r", encoding="utf-8") as file:
        articles = json.load(file)

    unique_articles, duplicate_count = remove_duplicates(articles)

    with open("logs/unique_articles.json", "w", encoding="utf-8") as file:
        json.dump(
            unique_articles,
            file,
            ensure_ascii=False,
            indent=4
        )

    print("Original articles:", len(articles))
    print("Duplicates removed:", duplicate_count)
    print("Unique articles:", len(unique_articles))
    print("Saved: logs/unique_articles.json")


if __name__ == "__main__":
    main()
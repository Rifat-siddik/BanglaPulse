import json
import re
import unicodedata


ENTITY_FILE = "config/political_entities.json"


def normalize_text(text):
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().casefold()


def load_entities():
    with open(ENTITY_FILE, encoding="utf-8") as file:
        return json.load(file).get("entities", [])


def detect_entities(text):
    normalized_text = normalize_text(text)
    entities = load_entities()

    matches = []
    seen = set()

    for entity in entities:
        aliases = sorted(
            entity.get("aliases", []),
            key=len,
            reverse=True
        )

        for alias in aliases:
            normalized_alias = normalize_text(alias)

            if not normalized_alias:
                continue

            pattern = re.escape(normalized_alias)

            if re.search(pattern, normalized_text):
                entity_id = entity["entity_id"]

                if entity_id not in seen:
                    matches.append({
                        "entity_id": entity_id,
                        "name": entity["canonical_name"],
                        "entity_type": entity["entity_type"],
                        "matched_alias": alias,
                        "stance": "uncertain"
                    })

                    seen.add(entity_id)

                break

    return matches


if __name__ == "__main__":
    test_comments = [
        "জেল থেকে আওয়ামী লীগের নেতাদের মুক্ত করছেন না কেন?",
        "বাহ দারুন তো তারেক জিয়া অসাধারণ দেশ পরিচালনা করতেছে",
        "স্পিকার হাফিজ উদ্দিন পাকিস্তানে গেছেন",
        "আজকে ট্রেন দুর্ঘটনা হয়েছে"
    ]

    for comment in test_comments:
        print("\nComment:", comment)
        print("Entities:", detect_entities(comment))

import json
import os
import re
import unicodedata
from datetime import datetime, timezone


INPUT_FILE = "logs/comment_analysis.json"
RAW_FILE = "logs/social_data.json"
OUTPUT_FILE = "logs/comment_analysis.json"


POSITIVE_WORDS = [
    "ভালো", "দারুণ", "অসাধারণ", "চমৎকার",
    "সুন্দর", "ধন্যবাদ", "প্রশংসা", "সফল"
]

NEGATIVE_WORDS = [
    "খারাপ", "ধ্বংস", "অপমানজনক", "দুর্নীতি",
    "ব্যর্থ", "অন্যায়", "অপরাধ", "ক্ষতি",
    "মৃত্যু", "দুর্ঘটনা", "আগুন"
]

ANGER_WORDS = [
    "রাগ", "ক্ষোভ", "ধ্বংস", "অন্যায়",
    "অপরাধ", "ঘৃণা"
]

SADNESS_WORDS = [
    "দুঃখ", "কষ্ট", "কান্না", "মৃত্যু", "ক্ষতি"
]

FEAR_WORDS = [
    "ভয়", "আতঙ্ক", "শেষ হয়ে যাবো", "নিরাপত্তাহীন"
]

EVENT_WORDS = [
    "ট্রেন", "যমুনা", "বগি", "আগুন",
    "আসন", "দুর্ঘটনা", "রেল"
]

POSITIVE_EMOJI = r"[😀😃😄😁😊😍🥰❤❤️👍🎉]"
NEGATIVE_EMOJI = r"[😢😭😞😔😡🤬😠💔👎]"


def normalize(text):
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"\s+", " ", text).casefold().strip()


def find_words(text, words):
    return [word for word in words if normalize(word) in text]


def analyze_comment_sentiment(text):
    normalized = normalize(text)

    positive = find_words(normalized, POSITIVE_WORDS)
    negative = find_words(normalized, NEGATIVE_WORDS)

    if re.search(POSITIVE_EMOJI, text):
        positive.append("positive_emoji")

    if re.search(NEGATIVE_EMOJI, text):
        negative.append("negative_emoji")

    # Praise combined with laughter may be sarcasm.
    sarcasm_possible = bool(
        re.search(r"[😂🤣]", text) and positive
    )

    if sarcasm_possible:
        label = "uncertain"
        confidence = 0.0
    elif positive and negative:
        label = "mixed"
        confidence = 0.4
    elif positive:
        label = "positive"
        confidence = 0.5
    elif negative:
        label = "negative"
        confidence = 0.5
    else:
        label = "uncertain"
        confidence = 0.0

    return {
        "label": label,
        "confidence": confidence,
        "evidence": {
            "positive": positive,
            "negative": negative,
            "possible_sarcasm": sarcasm_possible
        }
    }


def analyze_emotions(text):
    normalized = normalize(text)
    emotions = []

    if find_words(normalized, ANGER_WORDS):
        emotions.append("anger")

    if find_words(normalized, SADNESS_WORDS):
        emotions.append("sadness")

    if find_words(normalized, FEAR_WORDS):
        emotions.append("fear")

    if re.search(r"[😢😭😞😔💔]", text):
        emotions.append("sadness")

    if re.search(r"[😡🤬😠]", text):
        emotions.append("anger")

    if re.search(r"[😀😃😄😁😊😍🥰🎉]", text):
        emotions.append("joy")

    if re.search(r"[😂🤣]", text):
        emotions.append("possible_sarcasm_or_laughter")

    return list(dict.fromkeys(emotions))


def detect_event_relevance(text, entities):
    normalized = normalize(text)

    if find_words(normalized, EVENT_WORDS):
        return "relevant"

    # Political discussion without event-related evidence.
    if entities:
        return "unrelated"

    # Emotion-only comments in the event's video discussion.
    if re.search(r"[😢😭😞😔💔]", text):
        return "relevant"

    return "uncertain"


def analyze_event_sentiment(text, relevance, comment_result):
    if relevance != "relevant":
        return {
            "label": "uncertain",
            "confidence": 0.0,
            "evidence": [],
            "emotions": [],
            "event_relevance": relevance
        }

    return {
        "label": comment_result["label"],
        "confidence": comment_result["confidence"],
        "evidence": comment_result["evidence"],
        "emotions": analyze_emotions(text),
        "event_relevance": relevance
    }


def analyze_entity_stance(text, entities):
    normalized = normalize(text)
    results = []

    for entity in entities:
        entity_id = entity.get("entity_id")
        stance = "uncertain"

        # Conservative rule: explicit criticism near the entity.
        if entity_id == "party_awami_league":
            if re.search(
                r"আওয়ামী\s*লীগ.{0,35}ধ্বংস|"
                r"আওয়ামী\s*লীগ.{0,35}ধ্বংস",
                normalized
            ):
                stance = "criticism"

        results.append({
            "entity_id": entity_id,
            "name": entity.get("name", ""),
            "entity_type": entity.get("entity_type", ""),
            "stance": stance,
            "confidence": 0.5 if stance == "criticism" else 0.0
        })

    return results


def analyze_record(record):
    text = record.get("original_text", "")
    entities = record.get("entities", [])

    comment_result = analyze_comment_sentiment(text)
    emotions = analyze_emotions(text)

    relevance = detect_event_relevance(text, entities)

    record["comment_sentiment"] = {
        **comment_result,
        "emotions": emotions
    }

    record["event_sentiment"] = analyze_event_sentiment(
        text, relevance, comment_result
    )

    record["entity_stance"] = analyze_entity_stance(
        text, entities
    )

    record["model_version"] = "banglapulse-rule-baseline-v2"
    record["analyzed_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    return record


def main():
    if not os.path.exists(INPUT_FILE):
        print("Analysis file not found:", INPUT_FILE)
        return

    with open(INPUT_FILE, encoding="utf-8") as file:
        records = json.load(file)

    analyzed = [analyze_record(record) for record in records]

    temp_file = OUTPUT_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(analyzed, file, ensure_ascii=False, indent=4)
        file.flush()
        os.fsync(file.fileno())

    os.replace(temp_file, OUTPUT_FILE)

    print("\nAnalysis completed.")
    print("Total comments:", len(analyzed))

    for dimension in [
        "comment_sentiment",
        "event_sentiment"
    ]:
        print(f"\n{dimension}:")
        counts = {}

        for item in analyzed:
            label = item[dimension]["label"]
            counts[label] = counts.get(label, 0) + 1

        for label, count in counts.items():
            print(f"  {label}: {count}")

    stance_count = sum(
        1 for item in analyzed
        for entity in item["entity_stance"]
        if entity["stance"] != "uncertain"
    )

    print("\nConfident entity stances:", stance_count)
    print("Saved:", OUTPUT_FILE)


if __name__ == "__main__":
    main()

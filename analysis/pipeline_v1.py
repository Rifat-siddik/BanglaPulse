import json
import re
import unicodedata
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent.parent

SOCIAL_FILE = ROOT / "logs/social_data.json"
EVENT_FILE = ROOT / "logs/events.json"
ENTITY_FILE = ROOT / "config/political_entities.json"

OUTPUT_DIR = ROOT / "analysis/output"

MODEL_VERSION = "banglapulse-analysis-v1.0"


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")

    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()

    temp.replace(path)


def normalize(text):
    text = unicodedata.normalize("NFC", str(text))
    return re.sub(r"\s+", " ", text).casefold().strip()


def contains_any(text, words):
    return [word for word in words if normalize(word) in text]


POSITIVE_WORDS = [
    "ভালো", "দারুণ", "অসাধারণ", "চমৎকার",
    "সুন্দর", "ধন্যবাদ", "প্রশংসা", "সফল"
]

NEGATIVE_WORDS = [
    "খারাপ", "ধ্বংস", "অপমানজনক", "দুর্নীতি",
    "ব্যর্থ", "অন্যায়", "অপরাধ", "ক্ষতি"
]

ANGER_WORDS = ["রাগ", "ক্ষোভ", "ঘৃণা", "অন্যায়"]
SADNESS_WORDS = ["দুঃখ", "কষ্ট", "কান্না", "মৃত্যু", "ক্ষতি"]
FEAR_WORDS = ["ভয়", "আতঙ্ক", "নিরাপত্তাহীন"]


def detect_entities(text, entity_config):
    normalized = normalize(text)
    found = []

    for entity in entity_config:
        matches = []

        for alias in sorted(
            entity.get("aliases", []),
            key=len,
            reverse=True
        ):
            alias_normalized = normalize(alias)

            if alias_normalized and alias_normalized in normalized:
                matches.append(alias)

        if matches:
            found.append({
                "entity_id": entity["entity_id"],
                "name": entity["canonical_name"],
                "entity_type": entity["entity_type"],
                "matched_aliases": list(dict.fromkeys(matches))
            })

    return found


def analyze_sentiment(text):
    normalized = normalize(text)

    positive = contains_any(normalized, POSITIVE_WORDS)
    negative = contains_any(normalized, NEGATIVE_WORDS)

    if re.search(r"[😀😃😄😁😊😍🥰❤❤️👍🎉]", text):
        positive.append("positive_emoji")

    if re.search(r"[😢😭😞😔😡🤬😠💔👎]", text):
        negative.append("negative_emoji")

    if re.search(r"[😂🤣]", text):
        return {
            "label": "uncertain",
            "confidence": 0.0,
            "evidence": {
                "positive": positive,
                "negative": negative,
                "possible_sarcasm": True
            }
        }

    if positive and negative:
        label, confidence = "mixed", 0.4
    elif positive:
        label, confidence = "positive", 0.5
    elif negative:
        label, confidence = "negative", 0.5
    else:
        label, confidence = "uncertain", 0.0

    return {
        "label": label,
        "confidence": confidence,
        "evidence": {
            "positive": positive,
            "negative": negative,
            "possible_sarcasm": False
        }
    }


def analyze_emotions(text):
    normalized = normalize(text)
    emotions = []

    if contains_any(normalized, ANGER_WORDS) or re.search(
        r"[😡🤬😠]", text
    ):
        emotions.append("anger")

    if contains_any(normalized, SADNESS_WORDS) or re.search(
        r"[😢😭😞😔💔]", text
    ):
        emotions.append("sadness")

    if contains_any(normalized, FEAR_WORDS):
        emotions.append("fear")

    if re.search(r"[😀😃😄😁😊😍🥰🎉]", text):
        emotions.append("joy")

    if re.search(r"[😂🤣]", text):
        emotions.append("possible_sarcasm_or_laughter")

    return list(dict.fromkeys(emotions))


def analyze_entity_stance(text, entities):
    normalized = normalize(text)
    results = []

    criticism_words = [
        "ধ্বংস", "দুর্নীতি", "ব্যর্থ", "অন্যায়",
        "অপরাধ", "ঘৃণা", "চোর", "অপসারণ"
    ]

    support_words = [
        "সমর্থন", "ভালো কাজ", "সঠিক সিদ্ধান্ত",
        "যোগ্য", "জনপ্রিয়", "পাশে আছি",
        "দারুণ", "অসাধারণ"
    ]

    sarcasm_marker = bool(re.search(r"[😂🤣]", text))

    for entity in entities:
        stance = "uncertain"
        confidence = 0.0
        evidence = []

        for alias in entity["matched_aliases"]:
            alias_text = normalize(alias)
            position = normalized.find(alias_text)

            if position < 0:
                continue

            start = max(0, position - 45)
            end = min(
                len(normalized),
                position + len(alias_text) + 45
            )
            context = normalized[start:end]

            criticism = contains_any(context, criticism_words)
            support = contains_any(context, support_words)

            if sarcasm_marker:
                evidence = criticism + support
                break

            if criticism and not support:
                stance = "criticism"
                confidence = 0.5
                evidence = criticism
                break

            if support and not criticism:
                stance = "support"
                confidence = 0.5
                evidence = support
                break

            if criticism and support:
                evidence = criticism + support
                break

        results.append({
            "entity_id": entity["entity_id"],
            "name": entity["name"],
            "entity_type": entity["entity_type"],
            "stance": stance,
            "confidence": confidence,
            "evidence": evidence
        })

    return results


def analyze_event_relevance(text, event, entities):
    normalized = normalize(text)

    title = normalize(event.get("main_title", ""))
    keywords = [
        word for word in re.findall(r"[\\w]+", title)
        if len(word) > 2
    ]

    matched = [
        word for word in keywords
        if word in normalized
    ]

    if len(matched) >= 2:
        return "relevant", matched

    strong_keywords = ["যমুনা", "তারাকান্দি", "ট্রেন", "বগি"]

    strong_matches = [
        word for word in strong_keywords
        if word in normalized and word in keywords
    ]

    if strong_matches:
        return "relevant", strong_matches

    # Sadness-only emoji in this event's video discussion.
    if re.fullmatch(r"[\\s😢😭😞😔💔]+", str(text)):
        return "relevant", ["sadness_emoji_video_context"]

    # Political entity mention without event evidence.
    if entities:
        return "unrelated", []

    return "uncertain", matched


def analyze_comment(comment, video, event, entity_config):
    text = comment.get("text", "")
    sentiment = analyze_sentiment(text)
    emotions = analyze_emotions(text)
    entities = detect_entities(text, entity_config)

    relevance, relevance_evidence = analyze_event_relevance(
        text, event, entities
    )

    # Emoji-only sadness can be related through the video context,
    # but ordinary sentiment words alone cannot establish relevance.
    if not normalize(text) and emotions:
        relevance = "uncertain"

    event_sentiment = sentiment if relevance == "relevant" else {
        "label": "uncertain",
        "confidence": 0.0,
        "evidence": {},
    }

    return {
        "comment_id": comment.get("comment_id", ""),
        "video_id": video.get("video_id", ""),
        "event_id": str(event.get("event_id", "")),
        "original_text": text,
        "published_at": comment.get("published_at"),
        "like_count": comment.get("like_count", 0),
        "entities": entities,
        "comment_sentiment": {
            **sentiment,
            "emotions": emotions
        },
        "event_sentiment": {
            **event_sentiment,
            "emotions": emotions if relevance == "relevant" else [],
            "event_relevance": relevance,
            "relevance_evidence": relevance_evidence
        },
        "entity_stance": analyze_entity_stance(text, entities),
        "model_version": MODEL_VERSION,
        "analyzed_at": datetime.now(timezone.utc).isoformat()
    }


def build_summaries(records):
    event_groups = defaultdict(list)

    for record in records:
        event_groups[record["event_id"]].append(record)

    event_summary = []

    for event_id, items in event_groups.items():
        sentiment_counts = Counter(
            item["event_sentiment"]["label"]
            for item in items
        )

        relevance_counts = Counter(
            item["event_sentiment"]["event_relevance"]
            for item in items
        )

        emotion_counts = Counter(
            emotion
            for item in items
            for emotion in item["event_sentiment"]["emotions"]
        )

        event_summary.append({
            "event_id": event_id,
            "total_comments": len(items),
            "event_sentiment": dict(sentiment_counts),
            "event_relevance": dict(relevance_counts),
            "emotions": dict(emotion_counts)
        })

    entity_groups = defaultdict(Counter)

    for item in records:
        for entity in item["entity_stance"]:
            entity_groups[entity["entity_id"]][
                entity["stance"]
            ] += 1

    entity_summary = [
        {
            "entity_id": entity_id,
            "stance_distribution": dict(counts),
            "total_mentions": sum(counts.values())
        }
        for entity_id, counts in entity_groups.items()
    ]

    return event_summary, entity_summary


def main():
    social = load_json(SOCIAL_FILE)
    events = load_json(EVENT_FILE)
    entity_config = load_json(ENTITY_FILE)["entities"]

    event_map = {
        str(event["event_id"]): event
        for event in events
    }

    records = []
    seen = set()
    missing_events = 0

    for social_event in social:
        event_id = str(social_event.get("event_id", ""))
        event = event_map.get(event_id)

        if not event:
            missing_events += 1
            continue

        for video in social_event.get("videos", []):
            for comment in video.get("comments", []):
                comment_id = comment.get("comment_id", "")
                video_id = video.get("video_id", "")

                if not comment_id:
                    continue

                key = (video_id, comment_id)

                if key in seen:
                    continue

                seen.add(key)

                records.append(
                    analyze_comment(
                        comment, video, event, entity_config
                    )
                )

    event_summary, entity_summary = build_summaries(records)

    save_json(OUTPUT_DIR / "comment_analysis.json", records)
    save_json(OUTPUT_DIR / "event_summary.json", event_summary)
    save_json(OUTPUT_DIR / "entity_summary.json", entity_summary)

    print("\nBanglaPulse Analysis Pipeline v1")
    print("=" * 40)
    print("Analyzed comments:", len(records))
    print("Missing events:", missing_events)
    print("Event summaries:", len(event_summary))
    print("Political entities:", len(entity_summary))
    print("Output:", OUTPUT_DIR)


if __name__ == "__main__":
    main()

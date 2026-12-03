import json
import os
from datetime import datetime, timezone

from analysis.comment_schema import create_comment_record
from analysis.entity_detector import detect_entities


RAW_DATA_FILE = "logs/social_data.json"
OUTPUT_FILE = "logs/comment_analysis.json"


def load_raw_data():
    with open(RAW_DATA_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def process_comments(data):
    records = []
    seen_comment_ids = set()

    for event in data:
        for video in event.get("videos", []):
            for comment in video.get("comments", []):

                comment_id = comment.get("comment_id")

                if not comment_id:
                    continue

                unique_key = (
                    video.get("video_id", ""),
                    comment_id
                )

                if unique_key in seen_comment_ids:
                    continue

                seen_comment_ids.add(unique_key)

                record = create_comment_record(
                    comment,
                    video,
                    event
                )

                # Detect political entities
                record.entities = detect_entities(
                    record.original_text
                )

                record.analyzed_at = datetime.now(
                    timezone.utc
                ).isoformat()

                records.append(record.to_dict())

    return records


def save_analysis(records):
    os.makedirs("logs", exist_ok=True)

    temp_file = OUTPUT_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(
            records,
            file,
            ensure_ascii=False,
            indent=4
        )
        file.flush()
        os.fsync(file.fileno())

    os.replace(temp_file, OUTPUT_FILE)


def main():
    print("Loading raw social data...")

    data = load_raw_data()

    print("Processing comments...")

    records = process_comments(data)

    save_analysis(records)

    detected = sum(
        1 for record in records if record["entities"]
    )

    print("\nProcessing completed.")
    print("Total comments:", len(records))
    print("Comments with detected entities:", detected)
    print("Output file:", OUTPUT_FILE)


if __name__ == "__main__":
    main()

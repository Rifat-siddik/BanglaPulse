import json

RESULT_FILE = "logs/comment_analysis.json"
LABEL_FILE = "logs/manual_labels.json"


def load_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def compare(name, expected, actual):
    total = len(expected)
    correct = sum(
        1 for key in expected
        if expected[key] == actual.get(key)
    )

    print(f"\n{name}")
    print("-" * 45)
    print("Correct:", correct, "/", total)
    print("Agreement:", f"{correct / total * 100:.1f}%" if total else "N/A")

    for key in expected:
        if expected[key] != actual.get(key):
            print("\nMismatch:", key)
            print("  Manual:", expected[key])
            print("  Analyzer:", actual.get(key))


def main():
    results = load_json(RESULT_FILE)
    manual = load_json(LABEL_FILE)["labels"]

    result_map = {
        item["comment_id"]: item for item in results
    }

    expected_comment = {}
    actual_comment = {}

    expected_event = {}
    actual_event = {}

    expected_relevance = {}
    actual_relevance = {}

    expected_stance = {}
    actual_stance = {}

    missing = []

    for label in manual:
        cid = label["comment_id"]

        if cid not in result_map:
            missing.append(cid)
            continue

        result = result_map[cid]

        expected_comment[cid] = label["comment_sentiment"]
        actual_comment[cid] = result["comment_sentiment"]["label"]

        expected_event[cid] = label["event_sentiment"]
        actual_event[cid] = result["event_sentiment"]["label"]

        expected_relevance[cid] = label["event_relevance"]
        actual_relevance[cid] = result["event_sentiment"]["event_relevance"]

        expected_entities = {
            item["entity_id"]: item["stance"]
            for item in label.get("entity_stance", [])
        }

        actual_entities = {
            item["entity_id"]: item["stance"]
            for item in result.get("entity_stance", [])
        }

        for entity_id, stance in expected_entities.items():
            key = f"{cid}:{entity_id}"
            expected_stance[key] = stance
            actual_stance[key] = actual_entities.get(
                entity_id, "missing"
            )

    print("MANUAL DATASET EVALUATION")
    print("=" * 45)
    print("Manual labels:", len(manual))
    print("Matched comments:", len(result_map) - len(missing))

    compare("Comment Sentiment", expected_comment, actual_comment)
    compare("Event Sentiment", expected_event, actual_event)
    compare("Event Relevance", expected_relevance, actual_relevance)
    compare("Entity Stance", expected_stance, actual_stance)

    if missing:
        print("\nMissing comment IDs:", missing)

    print("\nNote: This is agreement on a tiny manually labelled sample.")
    print("It is not a reliable estimate of real-world model accuracy.")


if __name__ == "__main__":
    main()

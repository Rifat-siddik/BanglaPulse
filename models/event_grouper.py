import argparse
import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = BASE_DIR / "logs" / "unique_articles.json"
OUTPUT_FILE = BASE_DIR / "logs" / "events.json"
SOCIAL_FILE = BASE_DIR / "logs" / "social_data.json"
ALIAS_FILE = BASE_DIR / "logs" / "event_id_aliases.json"

# Conservative matching: strong title similarity first, then cluster-level checks.
PAIR_THRESHOLD = 0.48
MAX_DATE_DIFFERENCE_DAYS = 3
CLUSTER_MIN_PAIR_SIMILARITY = 0.18
CLUSTER_AVERAGE_SIMILARITY = 0.36


def clean_text(value):
    value = (value or "").lower()
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()


def parse_date(value):
    if not value:
        return None

    value = str(value).strip()
    try:
        # RSS/Atom dates are commonly ISO-8601.
        normalized = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone(timedelta(hours=6)))
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        pass

    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone(timedelta(hours=6)))
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def article_date(article):
    for key in ("published", "published_at", "pubDate", "date", "updated"):
        dt = parse_date(article.get(key))
        if dt is not None:
            return dt
    return None


def article_source(article):
    return str(article.get("source") or article.get("source_name") or "Unknown").strip()


def article_identity(article):
    for key in ("article_id", "url", "link"):
        value = article.get(key)
        if value:
            return str(value).strip()
    title = clean_text(article.get("title", ""))
    date = str(article.get("published") or article.get("published_at") or "")
    return f"{article_source(article)}|{title}|{date}"


def load_json(path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def atomic_save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp_path, path)


def build_similarity_matrix(articles):
    titles = [clean_text(a.get("title", "")) for a in articles]

    # Character n-grams work reasonably across Bangla spelling variations;
    # word n-grams add stronger phrase-level evidence.
    char_vectorizer = TfidfVectorizer(
        analyzer="char",
        ngram_range=(2, 5),
        min_df=1,
        sublinear_tf=True,
    )
    char_matrix = char_vectorizer.fit_transform(titles)

    word_vectorizer = TfidfVectorizer(
        analyzer="word",
        token_pattern=r"(?u)\b\w+\b",
        ngram_range=(1, 2),
        min_df=1,
        sublinear_tf=True,
    )
    word_matrix = word_vectorizer.fit_transform(titles)

    char_sim = cosine_similarity(char_matrix)
    word_sim = cosine_similarity(word_matrix)

    # Character similarity gets more weight for Bangla spelling variation.
    return (0.75 * char_sim) + (0.25 * word_sim)


def group_events(articles):
    if not articles:
        return []

    dates = [article_date(a) for a in articles]
    titles = [clean_text(a.get("title", "")) for a in articles]

    # If all titles are empty, keep every article separate.
    if not any(titles):
        similarity = None
    else:
        try:
            similarity = build_similarity_matrix(articles)
        except ValueError:
            similarity = None

    parent = list(range(len(articles)))
    members = {i: {i} for i in range(len(articles))}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    edges = []
    if similarity is not None:
        for i in range(len(articles)):
            if dates[i] is None or not titles[i]:
                continue
            for j in range(i + 1, len(articles)):
                if dates[j] is None or not titles[j]:
                    continue
                if abs(dates[i] - dates[j]) > timedelta(days=MAX_DATE_DIFFERENCE_DAYS):
                    continue
                score = float(similarity[i, j])
                if score >= PAIR_THRESHOLD:
                    edges.append((score, i, j))

    # Process strongest article-to-article matches first.
    edges.sort(reverse=True)

    for _, left, right in edges:
        root_a = find(left)
        root_b = find(right)
        if root_a == root_b:
            continue

        group_a = members[root_a]
        group_b = members[root_b]

        combined = group_a | group_b

        # Reject clusters whose overall time span is too wide.
        known_dates = [dates[k] for k in combined if dates[k] is not None]
        if len(known_dates) != len(combined):
            continue
        if max(known_dates) - min(known_dates) > timedelta(days=MAX_DATE_DIFFERENCE_DAYS):
            continue

        # Avoid weak transitive chaining: compare every cross-cluster pair.
        cross_scores = [
            float(similarity[a, b])
            for a in group_a
            for b in group_b
        ]
        if not cross_scores:
            continue
        if min(cross_scores) < CLUSTER_MIN_PAIR_SIMILARITY:
            continue
        if sum(cross_scores) / len(cross_scores) < CLUSTER_AVERAGE_SIMILARITY:
            continue

        # Deterministic root choice.
        keep, drop = (root_a, root_b) if root_a < root_b else (root_b, root_a)
        parent[drop] = keep
        members[keep] = combined
        del members[drop]

    groups = sorted(members.values(), key=lambda g: min(g))
    events = []

    for group in groups:
        indices = sorted(group)
        event_articles = [articles[i] for i in indices]
        sources = sorted({article_source(a) for a in event_articles})

        if len(indices) == 1:
            event_type = "single_article"
        elif len(sources) > 1:
            event_type = "common_event"
        else:
            event_type = "same_source_cluster"

        # Choose the title most representative of the rest of the group.
        if similarity is not None and len(indices) > 1:
            representative = max(
                indices,
                key=lambda i: sum(float(similarity[i, j]) for j in indices if j != i),
            )
        else:
            representative = indices[0]

        events.append({
            "event_id": None,
            "event_type": event_type,
            "main_title": articles[representative].get("title", ""),
            "article_count": len(event_articles),
            "source_count": len(sources),
            "sources": sources,
            "articles": event_articles,
        })

    return events


def event_article_keys(event):
    return {
        article_identity(article)
        for article in event.get("articles", [])
        if article_identity(article)
    }


def assign_stable_event_ids(events, previous_events):
    """Keep old IDs for the best article-overlap match; report merged IDs as aliases."""
    candidates = []
    old_key_sets = [event_article_keys(e) for e in previous_events]
    new_key_sets = [event_article_keys(e) for e in events]

    for new_i, new_keys in enumerate(new_key_sets):
        for old_i, old_keys in enumerate(old_key_sets):
            overlap = len(new_keys & old_keys)
            if overlap:
                ratio = overlap / max(1, len(new_keys | old_keys))
                candidates.append((overlap, ratio, new_i, old_i))

    candidates.sort(reverse=True)
    assigned_new = set()
    assigned_old = set()

    for overlap, ratio, new_i, old_i in candidates:
        if new_i in assigned_new or old_i in assigned_old:
            continue
        old_id = previous_events[old_i].get("event_id")
        if old_id is None:
            continue
        events[new_i]["event_id"] = old_id
        assigned_new.add(new_i)
        assigned_old.add(old_i)

    used_ids = {str(e["event_id"]) for e in events if e.get("event_id") is not None}

    # Generate stable IDs for groups with no prior article overlap.
    for i, event in enumerate(events):
        if event.get("event_id") is not None:
            continue
        keys = sorted(new_key_sets[i])
        identity = "|".join(keys) if keys else clean_text(event.get("main_title", ""))
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
        candidate = "evt_" + digest
        suffix = 1
        while candidate in used_ids:
            candidate = f"evt_{digest}_{suffix}"
            suffix += 1
        event["event_id"] = candidate
        used_ids.add(candidate)

    # If multiple old events now belong to one new cluster, point the losing
    # old IDs to the retained canonical ID. Splits do not create aliases.
    aliases = {}
    for old_i, old_event in enumerate(previous_events):
        if old_i in assigned_old:
            continue
        old_keys = old_key_sets[old_i]
        if not old_keys:
            continue

        overlaps = [
            (len(old_keys & keys), new_i)
            for new_i, keys in enumerate(new_key_sets)
        ]
        best_overlap, best_new = max(overlaps, default=(0, -1))
        if best_overlap <= 0 or best_new < 0:
            continue
        if best_new not in assigned_new:
            continue

        old_id = old_event.get("event_id")
        canonical_id = events[best_new].get("event_id")
        if old_id is not None and canonical_id is not None and str(old_id) != str(canonical_id):
            aliases[str(old_id)] = str(canonical_id)

    return events, aliases


def resolve_alias(event_id, aliases):
    current = str(event_id)
    seen = set()
    while current in aliases and current not in seen:
        seen.add(current)
        current = str(aliases[current])
    return current


def merge_video_lists(video_lists):
    merged = {}
    for videos in video_lists:
        for video in videos or []:
            video_id = video.get("video_id")
            if not video_id:
                continue
            if video_id not in merged:
                merged[video_id] = {
                    **video,
                    "comments": [],
                }
            saved = merged[video_id]
            if not saved.get("title") and video.get("title"):
                saved["title"] = video["title"]
            known_comments = {
                c.get("comment_id")
                for c in saved.get("comments", [])
                if c.get("comment_id")
            }
            for comment in video.get("comments", []) or []:
                cid = comment.get("comment_id")
                if cid and cid not in known_comments:
                    saved["comments"].append(comment)
                    known_comments.add(cid)
    return list(merged.values())


def migrate_social_data(aliases, existing_aliases):
    if not SOCIAL_FILE.exists():
        return 0

    all_aliases = dict(existing_aliases)
    all_aliases.update(aliases)
    # Compress alias chains to their final canonical target.
    all_aliases = {
        old: resolve_alias(target, all_aliases)
        for old, target in all_aliases.items()
        if str(old) != resolve_alias(target, all_aliases)
    }

    data = load_json(SOCIAL_FILE, [])
    if not isinstance(data, list):
        raise ValueError("social_data.json format is not a list; refusing to modify it.")

    grouped = {}
    for item in data:
        old_id = item.get("event_id")
        if old_id is None:
            continue
        canonical = resolve_alias(old_id, all_aliases)
        if canonical not in grouped:
            grouped[canonical] = {
                **item,
                "event_id": canonical,
                "videos": [],
            }
        grouped[canonical]["videos"].append(item.get("videos", []))
        if item.get("collected_at", "") > grouped[canonical].get("collected_at", ""):
            grouped[canonical]["collected_at"] = item.get("collected_at", "")
        if item.get("event_title"):
            grouped[canonical]["event_title"] = item["event_title"]

    migrated = []
    for canonical, item in grouped.items():
        item["videos"] = merge_video_lists(item.pop("videos", []))
        migrated.append(item)

    atomic_save_json(SOCIAL_FILE, migrated)
    return len(data) - len(migrated)


def backup_files():
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = BASE_DIR / "logs" / "backups" / f"event_grouper_{stamp}"
    files = [OUTPUT_FILE, SOCIAL_FILE, ALIAS_FILE]
    existing = [p for p in files if p.exists()]
    if not existing:
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    for path in existing:
        shutil.copy2(path, backup_dir / path.name)
    return backup_dir


def main():
    parser = argparse.ArgumentParser(description="Group BanglaPulse news articles into events.")
    parser.add_argument("--dry-run", action="store_true", help="Preview grouping without changing files.")
    args = parser.parse_args()

    articles = load_json(INPUT_FILE, [])
    if not isinstance(articles, list):
        raise ValueError("unique_articles.json format is not a list.")
    previous_events = load_json(OUTPUT_FILE, [])
    if not isinstance(previous_events, list):
        raise ValueError("events.json format is not a list.")

    print("Articles:", len(articles))
    print("Pair threshold:", PAIR_THRESHOLD)
    print("Maximum date gap:", MAX_DATE_DIFFERENCE_DAYS, "days")
    print("Building event groups...")

    events = group_events(articles)
    events, new_aliases = assign_stable_event_ids(events, previous_events)

    common = sum(e["event_type"] == "common_event" for e in events)
    same_source = sum(e["event_type"] == "same_source_cluster" for e in events)
    single = sum(e["event_type"] == "single_article" for e in events)

    print("\n========== GROUPING SUMMARY ==========")
    print("Total events:", len(events))
    print("Common events:", common)
    print("Same-source clusters:", same_source)
    print("Single articles:", single)
    print("Articles accounted for:", sum(e["article_count"] for e in events))
    print("Old event IDs redirected:", len(new_aliases))

    print("\nLargest common events:")
    largest = sorted(
        (e for e in events if e["event_type"] == "common_event"),
        key=lambda e: e["article_count"],
        reverse=True,
    )[:10]
    for event in largest:
        print(
            f'- ID {event["event_id"]} | {event["article_count"]} articles | '
            f'{event["source_count"]} sources | {event["main_title"][:110]}'
        )

    if args.dry_run:
        print("\nDRY RUN: no files changed.")
        return

    backup_dir = backup_files()
    if backup_dir:
        print("\nBackup created:", backup_dir.relative_to(BASE_DIR))

    existing_aliases = load_json(ALIAS_FILE, {})
    if not isinstance(existing_aliases, dict):
        raise ValueError("event_id_aliases.json format is invalid; refusing to overwrite it.")

    migrated_records = migrate_social_data(new_aliases, existing_aliases)

    all_aliases = dict(existing_aliases)
    all_aliases.update(new_aliases)
    all_aliases = {
        old: resolve_alias(target, all_aliases)
        for old, target in all_aliases.items()
        if str(old) != resolve_alias(target, all_aliases)
    }

    atomic_save_json(OUTPUT_FILE, events)
    atomic_save_json(ALIAS_FILE, all_aliases)

    print("\nSaved:", OUTPUT_FILE.relative_to(BASE_DIR))
    print("Saved:", ALIAS_FILE.relative_to(BASE_DIR))
    print("Merged/migrated social event records:", migrated_records)
    print("Event grouping update completed.")


if __name__ == "__main__":
    main()

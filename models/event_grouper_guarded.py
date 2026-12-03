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

# High precision is more important than maximizing the number of grouped articles.
PAIR_THRESHOLD = 0.50
MAX_DATE_DIFFERENCE_DAYS = 3
CLUSTER_MIN_PAIR_SIMILARITY = 0.34
CLUSTER_AVERAGE_SIMILARITY = 0.43

STOPWORDS = {
    "এ", "এই", "ও", "সহ", "নিয়ে", "নিয়ে", "দিকে", "মধ্যে", "জন্য", "করে",
    "করেছে", "করেন", "করল", "হয়", "হয়", "হলো", "হয়েছে", "হয়েছে", "হবে",
    "ছিল", "থেকে", "পর", "আগে", "আজ", "গত", "নতুন", "আরও", "আবার",
    "এক", "দুই", "তিন", "চার", "পাঁচ", "জন", "জনের", "টি", "একটি",
    "সাবেক", "নেতা", "নেতাকর্মী", "কর্মী", "কর্মকর্তা", "ব্যক্তি",
    "গ্রেপ্তার", "গ্রেফতার", "আটক", "হেফাজতে", "রিমান্ড",
    "টাকা", "কোটি", "লাখ", "হাজার", "জনকে", "বলেন", "জানালেন",
    "দাবি", "নির্দেশ", "উদ্যোগ", "সংবাদ", "খবর", "দণ্ড", "কারাদণ্ড",
    "সাজা", "অভিযোগ", "দেশ", "দেশের", "এলাকায়", "এলাকায়",
    "নিষিদ্ধ", "ছাত্রলীগ", "আওয়ামী", "আওয়ামী", "লীগ", "শ্রমিক",
    "হয়েছে", "হয়েছে", "করার", "করা", "নিয়ে", "নিয়ে", "তার",
    "তাঁর", "যে", "যা", "একই", "আর", "থাকা", "থেকে",
}

LOCATION_NAMES = (
    "গোপালগঞ্জ", "শরীয়তপুর", "শরিয়তপুর", "মাদারীপুর", "বরিশাল",
    "জামালপুর", "কক্সবাজার", "ফরিদপুর", "যশোর", "নাটোর", "কিশোরগঞ্জ",
    "পঞ্চগড়", "পঞ্চগড়", "কুমিল্লা", "ঢাকা", "চট্টগ্রাম", "রাজশাহী",
    "খুলনা", "সিলেট", "রংপুর", "ময়মনসিংহ", "ময়মনসিংহ", "নোয়াখালী",
    "নোয়াখালী", "ফেনী", "লক্ষ্মীপুর", "চাঁদপুর", "ব্রাহ্মণবাড়িয়া",
    "ব্রাহ্মণবাড়িয়া", "কেরানীগঞ্জ", "আলাস্কা", "যুক্তরাষ্ট্র",
    "পাকিস্তান", "জর্ডান", "ভারত", "চীন",
)
LOCATION_ALIASES = {
    "রাজধানী": "ঢাকা", "ঢাকাসহ": "ঢাকা",
    "যুক্তরাষ্ট্রে": "যুক্তরাষ্ট্র", "যুক্তরাষ্ট্রের": "যুক্তরাষ্ট্র",
    "আলাস্কা": "যুক্তরাষ্ট্র",
}

ACTION_PATTERNS = {
    "deployment": ("মোতায়েন", "মোতায়েন", "প্লাটুন", "বিজিবি"),
    "arrest": ("গ্রেপ্তার", "গ্রেফতার", "আটক", "হেফাজতে", "রিমান্ড"),
    "fire": ("আগুন", "অগ্নিকাণ্ড", "পুড়ে", "পুড়ে", "দগ্ধ"),
    "attack": ("হামলা", "আক্রমণ", "ভাঙচুর", "ককটেল", "বোমা", "গুলি"),
    "blockade": ("অবরোধ", "বিক্ষোভ", "মিছিল"),
    "court": ("কারাদণ্ড", "দণ্ড", "রায়", "রায়", "সাজা"),
    "earthquake": ("ভূমিকম্প", "সুনামি"),
    "sports": ("গোল", "হ্যাটট্রিক", "ফাইনাল", "জয়", "জয়", "ম্যাচ"),
}

# These are mutually distinct story subjects. They prevent generic words like
# "money", "former DC" or "sentenced" from joining unrelated corruption cases.
TOPIC_TERMS = {
    "power_plant": ("বিদ্যুৎকেন্দ্র", "বিদ্যুৎ কেন্দ্র", "বিদ্যুৎকেন্দ্রের"),
    "land_acquisition": ("জমি অধিগ্রহণ", "অধিগ্রহণের জমি", "জমি অধিগ্রহণের"),
    "shrimp_pond": ("চিংড়িঘের", "চিংড়িঘের", "চিংড়ি ঘের", "চিংড়ি ঘের"),
    "train_fire": ("যমুনা এক্সপ্রেস", "ট্রেনের বগি", "ট্রেনে আগুন"),
    "cid_cocktail": ("সিআইডি", "ককটেল নিক্ষেপ", "কার্যালয়ে ককটেল", "কার্যালয়ে ককটেল"),
    "solar_power": ("সৌরবিদ্যুৎ", "সৌর বিদ্যুৎ", "সোলার", "৫০০০ মেগাওয়াট", "৫০০০ মেগাওয়াট"),
}
TOPIC_CONFLICTS = {
    frozenset(("power_plant", "land_acquisition")),
    frozenset(("power_plant", "shrimp_pond")),
}

GENERIC_ARREST_TERMS = {
    "নিষিদ্ধ", "ছাত্রলীগ", "আওয়ামী", "আওয়ামী", "লীগ", "শ্রমিক",
    "গ্রেপ্তার", "গ্রেফতার", "আটক", "নেতা", "কর্মী", "সাবেক",
}


def clean_text(value):
    value = (value or "").lower()
    value = re.sub(r"[^\w\s\u0980-\u09FF]", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()


def headline_tokens(title):
    return set(clean_text(title).split())


def distinctive_tokens(title):
    generic_stems = (
        "নিষিদ্ধ", "ছাত্রলীগ", "আওয়ামী", "আওয়ামী", "শ্রমিক", "লীগ",
        "নেতা", "নেতাকর্মী", "গ্রেপ্তার", "গ্রেফতার", "আটক", "সাবেক",
    )
    return {
        t for t in headline_tokens(title)
        if len(t) >= 2 and t not in STOPWORDS
        and not any(t.startswith(stem) for stem in generic_stems)
    }


def extract_locations(title):
    text = clean_text(title)
    found = set()
    for name in LOCATION_NAMES:
        if clean_text(name) in text:
            found.add(LOCATION_ALIASES.get(name, name))
    for alias, canonical in LOCATION_ALIASES.items():
        if clean_text(alias) in text:
            found.add(canonical)
    return found


def extract_actions(title):
    text = clean_text(title)
    return {
        action for action, terms in ACTION_PATTERNS.items()
        if any(clean_text(term) in text for term in terms)
    }


def extract_topics(title):
    text = clean_text(title)
    return {
        topic for topic, terms in TOPIC_TERMS.items()
        if any(clean_text(term) in text for term in terms)
    }


def is_generic_arrest_headline(title):
    tokens = headline_tokens(title)
    if not tokens:
        return True
    # A generic political-arrest headline with no place, person or incident anchor
    # must not act as a bridge between unrelated local arrests.
    has_arrest = any(x in tokens for x in ("গ্রেপ্তার", "গ্রেফতার", "আটক"))
    meaningful = tokens - STOPWORDS - GENERIC_ARREST_TERMS
    return has_arrest and not extract_locations(title) and len(meaningful) <= 2


def pair_is_compatible(a, b):
    ta, tb = a.get("title", ""), b.get("title", "")
    actions_a, actions_b = extract_actions(ta), extract_actions(tb)
    locations_a, locations_b = extract_locations(ta), extract_locations(tb)
    topics_a, topics_b = extract_topics(ta), extract_topics(tb)

    # Explicitly conflicting story subjects are a hard rejection.
    for x in topics_a:
        for y in topics_b:
            if x != y and frozenset((x, y)) in TOPIC_CONFLICTS:
                return False

    # Different primary action types are normally different events.
    # deployment is an exception because headlines may describe the same rollout
    # with different secondary wording.
    if actions_a and actions_b and actions_a.isdisjoint(actions_b):
        if "deployment" not in actions_a | actions_b:
            return False

    # Conflicting explicit locations reject local-event matches.
    if locations_a and locations_b and locations_a.isdisjoint(locations_b):
        if "deployment" not in actions_a | actions_b:
            return False

    # A generic arrest headline cannot bridge into a specific incident.
    if is_generic_arrest_headline(ta) or is_generic_arrest_headline(tb):
        shared_locations = locations_a & locations_b
        shared_anchors = distinctive_tokens(ta) & distinctive_tokens(tb)
        if not shared_locations and len(shared_anchors) < 3:
            return False

    anchors_a, anchors_b = distinctive_tokens(ta), distinctive_tokens(tb)
    if not (anchors_a & anchors_b):
        return False

    # For local arrests, require a real shared anchor beyond the generic arrest
    # vocabulary; same political organization alone is not enough.
    if "arrest" in actions_a | actions_b:
        shared = anchors_a & anchors_b
        useful = shared - {"ছাত্রলীগ", "আওয়ামী", "আওয়ামী", "শ্রমিক", "লীগ"}
        if not useful and not (locations_a & locations_b):
            return False

    return True


def parse_date(value):
    if not value:
        return None
    value = str(value).strip()
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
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
        result = parse_date(article.get(key))
        if result is not None:
            return result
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
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def build_similarity_matrix(articles):
    titles = [clean_text(a.get("title", "")) for a in articles]
    char = TfidfVectorizer(
        analyzer="char", ngram_range=(2, 5), min_df=1, sublinear_tf=True
    ).fit_transform(titles)
    word = TfidfVectorizer(
        analyzer="word", token_pattern=r"(?u)\S+",
        ngram_range=(1, 2), min_df=1, sublinear_tf=True
    ).fit_transform(titles)
    return 0.75 * cosine_similarity(char) + 0.25 * cosine_similarity(word)


def group_events(articles):
    if not articles:
        return []
    dates = [article_date(a) for a in articles]
    titles = [clean_text(a.get("title", "")) for a in articles]
    try:
        similarity = build_similarity_matrix(articles) if any(titles) else None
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
                if not pair_is_compatible(articles[i], articles[j]):
                    continue
                score = float(similarity[i, j])
                if score >= PAIR_THRESHOLD:
                    edges.append((score, i, j))
    edges.sort(reverse=True)

    for _, left, right in edges:
        ra, rb = find(left), find(right)
        if ra == rb:
            continue
        ga, gb = members[ra], members[rb]
        combined = ga | gb
        known_dates = [dates[k] for k in combined if dates[k] is not None]
        if len(known_dates) != len(combined):
            continue
        if max(known_dates) - min(known_dates) > timedelta(days=MAX_DATE_DIFFERENCE_DAYS):
            continue

        cross = [(x, y) for x in ga for y in gb]
        # Complete-link compatibility: every cross-cluster pair must be plausible.
        if any(not pair_is_compatible(articles[x], articles[y]) for x, y in cross):
            continue
        scores = [float(similarity[x, y]) for x, y in cross]
        if not scores or min(scores) < CLUSTER_MIN_PAIR_SIMILARITY:
            continue
        if sum(scores) / len(scores) < CLUSTER_AVERAGE_SIMILARITY:
            continue

        keep, drop = (ra, rb) if ra < rb else (rb, ra)
        parent[drop] = keep
        members[keep] = combined
        del members[drop]

    groups = sorted(members.values(), key=lambda g: min(g))
    events = []
    for group in groups:
        idx = sorted(group)
        rows = [articles[i] for i in idx]
        sources = sorted({article_source(x) for x in rows})
        if len(idx) == 1:
            kind = "single_article"
        elif len(sources) > 1:
            kind = "common_event"
        else:
            kind = "same_source_cluster"

        if similarity is not None and len(idx) > 1:
            representative = max(
                idx, key=lambda i: sum(float(similarity[i, j]) for j in idx if j != i)
            )
        else:
            representative = idx[0]

        events.append({
            "event_id": None,
            "event_type": kind,
            "main_title": articles[representative].get("title", ""),
            "article_count": len(rows),
            "source_count": len(sources),
            "sources": sources,
            "articles": rows,
        })
    return events


def event_article_keys(event):
    return {article_identity(a) for a in event.get("articles", []) if article_identity(a)}


def assign_stable_event_ids(events, previous_events):
    new_sets = [event_article_keys(e) for e in events]
    old_sets = [event_article_keys(e) for e in previous_events]
    candidates = []
    for ni, ns in enumerate(new_sets):
        for oi, old in enumerate(old_sets):
            overlap = len(ns & old)
            if overlap:
                candidates.append((overlap, overlap / max(1, len(ns | old)), ni, oi))
    candidates.sort(reverse=True)

    used_new, used_old = set(), set()
    for _, _, ni, oi in candidates:
        if ni in used_new or oi in used_old:
            continue
        old_id = previous_events[oi].get("event_id")
        if old_id is not None:
            events[ni]["event_id"] = old_id
            used_new.add(ni)
            used_old.add(oi)

    used_ids = {str(e["event_id"]) for e in events if e.get("event_id") is not None}
    for i, event in enumerate(events):
        if event.get("event_id") is None:
            identity = "|".join(sorted(new_sets[i])) or clean_text(event.get("main_title", ""))
            digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
            candidate, suffix = "evt_" + digest, 1
            while candidate in used_ids:
                candidate = f"evt_{digest}_{suffix}"
                suffix += 1
            event["event_id"] = candidate
            used_ids.add(candidate)

    aliases = {}
    for oi, old_event in enumerate(previous_events):
        if oi in used_old:
            continue
        old_id = old_event.get("event_id")
        if old_id is None or not old_sets[oi]:
            continue
        overlaps = [(len(old_sets[oi] & ns), ni) for ni, ns in enumerate(new_sets)]
        amount, ni = max(overlaps, default=(0, -1))
        if amount and ni in used_new:
            canonical = events[ni].get("event_id")
            if str(old_id) != str(canonical):
                aliases[str(old_id)] = str(canonical)
    return events, aliases


def resolve_alias(event_id, aliases):
    current, seen = str(event_id), set()
    while current in aliases and current not in seen:
        seen.add(current)
        current = str(aliases[current])
    return current


def merge_video_lists(lists):
    merged = {}
    for videos in lists:
        for video in videos or []:
            vid = video.get("video_id")
            if not vid:
                continue
            if vid not in merged:
                merged[vid] = {**video, "comments": []}
            saved = merged[vid]
            known = {c.get("comment_id") for c in saved["comments"] if c.get("comment_id")}
            for comment in video.get("comments", []) or []:
                cid = comment.get("comment_id")
                if cid and cid not in known:
                    saved["comments"].append(comment)
                    known.add(cid)
    return list(merged.values())


def migrate_social_data(aliases, old_aliases):
    if not SOCIAL_FILE.exists():
        return 0
    all_aliases = dict(old_aliases)
    all_aliases.update(aliases)
    all_aliases = {
        old: resolve_alias(target, all_aliases)
        for old, target in all_aliases.items()
        if str(old) != resolve_alias(target, all_aliases)
    }
    data = load_json(SOCIAL_FILE, [])
    if not isinstance(data, list):
        raise ValueError("social_data.json is not a list; refusing migration.")

    grouped = {}
    for item in data:
        old_id = item.get("event_id")
        if old_id is None:
            continue
        canonical = resolve_alias(old_id, all_aliases)
        if canonical not in grouped:
            grouped[canonical] = {**item, "event_id": canonical, "videos": []}
        grouped[canonical]["videos"].append(item.get("videos", []))
        if item.get("collected_at", "") > grouped[canonical].get("collected_at", ""):
            grouped[canonical]["collected_at"] = item.get("collected_at", "")
        if item.get("event_title"):
            grouped[canonical]["event_title"] = item["event_title"]

    migrated = []
    for item in grouped.values():
        item["videos"] = merge_video_lists(item.pop("videos", []))
        migrated.append(item)
    atomic_save_json(SOCIAL_FILE, migrated)
    return len(data) - len(migrated)


def backup_files():
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = BASE_DIR / "logs" / "backups" / f"event_grouper_{stamp}"
    existing = [p for p in (OUTPUT_FILE, SOCIAL_FILE, ALIAS_FILE) if p.exists()]
    if not existing:
        return None
    folder.mkdir(parents=True, exist_ok=True)
    for path in existing:
        shutil.copy2(path, folder / path.name)
    return folder


def main():
    parser = argparse.ArgumentParser(description="High-precision BanglaPulse event grouper")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--audit", action="store_true", help="Print all multi-source clusters with article titles.")
    args = parser.parse_args()

    articles = load_json(INPUT_FILE, [])
    if not isinstance(articles, list):
        raise ValueError("unique_articles.json must contain a JSON list.")
    previous = load_json(OUTPUT_FILE, [])
    if not isinstance(previous, list):
        raise ValueError("events.json must contain a JSON list.")

    print("Articles:", len(articles))
    print("Pair threshold:", PAIR_THRESHOLD)
    print("Cluster minimum pair similarity:", CLUSTER_MIN_PAIR_SIMILARITY)
    print("Maximum date gap:", MAX_DATE_DIFFERENCE_DAYS, "days")
    print("Building groups...")
    events = group_events(articles)
    events, aliases = assign_stable_event_ids(events, previous)

    common = sum(e["event_type"] == "common_event" for e in events)
    same = sum(e["event_type"] == "same_source_cluster" for e in events)
    single = sum(e["event_type"] == "single_article" for e in events)
    accounted = sum(e["article_count"] for e in events)

    print("\n========== GROUPING SUMMARY ==========")
    print("Total events:", len(events))
    print("Common events:", common)
    print("Same-source clusters:", same)
    print("Single articles:", single)
    print("Articles accounted for:", accounted)
    print("Old event IDs redirected:", len(aliases))
    print("\nLargest common events:")
    for event in sorted(
        (e for e in events if e["event_type"] == "common_event"),
        key=lambda e: e["article_count"], reverse=True
    )[:12]:
        print(
            f'- {event["event_id"]} | {event["article_count"]} articles | '
            f'{event["source_count"]} sources | {event["main_title"][:110]}'
        )

    if args.audit:
        print("\n========== MULTI-SOURCE EVENT AUDIT ==========")
        for event in events:
            if event["event_type"] != "common_event":
                continue
            if event["article_count"] < 2:
                continue
            print(f"\n[{event['event_id']}] {event['main_title']}")
            for article in event["articles"]:
                print(f"  - {article_source(article)} | {article.get('title', '')}")

    if args.dry_run:
        print("\nDRY RUN: no files changed.")
        return

    # Never migrate social data automatically during a grouping update. A false
    # merge could irreversibly combine records. Save the new groups and aliases
    # only after making backups; social migration is a separate deliberate step.
    backup = backup_files()
    if backup:
        print("\nBackup created:", backup.relative_to(BASE_DIR))
    atomic_save_json(OUTPUT_FILE, events)
    old_aliases = load_json(ALIAS_FILE, {})
    if not isinstance(old_aliases, dict):
        raise ValueError("event_id_aliases.json must be a JSON object.")
    combined = dict(old_aliases)
    combined.update(aliases)
    combined = {
        old: resolve_alias(target, combined)
        for old, target in combined.items()
        if str(old) != resolve_alias(target, combined)
    }
    atomic_save_json(ALIAS_FILE, combined)
    print("\nSaved:", OUTPUT_FILE.relative_to(BASE_DIR))
    print("Saved:", ALIAS_FILE.relative_to(BASE_DIR))
    print("social_data.json was NOT modified.")


if __name__ == "__main__":
    main()

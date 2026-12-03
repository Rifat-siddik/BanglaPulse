import os
import json
import requests

from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv

from video_relevance_filter import check_relevance


# ==================================================
# 1. PROJECT CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

API_KEY = os.getenv("YOUTUBE_API_KEY")

EVENTS_FILE = BASE_DIR / "logs" / "events.json"
OUTPUT_FILE = BASE_DIR / "logs" / "social_data.json"

BASE_URL = "https://www.googleapis.com/youtube/v3"

MAX_EVENTS_PER_RUN = 30

MAX_VIDEOS = 5

# Maximum 100 comments per page.
# 10 pages = maximum 1000 comments per video per run.
MAX_COMMENT_PAGES = 10

REQUEST_TIMEOUT = 30


# ==================================================
# 2. YOUTUBE API REQUEST
# ==================================================

def api_request(endpoint, params):

    if not API_KEY:
        raise RuntimeError("YouTube API key not found.")

    request_params = {
        **params,
        "key": API_KEY
    }

    try:

        response = requests.get(
            f"{BASE_URL}/{endpoint}",
            params=request_params,
            timeout=REQUEST_TIMEOUT
        )

        if response.status_code != 200:

            try:
                error = response.json().get(
                    "error", {}
                ).get(
                    "message", "Unknown API error"
                )

            except ValueError:
                error = "Invalid API response"

            raise RuntimeError(
                f"YouTube API Error {response.status_code}: {error}"
            )

        return response.json()

    except requests.RequestException as error:

        raise RuntimeError(
            f"Network error: {error}"
        ) from error


# ==================================================
# 3. LOAD EVENTS
# ==================================================

def load_events():

    if not EVENTS_FILE.exists():
        raise FileNotFoundError(
            f"Events file not found: {EVENTS_FILE}"
        )

    with open(EVENTS_FILE, encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError("Invalid events.json format.")

    return data


def find_event(event_id):

    for event in load_events():

        if str(event.get("event_id")) == str(event_id):
            return event

    return None


# ==================================================
# 4. YOUTUBE VIDEO SEARCH
# ==================================================

def search_videos(event_title):

    data = api_request(
        "search",
        {
            "part": "snippet",
            "q": event_title,
            "type": "video",
            "regionCode": "BD",
            "relevanceLanguage": "bn",
            "maxResults": MAX_VIDEOS,
            "order": "relevance"
        }
    )

    return data.get("items", [])


# ==================================================
# 5. VIDEO RELEVANCE FILTER
# ==================================================

def filter_relevant_videos(event_title, videos):

    unique_videos = {}

    seen_video_ids = set()

    duplicate_count = 0
    rejected_count = 0

    for video in videos:

        video_id = video.get(
            "id", {}
        ).get("videoId")

        if not video_id:
            continue

        # Same YouTube video must appear only once.
        if video_id in seen_video_ids:

            duplicate_count += 1
            continue

        seen_video_ids.add(video_id)

        snippet = video.get("snippet", {})

        video_title = snippet.get("title", "")

        relevant, score, matched = check_relevance(
            event_title,
            video_title
        )

        if relevant:

            unique_videos[video_id] = {
                "video_id": video_id,
                "title": video_title,
                "channel": snippet.get("channelTitle", ""),
                "published_at": snippet.get("publishedAt", "")
            }

            print("\n[ACCEPTED]", video_title)
            print("Matched words:", matched)
            print("Relevance score:", score)

        else:

            rejected_count += 1

            print("\n[REJECTED]", video_title)

    print("\n========== VIDEO FILTER SUMMARY ==========")

    print("Search results:", len(videos))
    print("Relevant unique videos:", len(unique_videos))
    print("Rejected videos:", rejected_count)
    print("Duplicate videos:", duplicate_count)

    return list(unique_videos.values())


# ==================================================
# 6. COMMENT COLLECTION WITH PAGINATION
# ==================================================

def collect_comments(video_id, known_comment_ids=None):

    if known_comment_ids is None:
        known_comment_ids = set()

    known_comment_ids = set(known_comment_ids)

    new_comments = []

    page_token = None

    page_number = 0

    found_existing = False

    while page_number < MAX_COMMENT_PAGES:

        params = {
            "part": "snippet",
            "videoId": video_id,
            "maxResults": 100,
            "order": "time",
            "textFormat": "plainText"
        }

        if page_token:
            params["pageToken"] = page_token

        data = api_request(
            "commentThreads",
            params
        )

        page_number += 1

        items = data.get("items", [])

        print(
            f"  Page {page_number}: {len(items)} comment threads"
        )

        for item in items:

            comment = item["snippet"]["topLevelComment"]

            snippet = comment["snippet"]

            comment_id = comment["id"]

            # Stop when we reach a previously collected comment.
            if comment_id in known_comment_ids:

                found_existing = True
                break

            new_comments.append({
                "comment_id": comment_id,
                "text": snippet.get("textDisplay", ""),
                "published_at": snippet.get("publishedAt", ""),
                "like_count": snippet.get("likeCount", 0)
            })

            # Prevent duplicates within this collection run.
            known_comment_ids.add(comment_id)

        if found_existing:

            print(
                "  Existing comment found. "
                "Incremental collection stopped."
            )

            break

        page_token = data.get("nextPageToken")

        if not page_token:
            print("  No more comment pages.")
            break

    else:

        print(
            f"  Maximum page limit reached: {MAX_COMMENT_PAGES}"
        )

    print("  New comments collected:", len(new_comments))

    return new_comments


# ==================================================
# 7. LOAD EXISTING SOCIAL DATA
# ==================================================

def load_existing_data():

    if not OUTPUT_FILE.exists():
        return []

    with open(OUTPUT_FILE, encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError("Invalid social_data.json format.")

    return data


# ==================================================
# 8. NORMALIZE EXISTING VIDEO DATA
# ==================================================

def normalize_existing_videos(existing_event):

    existing_videos = {}

    if not existing_event:
        return existing_videos

    for video in existing_event.get("videos", []):

        video_id = video.get("video_id")

        if not video_id:
            continue

        # Preserve all previously collected videos.
        if video_id not in existing_videos:

            existing_videos[video_id] = {
                "video_id": video_id,
                "title": video.get("title", ""),
                "channel": video.get("channel", ""),
                "published_at": video.get("published_at", ""),
                "comments": []
            }

        saved_video = existing_videos[video_id]

        # Preserve old comments without duplicate IDs.
        known_ids = {
            comment["comment_id"]
            for comment in saved_video["comments"]
        }

        for comment in video.get("comments", []):

            comment_id = comment.get("comment_id")

            if not comment_id:
                continue

            if comment_id not in known_ids:

                saved_video["comments"].append(comment)

                known_ids.add(comment_id)

    return existing_videos


# ==================================================
# 9. SAFE JSON SAVE
# ==================================================

def save_social_data(all_data):

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_file = OUTPUT_FILE.with_suffix(".tmp")

    with open(temp_file, "w", encoding="utf-8") as file:

        json.dump(
            all_data,
            file,
            ensure_ascii=False,
            indent=4
        )

        file.flush()
        os.fsync(file.fileno())

    # Replace old file after successful write.
    os.replace(temp_file, OUTPUT_FILE)


# ==================================================
# 10. MERGE EVENT AND COLLECT COMMENTS
# ==================================================

def merge_event_data(event_id, event_title, new_videos, search_completed=False):

    all_data = load_existing_data()

    existing_event = next(
        (
            item
            for item in all_data
            if str(item.get("event_id")) == str(event_id)
        ),
        None
    )

    # Preserve previously collected videos and comments.
    existing_videos = normalize_existing_videos(
        existing_event
    )

    # Add newly discovered videos.
    for new_video in new_videos:

        video_id = new_video["video_id"]

        if video_id not in existing_videos:

            existing_videos[video_id] = {
                **new_video,
                "comments": []
            }

        else:

            # Update metadata without deleting old comments.
            saved_video = existing_videos[video_id]

            saved_video["title"] = new_video["title"]
            saved_video["channel"] = new_video["channel"]
            saved_video["published_at"] = new_video["published_at"]

    new_comment_count = 0

    # Collect new comments from every stored video.
    for video in existing_videos.values():

        video_id = video["video_id"]

        saved_video = existing_videos[video_id]

        print("\n" + "=" * 60)

        print("Collecting comments from:", video["title"])

        # Deduplicate only within this video.
        known_ids = {
            comment["comment_id"]
            for comment in saved_video["comments"]
        }

        try:

            comments = collect_comments(
                video_id,
                known_ids
            )

            for comment in comments:

                comment_id = comment["comment_id"]

                if comment_id not in known_ids:

                    saved_video["comments"].append(comment)

                    known_ids.add(comment_id)

                    new_comment_count += 1

            print(
                "Total stored comments for this video:",
                len(saved_video["comments"])
            )

        except RuntimeError as error:

            print("Comment collection skipped:", error)

            continue

    # Prepare updated event.
    updated_event = {
        "event_id": str(event_id),
        "event_title": event_title,
        "video_search_completed": bool(
            search_completed or
            (existing_event or {}).get("video_search_completed", False)
        ),
        "collected_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "videos": list(existing_videos.values())
    }

    # Preserve every other event.
    all_data = [
        item
        for item in all_data
        if str(item.get("event_id")) != str(event_id)
    ]

    all_data.append(updated_event)

    save_social_data(all_data)

    return updated_event, new_comment_count


# ==================================================
# 11. MAIN
# ==================================================

def main():

    if not API_KEY:
        print("ERROR: YouTube API Key not found!")
        return

    try:
        events = load_events()
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print("Event loading failed:", error)
        return

    common_events = [
        event for event in events
        if event.get("event_type") == "common_event"
    ]

    common_events = common_events[:MAX_EVENTS_PER_RUN]

    print("Common events selected:", len(common_events))

    total_new_comments = 0
    search_failed = False

    for index, event in enumerate(common_events, 1):

        event_id = str(event["event_id"])
        event_title = event["main_title"]

        print("\\n" + "=" * 60)
        print(f"EVENT {index}/{len(common_events)} | ID: {event_id}")
        print(event_title)

        existing_data = load_existing_data()

        existing_event = next(
            (
                item for item in existing_data
                if str(item.get("event_id")) == event_id
            ),
            None
        )

        search_completed = bool(
            existing_event and
            existing_event.get("video_search_completed", False)
        )

        relevant_videos = []

        if search_completed:
            print("Video search already completed. Skipping search.")

        else:
            print("Searching YouTube...")

            try:
                search_results = search_videos(event_title)

                relevant_videos = filter_relevant_videos(
                    event_title,
                    search_results
                )

                search_completed = True

                print("Relevant videos:", len(relevant_videos))

            except RuntimeError as error:
                print("YouTube search failed:", error)
                search_failed = True

        try:
            updated_event, new_comments = merge_event_data(
                event_id,
                event_title,
                relevant_videos,
                search_completed
            )

            total_new_comments += new_comments

            total_videos = len(updated_event["videos"])
            total_comments = sum(
                len(video.get("comments", []))
                for video in updated_event["videos"]
            )

            print("Stored videos:", total_videos)
            print("New comments:", new_comments)
            print("Total stored comments:", total_comments)

        except (OSError, ValueError, json.JSONDecodeError, RuntimeError) as error:
            print("Event processing failed:", error)

        if search_failed:
            print("Stopping further searches to protect API quota.")
            break

    print("\\n" + "=" * 55)
    print("COLLECTION SUMMARY")
    print("Events processed:", index if common_events else 0)
    print("New unique comments:", total_new_comments)
    print("Saved:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
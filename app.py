from flask import Flask, render_template, abort, request
from pathlib import Path
import json
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
LOGS_DIR = BASE_DIR / "logs"
app = Flask(__name__)

def load_json(filename, default):
    path = LOGS_DIR / filename
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default

def load_dashboard_data():
    articles = load_json("unique_articles.json", [])
    events = load_json("events.json", [])
    social = load_json("social_data.json", [])

    sources = {}
    for article in articles:
        source = article.get("source") or "Unknown"
        sources[source] = sources.get(source, 0) + 1

    common_events = [e for e in events if e.get("event_type") == "common_event"]
    single_events = [e for e in events if e.get("event_type") == "single_article"]
    latest_articles = sorted(
        articles,
        key=lambda a: a.get("collected_at") or "",
        reverse=True
    )[:8]
    recent_events = sorted(
        events,
        key=lambda e: max(
            (str(a.get("collected_at") or a.get("published") or "") for a in e.get("articles", [])),
            default=""
        ),
        reverse=True
    )[:8]

    return {
        "articles": articles,
        "events": events,
        "social": social,
        "total_articles": len(articles),
        "total_events": len(events),
        "common_count": len(common_events),
        "single_count": len(single_events),
        "source_count": len(sources),
        "sources": sorted(sources.items(), key=lambda x: x[1], reverse=True)[:8],
        "latest_articles": latest_articles,
        "recent_events": recent_events,
    }

@app.route("/")
def dashboard():
    data = load_dashboard_data()
    return render_template("dashboard.html", **data)

@app.route("/events")
def events_page():
    data = load_dashboard_data()
    kind = request.args.get("type", "all")
    events = data["events"]
    if kind in ("common_event", "single_article", "same_source_cluster"):
        events = [e for e in events if e.get("event_type") == kind]
    events = sorted(events, key=lambda e: e.get("article_count", 0), reverse=True)
    return render_template("events.html", events=events, kind=kind)

@app.route("/events/<event_id>")
def event_details(event_id):
    data = load_dashboard_data()
    event = next((e for e in data["events"] if str(e.get("event_id")) == str(event_id)), None)
    if event is None:
        abort(404)
    social = next((s for s in data["social"] if str(s.get("event_id")) == str(event_id)), None)
    return render_template("event_details.html", event=event, social=social)

@app.route("/news")
def news_page():
    data = load_dashboard_data()
    articles = sorted(data["articles"], key=lambda a: a.get("collected_at") or "", reverse=True)
    return render_template("news.html", articles=articles)


@app.route("/comments")
def comments_page():
    from collections import Counter

    social_data = load_json("social_data.json", [])
    analyses = load_json("analysis/output/comment_analysis.json", [])
    event_summaries = load_json("analysis/output/event_summary.json", [])
    entity_summaries = load_json("analysis/output/entity_summary.json", [])

    analysis_map = {
        str(item.get("comment_id")): item
        for item in analyses
        if item.get("comment_id")
    }

    rows = []
    video_ids = set()

    for event in social_data:
        event_id = str(event.get("event_id", ""))
        event_title = event.get("event_title", "Untitled event")

        for video in event.get("videos", []):
            video_id = str(video.get("video_id", ""))
            if video_id:
                video_ids.add(video_id)

            for comment in video.get("comments", []):
                comment_id = str(comment.get("comment_id", ""))
                analysis = analysis_map.get(comment_id)

                sentiment_data = (analysis or {}).get("comment_sentiment") or {}
                event_sentiment = (analysis or {}).get("event_sentiment") or {}

                rows.append({
                    "comment_id": comment_id,
                    "event_id": event_id,
                    "event_title": event_title,
                    "video_id": video_id,
                    "video_title": video.get("title", ""),
                    "channel": video.get("channel", ""),
                    "text": comment.get("text", ""),
                    "published_at": comment.get("published_at", ""),
                    "like_count": comment.get("like_count", 0),
                    "analyzed": analysis is not None,
                    "sentiment": sentiment_data.get("label", "Not analyzed"),
                    "confidence": sentiment_data.get("confidence"),
                    "emotions": sentiment_data.get("emotions", []),
                    "event_relevance": event_sentiment.get("event_relevance", ""),
                    "entities": (analysis or {}).get("entities", []),
                    "entity_stance": (analysis or {}).get("entity_stance", []),
                    "analyzed_at": (analysis or {}).get("analyzed_at", ""),
                })

    query = request.args.get("q", "").strip().lower()
    selected_event = request.args.get("event", "").strip()
    selected_sentiment = request.args.get("sentiment", "").strip()

    filtered = rows
    if query:
        filtered = [
            row for row in filtered
            if query in " ".join([
                row["text"], row["event_title"], row["video_title"],
                row["channel"], row["sentiment"]
            ]).lower()
        ]

    if selected_event:
        filtered = [r for r in filtered if r["event_id"] == selected_event]

    if selected_sentiment:
        filtered = [r for r in filtered if r["sentiment"] == selected_sentiment]

    analyzed_rows = [r for r in rows if r["analyzed"]]
    sentiment_counts = Counter(r["sentiment"] for r in analyzed_rows)

    emotion_counts = Counter()
    for row in analyzed_rows:
        emotions = row["emotions"]
        if isinstance(emotions, list):
            for emotion in emotions:
                if isinstance(emotion, str):
                    emotion_counts[emotion] += 1
                elif isinstance(emotion, dict):
                    label = emotion.get("label") or emotion.get("emotion")
                    if label:
                        emotion_counts[str(label)] += 1

    events = {}
    for row in rows:
        events[row["event_id"]] = row["event_title"]

    return render_template(
        "comments.html",
        comments=filtered,
        total_comments=len(rows),
        total_videos=len(video_ids),
        total_events=len(social_data),
        analyzed_count=len(analyzed_rows),
        not_analyzed_count=len(rows) - len(analyzed_rows),
        sentiment_counts=dict(sentiment_counts),
        emotion_counts=dict(emotion_counts),
        events=events,
        selected_event=selected_event,
        selected_sentiment=selected_sentiment,
        query=request.args.get("q", ""),
        event_summaries=event_summaries,
        entity_summaries=entity_summaries,
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)

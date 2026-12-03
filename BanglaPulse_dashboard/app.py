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

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)

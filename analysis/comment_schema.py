from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class CommentAnalysis:
    # Original comment information
    comment_id: str
    video_id: str
    event_id: str
    original_text: str
    published_at: Optional[str] = None
    like_count: int = 0

    # Detected political entities
    entities: list = field(default_factory=list)

    # Dimension 1: Overall comment sentiment
    comment_sentiment: dict = field(default_factory=lambda: {
        "label": "uncertain",
        "confidence": 0.0,
        "evidence": [],
        "emotions": []
    })

    # Dimension 2: Sentiment toward the news event
    event_sentiment: dict = field(default_factory=lambda: {
        "label": "uncertain",
        "confidence": 0.0,
        "evidence": [],
        "emotions": [],
        "event_relevance": "uncertain"
    })

    # Dimension 3: Stance toward each political entity
    entity_stance: list = field(default_factory=list)

    # Analysis metadata
    model_version: str = "baseline-v2"
    analyzed_at: Optional[str] = None

    def to_dict(self):
        return asdict(self)


def create_comment_record(comment, video, event):
    return CommentAnalysis(
        comment_id=comment.get("comment_id", ""),
        video_id=video.get("video_id", ""),
        event_id=str(event.get("event_id", "")),
        original_text=comment.get("text", ""),
        published_at=comment.get("published_at"),
        like_count=comment.get("like_count", 0)
    )

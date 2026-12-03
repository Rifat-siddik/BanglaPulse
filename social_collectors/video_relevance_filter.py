import re
import unicodedata

STOPWORDS = {
    "এই", "ও", "এবং", "একটি", "এক", "তার", "সব",
    "হলো", "হয়েছে", "করে", "করা", "জন্য", "থেকে",
    "নিয়ে", "আজ", "গত", "সঙ্গে", "দিকে", "পরে",
    "the", "a", "an", "and", "of", "in", "on",
    "to", "for", "with", "from", "news", "video",
    "live", "bd", "bangladesh", "update", "latest"
}

def normalize(text):
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = re.sub(r"[^\w\s\u0980-\u09FF]", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def tokenize(text):
    words = re.findall(r"[a-z0-9]+|[\u0980-\u09FF]+", normalize(text))
    return {w for w in words if w not in STOPWORDS and len(w) > 1}

def check_relevance(event_title, video_title):
    event_words = tokenize(event_title)
    video_words = tokenize(video_title)
    common_words = event_words & video_words

    if not event_words or not video_words:
        return False, 0, common_words

    count = len(common_words)
    coverage = count / len(event_words)
    jaccard = count / len(event_words | video_words)
    relevant = count >= 2 and (coverage >= 0.35 or jaccard >= 0.25)

    return relevant, count, common_words

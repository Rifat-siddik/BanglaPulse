import os
import requests
from dotenv import load_dotenv

# Project root থেকে .env load
load_dotenv()

API_KEY = os.getenv("YOUTUBE_API_KEY")

if not API_KEY:
    print("ERROR: YouTube API Key not found!")
    exit()

url = "https://www.googleapis.com/youtube/v3/search"

params = {
    "part": "snippet",
    "q": "যমুনা এক্সপ্রেস ট্রেনের বগিতে আগুন",
    "type": "video",
    "regionCode": "BD",
    "relevanceLanguage": "bn",
    "maxResults": 5,
    "key": API_KEY
}

response = requests.get(url, params=params, timeout=30)

if response.status_code == 200:
    data = response.json()

    print("\nYouTube API Connected Successfully!")
    print("Videos Found:", len(data.get("items", [])))

    for index, item in enumerate(data.get("items", []), 1):
        snippet = item["snippet"]

        print("\n", index, ".", snippet["title"])
        print("Channel:", snippet["channelTitle"])
        print("Published:", snippet["publishedAt"])
        print("Video ID:", item["id"]["videoId"])

else:
    print("API ERROR:", response.status_code)
    print(response.text)
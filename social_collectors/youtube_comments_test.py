import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("YOUTUBE_API_KEY")

if not API_KEY:
    print("ERROR: API Key not found!")
    exit()

# প্রথম Video ID দিয়ে পরীক্ষা
VIDEO_ID = "TIaMr8dBJSQ"

url = "https://www.googleapis.com/youtube/v3/commentThreads"

params = {
    "part": "snippet",
    "videoId": VIDEO_ID,
    "maxResults": 10,
    "order": "time",
    "textFormat": "plainText",
    "key": API_KEY
}

response = requests.get(url, params=params, timeout=30)

if response.status_code == 200:
    data = response.json()

    comments = data.get("items", [])

    print("\nYouTube Comments API Connected!")
    print("Total Comments Retrieved:", len(comments))

    for index, item in enumerate(comments, 1):
        comment = item["snippet"]["topLevelComment"]["snippet"]

        print(f"\n{index}. {comment['textDisplay']}")
        print("Author:", comment["authorDisplayName"])
        print("Likes:", comment["likeCount"])
        print("Published:", comment["publishedAt"])

else:
    print("API ERROR:", response.status_code)
    print(response.text)
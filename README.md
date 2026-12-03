# BanglaPulse

**A News and Public Sentiment Intelligence Platform for Bangladesh**

BanglaPulse is a project focused on collecting news from different sources in Bangladesh, identifying related news stories, and understanding public reactions to those events.

The project brings news articles and social media discussions together so that related information can be explored from one place.

## Features

- Collects news from multiple Bangladeshi news portals using RSS feeds.
- Removes duplicate news articles.
- Groups related articles into common events.
- Collects relevant YouTube videos and comments.
- Processes collected comments for analysis.
- Includes sentiment analysis capabilities.
- Provides a dashboard to explore news, events and public comments.

## Dashboard Sections

- Overview
- Event Explorer
- Event Details
- All News
- Comment Explorer

## Technologies Used

- Python
- Flask
- HTML, CSS, JavaScript
- BeautifulSoup
- Feedparser
- Scikit-learn
- YouTube Data API

## How It Works

1. News articles are collected from configured news sources.
2. Duplicate articles are identified and removed.
3. Related articles are grouped into events.
4. Relevant social media content is collected.
5. Comments are processed for sentiment analysis.
6. Information is presented through the dashboard.

## Project Setup

Clone the repository:

```bash
git clone https://github.com/Rifat-siddik/BanglaPulse.git
cd BanglaPulse
```

Create a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file and add your YouTube API key:

```env
YOUTUBE_API_KEY=your_api_key
```

Run the application:

```bash
python app.py
```

Open in your browser:

`http://127.0.0.1:5000/`

## Future Development

- Adding more news sources.
- Improving event detection and grouping.
- Expanding social media integrations through available APIs.
- Exploring Facebook, Instagram, X and other platforms.
- Improving Bangla sentiment analysis.
- Adding more dashboard features and analytics.

## Project Status

BanglaPulse is currently under development. The news collection, event grouping, YouTube-related collection and dashboard components have been implemented and are being tested. More features will be added as development continues.

## Author

**Rifat Siddik**

GitHub: https://github.com/Rifat-siddik







## System Workflow

BanglaPulse follows a multi-stage process to collect news, identify events and analyze public discussions.

```mermaid
flowchart TD
    A[News Sources] --> B[RSS News Collection]
    B --> C[News Deduplication]
    C --> D[Event Detection & Grouping]
    D --> E[Related Event Identification]
    E --> F[Social Media Data Collection]
    F --> G[Video & Comment Filtering]
    G --> H[Comment Processing]
    H --> I[Sentiment Analysis]
    I --> J[Database & Data Storage]
    J --> K[BanglaPulse Dashboard]

    K --> L[Event Explorer]
    K --> M[News Explorer]
    K --> N[Comment Explorer]
    K --> O[Public Sentiment Insights]
```

### Workflow Description

1. **News Collection:** Collects articles from configured news portals.
2. **Deduplication:** Removes duplicate articles.
3. **Event Grouping:** Identifies articles covering the same event.
4. **Social Media Collection:** Searches for relevant public content related to identified events.
5. **Content Filtering:** Filters relevant videos and comments.
6. **Comment Processing:** Cleans and prepares comments for analysis.
7. **Sentiment Analysis:** Analyzes public opinions and reactions.
8. **Dashboard:** Presents collected information and analysis in an interactive interface.

The long-term goal is to automate the entire pipeline so that newly published news can trigger event updates and subsequent social media analysis.




###########################################################

## Dashboard Screenshots

### Overview Dashboard
![Overview Dashboard](screenshots/overview.png)

### Event Explorer
![Event Explorer](screenshots/event-explorer.png)

### Event Details
![Event Details](screenshots/event-details.png)

### Comment Explorer
![Comment Explorer](screenshots/comment-explorer.png)

## Data Sources

BanglaPulse currently collects news from configured Bangladeshi news portals through RSS feeds. YouTube Data API is used for related video and comment collection.

Additional sources and platform integrations are planned.

## Data Processing

The project includes:
- Duplicate news detection
- Related event grouping
- Social content filtering
- Comment processing
- Sentiment analysis

## Limitations

- Data collection depends on source availability and API restrictions.
- Social media access depends on each platform's API permissions.
- Sentiment analysis is still being developed and evaluated.
- Additional platform integrations are planned.






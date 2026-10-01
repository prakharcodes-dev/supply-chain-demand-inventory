import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import requests

class ContentAnalyzer:
    """
    Universal Content Analyzer for Jarvius:
    - Live News Analysis (Global or Topic-based)
    - Web Article & URL Reader & Summarizer
    - Local File & Document Analysis
    - Real-Time Knowledge / Topic / AI Model Lookup & Synthesis (Wikipedia REST API)
    """

    def __init__(self):
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        }

    # -------------------------------------------------------------
    # 1. LIVE NEWS ANALYZER (Category Filtering & Summarization)
    # -------------------------------------------------------------
    def analyze_news(self, topic=None, category=None, limit=5):
        """
        Fetches live news headlines, filters by category/topic, and summarizes key stories.
        Categories supported: technology, business, science, sports, entertainment, health, world, politics.
        """
        try:
            category_urls = {
                "technology": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-US&gl=US&ceid=US:en",
                "tech": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-US&gl=US&ceid=US:en",
                "business": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en",
                "science": "https://news.google.com/rss/headlines/section/topic/SCIENCE?hl=en-US&gl=US&ceid=US:en",
                "sports": "https://news.google.com/rss/headlines/section/topic/SPORTS?hl=en-US&gl=US&ceid=US:en",
                "entertainment": "https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=en-US&gl=US&ceid=US:en",
                "health": "https://news.google.com/rss/headlines/section/topic/HEALTH?hl=en-US&gl=US&ceid=US:en",
                "world": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-US&gl=US&ceid=US:en",
            }

            # Check if topic is actually a category name
            clean_topic = topic.strip().lower() if topic else None
            if clean_topic in category_urls:
                category = clean_topic
                topic = None

            if category and category.lower() in category_urls:
                rss_url = category_urls[category.lower()]
                title_header = f"Live News Analysis: {category.title()} Category"
                cat_name = category.title()
            elif topic:
                encoded_topic = urllib.parse.quote(topic)
                rss_url = f"https://news.google.com/rss/search?q={encoded_topic}&hl=en-US&gl=US&ceid=US:en"
                title_header = f"Live News Analysis on '{topic.title()}'"
                cat_name = topic.title()
            else:
                rss_url = "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en"
                title_header = "Top Global News Analysis"
                cat_name = "Global"

            req = urllib.request.Request(rss_url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=5) as response:
                xml_data = response.read()

            root = ET.fromstring(xml_data)
            items = root.findall('./channel/item')

            news_list = []
            for item in items[:limit]:
                title = item.find('title').text if item.find('title') is not None else "No Title"
                pub_date = item.find('pubDate').text if item.find('pubDate') is not None else ""
                link = item.find('link').text if item.find('link') is not None else ""
                
                clean_title = re.sub(r' - [^-]+$', '', title)
                source_match = re.search(r' - ([^-]+)$', title)
                source = source_match.group(1) if source_match else "Major Publisher"

                news_list.append({
                    "title": clean_title,
                    "source": source,
                    "pub_date": pub_date[:16] if pub_date else "",
                    "link": link
                })

            if not news_list:
                return {
                    "status": "error",
                    "header": title_header,
                    "category": cat_name,
                    "message": "No news articles found for this query.",
                    "spoken_summary": f"I could not find any recent news articles in the {cat_name} section."
                }

            # Generate multi-sentence article summary
            top_headlines = [f"{n['title']} (Source: {n['source']})" for n in news_list[:3]]
            summary_bullet_points = [f"• {n['title']} — Reported by {n['source']}" for n in news_list[:4]]
            
            if len(top_headlines) >= 3:
                spoken_summary = (f"Here are top {cat_name} news stories. "
                                  f"First: {news_list[0]['title']} from {news_list[0]['source']}. "
                                  f"Second: {news_list[1]['title']}. "
                                  f"Third: {news_list[2]['title']}.")
            elif len(top_headlines) == 2:
                spoken_summary = (f"Here are top stories in {cat_name}. "
                                  f"First: {news_list[0]['title']} from {news_list[0]['source']}. "
                                  f"Second: {news_list[1]['title']}.")
            else:
                spoken_summary = f"Top story in {cat_name}: {news_list[0]['title']} from {news_list[0]['source']}."

            return {
                "status": "success",
                "header": title_header,
                "category": cat_name,
                "articles": news_list,
                "summary_bullets": summary_bullet_points,
                "spoken_summary": spoken_summary
            }

        except Exception as e:
            return {
                "status": "error",
                "header": "News Analysis Error",
                "message": f"Unable to fetch live news: {str(e)}",
                "spoken_summary": "I encountered an error trying to fetch the latest news feeds."
            }

    # -------------------------------------------------------------
    # 2. WEB ARTICLE & URL ANALYZER
    # -------------------------------------------------------------
    def analyze_url(self, url):
        """Scrapes text from a web article or URL, extracts key content, and provides summary."""
        try:
            if not url.startswith("http://") and not url.startswith("https://"):
                url = "https://" + url

            response = requests.get(url, headers=self.headers, timeout=6)
            if response.status_code != 200:
                return {
                    "status": "error",
                    "message": f"Web page returned status code {response.status_code}",
                    "spoken_summary": f"Could not access the URL. HTTP error {response.status_code}."
                }

            html = response.text

            # Extract Title
            title_match = re.search(r'<title>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
            title = title_match.group(1).strip() if title_match else "Web Page Article"
            title = re.sub(r'\s+', ' ', title)

            # Strip HTML tags to get raw paragraph text
            body_match = re.search(r'<body.*?>(.*?)</body>', html, re.IGNORECASE | re.DOTALL)
            body_html = body_match.group(1) if body_match else html

            # Remove scripts, styles
            body_html = re.sub(r'<(script|style|header|footer|nav).*?>.*?</\1>', '', body_html, flags=re.DOTALL | re.IGNORECASE)
            
            # Extract paragraph texts
            paragraphs = re.findall(r'<p.*?>(.*?)</p>', body_html, re.IGNORECASE | re.DOTALL)
            clean_paragraphs = []
            for p in paragraphs:
                text = re.sub(r'<.*?>', '', p).strip()
                text = re.sub(r'\s+', ' ', text)
                if len(text) > 40:  # filter short navigation snippets
                    clean_paragraphs.append(text)

            full_text = " ".join(clean_paragraphs)
            word_count = len(full_text.split())
            est_read_time = max(1, round(word_count / 200))

            if not clean_paragraphs:
                return {
                    "status": "warning",
                    "title": title,
                    "url": url,
                    "word_count": word_count,
                    "summary": "Extracted minimal text. Page may rely heavily on client-side JavaScript.",
                    "spoken_summary": f"Analyzed page {title}. Page contains minimal readable text."
                }

            # Top 3 key summary points
            summary_points = clean_paragraphs[:3]
            spoken_summary = f"Analyzed article '{title}'. Word count is {word_count} words. Main point: {clean_paragraphs[0][:150]}..."

            return {
                "status": "success",
                "title": title,
                "url": url,
                "word_count": word_count,
                "read_time_mins": est_read_time,
                "key_paragraphs": summary_points,
                "spoken_summary": spoken_summary
            }

        except Exception as e:
            return {
                "status": "error",
                "message": f"Failed to analyze URL: {str(e)}",
                "spoken_summary": "I was unable to analyze that web address."
            }

    # -------------------------------------------------------------
    # 3. TOPIC & REAL-TIME KNOWLEDGE ANALYZER (Wikipedia API)
    # -------------------------------------------------------------
    def analyze_topic(self, topic):
        """Analyzes any concept, technology, AI model, or historical entity via Wikipedia REST API."""
        try:
            clean_t = topic.lower().strip()
            clean_t = re.sub(r'[?\!\,\;]', '', clean_t).strip()

            # Filter out greetings / JARVIS wake words to prevent Wikipedia misclassifications
            if clean_t in ["jarvis", "jardvis", "hey jarvis", "hey jardvis", "hi jarvis", "hi jardvis", "hello jarvis", "namaste"]:
                return {
                    "status": "success",
                    "title": "JARVIS Assistant",
                    "description": "AI Personal Assistant",
                    "summary": "JARVIS (Just A Rather Very Intelligent System) is your personal AI voice & system assistant.",
                    "spoken_summary": "Yes sir! I am JARVIS, your AI assistant, online and ready for your commands."
                }

            formatted_topic = topic.strip().replace(" ", "_")
            api_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(formatted_topic)}"

            res = requests.get(api_url, headers=self.headers, timeout=5)
            if res.status_code == 200:
                data = res.json()
                title = data.get("title", topic)
                extract = data.get("extract", "No detailed overview available.")
                description = data.get("description", "Concept Analysis")

                spoken = f"Here is the real-time analysis of {title}: {extract[:200]}..."

                return {
                    "status": "success",
                    "title": title,
                    "description": description,
                    "summary": extract,
                    "thumbnail": data.get("thumbnail", {}).get("source"),
                    "spoken_summary": spoken
                }
            else:
                # Search fallback if exact title not found
                search_url = f"https://en.wikipedia.org/w/api.php?action=opensearch&search={urllib.parse.quote(topic)}&limit=1&format=json"
                search_res = requests.get(search_url, headers=self.headers, timeout=5).json()
                if search_res and len(search_res) >= 4 and search_res[1]:
                    first_match = search_res[1][0]
                    return self.analyze_topic(first_match)

                return {
                    "status": "warning",
                    "title": topic,
                    "summary": f"Could not locate an exact match for '{topic}'. You can search online using 'open google'.",
                    "spoken_summary": f"I couldn't find a detailed breakdown for {topic}."
                }

        except Exception as e:
            return {
                "status": "error",
                "message": f"Topic analysis error: {str(e)}",
                "spoken_summary": f"An error occurred while analyzing the topic {topic}."
            }

    # -------------------------------------------------------------
    # 4. LOCAL FILE & DOCUMENT ANALYZER
    # -------------------------------------------------------------
    def analyze_file(self, file_path):
        """Analyzes a local file (.txt, .py, .md, .json, .log, .csv) and returns key insights."""
        try:
            if not os.path.isabs(file_path):
                file_path = os.path.abspath(file_path)

            if not os.path.exists(file_path):
                return {
                    "status": "error",
                    "message": f"File non-existent: '{file_path}'",
                    "spoken_summary": f"The file at {file_path} was not found."
                }

            file_size_kb = round(os.path.getsize(file_path) / 1024, 2)
            file_name = os.path.basename(file_path)
            file_ext = os.path.splitext(file_name)[1].lower()

            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                lines = f.readlines()

            line_count = len(lines)
            content_preview = "".join(lines[:10])

            spoken = f"Analyzed file {file_name}. Total lines: {line_count}. File size: {file_size_kb} kilobytes."

            return {
                "status": "success",
                "file_name": file_name,
                "file_path": file_path,
                "extension": file_ext,
                "file_size_kb": file_size_kb,
                "line_count": line_count,
                "preview": content_preview,
                "spoken_summary": spoken
            }

        except Exception as e:
            return {
                "status": "error",
                "message": f"File analysis error: {str(e)}",
                "spoken_summary": f"Unable to read file {file_path}."
            }

if __name__ == "__main__":
    ca = ContentAnalyzer()
    print("GREETING TEST:", ca.analyze_topic("Hey, Jardvis.")["spoken_summary"])
    print("NEWS TEST:", ca.analyze_news("AI")["spoken_summary"])

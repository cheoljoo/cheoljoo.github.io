# /// script
# requires-python = ">=3.10"
# ///
"""RSS/Atom 피드를 읽어 _data/news.json 을 갱신한다. 실행: uv run scripts/update_news.py

기사 전문은 저장하지 않는다(저작권). 제목, 원문 링크, 피드가 제공하는 요약의 앞부분만 남긴다.
"""
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

FEEDS = {
    "TechCrunch": "https://techcrunch.com/feed/",
    "VentureBeat": "https://venturebeat.com/feed/",
    "Ars Technica": "https://feeds.arstechnica.com/arstechnica/index",
    "TechRadar": "https://www.techradar.com/rss",
    "The Verge": "https://www.theverge.com/rss/index.xml",
    "Engadget": "https://www.engadget.com/rss.xml",
}
OUTPUT = Path(__file__).resolve().parent.parent / "_data" / "news.json"
PER_FEED = 5          # 한 번에 피드마다 가져올 최신 글 수
KEEP = 150            # 파일에 남길 최대 글 수
EXCERPT = 200         # 요약 최대 글자 수
KST = timezone(timedelta(hours=9))
ATOM = "{http://www.w3.org/2005/Atom}"


def clean(text):
    text = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return " ".join(html.unescape(text).split())


def parse_date(text):
    try:
        parsed = parsedate_to_datetime(text)                # RSS
    except (TypeError, ValueError):
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))  # Atom
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(KST)


def parse_feed(source, raw):
    root = ET.fromstring(raw)
    entries = root.findall("./channel/item") or root.findall(f"{ATOM}entry")
    items = []
    for entry in entries[:PER_FEED]:
        if entry.tag == f"{ATOM}entry":
            link_el = entry.find(f"{ATOM}link[@rel='alternate']")
            if link_el is None:
                link_el = entry.find(f"{ATOM}link")
            link = link_el.get("href", "") if link_el is not None else ""
            title = entry.findtext(f"{ATOM}title")
            date = entry.findtext(f"{ATOM}published") or entry.findtext(f"{ATOM}updated")
            body = entry.findtext(f"{ATOM}summary") or entry.findtext(f"{ATOM}content")
        else:
            link = (entry.findtext("link") or "").strip()
            title = entry.findtext("title")
            date = entry.findtext("pubDate")
            body = entry.findtext("description")
        if not (link.startswith(("https://", "http://")) and title and date):
            continue
        excerpt = clean(body)
        if len(excerpt) > EXCERPT:
            excerpt = excerpt[:EXCERPT].rsplit(" ", 1)[0] + "…"
        published = parse_date(date.strip())
        items.append({
            "date": published.strftime("%Y-%m-%d"),
            "published": published.isoformat(),
            "source": source,
            "title": clean(title),
            "url": link,
            "excerpt": excerpt,
        })
    return items


def main():
    old = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else []
    by_url = {item["url"]: item for item in old}
    succeeded = 0
    for source, url in FEEDS.items():
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "news-updater/1.0"})
            with urllib.request.urlopen(request, timeout=30) as response:
                items = parse_feed(source, response.read())
            if not items:
                raise ValueError("글이 하나도 없음")
        except Exception as error:  # 한 피드의 실패가 전체를 멈추지 않게 한다
            print(f"WARN {source}: {error}", file=sys.stderr)
            continue
        succeeded += 1
        for item in items:
            by_url.setdefault(item["url"], item)
    if not succeeded:
        sys.exit("모든 피드를 읽지 못했습니다.")  # 워크플로가 실패로 표시되어 알림이 온다
    merged = sorted(by_url.values(), key=lambda i: datetime.fromisoformat(i["published"]), reverse=True)[:KEEP]
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(merged, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"피드 {succeeded}/{len(FEEDS)} 성공, 새 글 {len(set(by_url) - {i['url'] for i in old})}건, 저장 {len(merged)}건")


if __name__ == "__main__":
    main()

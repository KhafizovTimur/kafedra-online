"""Refresh the public document catalog from the authenticated IMCT Educon course.

Educon requires a corporate login, so the scheduled job receives a Moodle
session cookie through the EDUCON_COOKIE repository secret. No cookie is
written to the repository or printed to logs.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, unquote, urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

from .source import ROOT

COURSE_URL = "https://educon2.tyuiu.ru/course/view.php?id=24502"
SOURCE_LABEL = "ЭдуКон · ИМЦТ"
DATA_FILE = ROOT / "data" / "document-links.json"
ALLOWED_PATHS = ("/mod/resource/view.php", "/mod/folder/view.php", "/mod/url/view.php",
                 "/mod/page/view.php", "/pluginfile.php/")


class EduconAuthError(RuntimeError):
    pass


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self._href = None
        self._parts = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self._skip += 1
            return
        if tag != "a" or self._skip:
            return
        self._href = dict(attrs).get("href")
        self._parts = []

    def handle_data(self, data):
        if self._href is not None and not self._skip:
            self._parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1
            return
        if tag == "a" and self._href is not None:
            title = " ".join("".join(self._parts).split())
            self.links.append((self._href, title))
            self._href = None
            self._parts = []


def fetch(url, cookie):
    request = Request(url, headers={"Cookie": cookie, "User-Agent": "Kafedra-Online Educon importer/1.0"})
    with urlopen(request, timeout=30) as response:
        body = response.read().decode(response.headers.get_content_charset() or "utf-8", errors="replace")
        final_url = response.geturl()
    if "/login/" in urlparse(final_url).path or "ВХОД НА ПЛАТФОРМУ" in body or "page-login-index" in body:
        raise EduconAuthError("Educon returned the login page. Refresh EDUCON_COOKIE.")
    return body


def clean_title(value, url):
    value = re.sub(r"\s+", " ", unescape(value or "")).strip()
    if value:
        return value
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    return unquote(Path(parsed.path).name or query.get("id", ["Материал"])[0])


def canonical_url(url):
    parsed = urlparse(urljoin(COURSE_URL, url))
    if parsed.scheme not in {"http", "https"} or parsed.netloc != "educon2.tyuiu.ru":
        return ""
    if not any(parsed.path.startswith(prefix) for prefix in ALLOWED_PATHS):
        return ""
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", parsed.query, ""))


def kind_for(title):
    lowered = title.casefold()
    if "комисс" in lowered or "распоряж" in lowered:
        return "Комиссии"
    if "график" in lowered or "расписан" in lowered:
        return "Графики"
    if "задолж" in lowered or "ликвидац" in lowered:
        return "Академическая задолженность"
    if "консультац" in lowered:
        return "Консультации"
    return "Материалы ЭдуКона"


def discover(cookie):
    pages = [COURSE_URL]
    seen_pages = set()
    found = {}
    while pages and len(seen_pages) < 20:
        page = pages.pop(0)
        if page in seen_pages:
            continue
        seen_pages.add(page)
        parser = LinkParser()
        parser.feed(fetch(page, cookie))
        for href, raw_title in parser.links:
            url = canonical_url(href)
            if not url:
                continue
            title = clean_title(raw_title, url)
            found.setdefault(url, title)
            if urlparse(url).path.startswith("/mod/folder/view.php") and url not in pages:
                pages.append(url)
    return found


def extension(url):
    suffix = Path(unquote(urlparse(url).path)).suffix.lower().lstrip(".")
    return suffix if suffix in {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "zip"} else "link"


def refresh(cookie):
    discovered = discover(cookie)
    if not discovered:
        raise RuntimeError("No Educon materials were found on the IMCT course page.")
    current = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    previous = {
        source["url"]: item
        for item in current.get("items", [])
        for source in item.get("sources", [])
        if source.get("label") == SOURCE_LABEL
    }
    edu_items = []
    for url, title in sorted(discovered.items(), key=lambda row: row[1].casefold()):
        old = previous.get(url, {})
        edu_items.append({
            **old,
            "title": title,
            "kind": kind_for(title),
            "department": "ИМЦТ",
            "groups": old.get("groups", []),
            "until": old.get("until", ""),
            "warning": old.get("warning", ""),
            "ext": old.get("ext") or extension(url),
            "size": old.get("size", 0),
            "sources": [{"group": "", "url": url, "label": SOURCE_LABEL, "title": title}],
        })
    non_edu = [item for item in current.get("items", [])
               if not any(source.get("label") == SOURCE_LABEL for source in item.get("sources", []))]
    updated = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "items": edu_items + non_edu,
        "vk": current.get("vk", {}),
    }
    DATA_FILE.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(edu_items)


def main():
    cookie = os.environ.get("EDUCON_COOKIE", "").strip()
    if not cookie:
        print("EDUCON_COOKIE is not configured; Educon refresh skipped.")
        return 0
    try:
        count = refresh(cookie)
    except EduconAuthError as error:
        print(f"Educon authentication failed: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        print(f"Educon refresh failed: {error}", file=sys.stderr)
        return 1
    print(f"Educon catalog refreshed: {count} materials")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

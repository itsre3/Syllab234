
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from bs4 import BeautifulSoup

try:
    from pypdf import PdfReader
    from io import BytesIO
except ImportError:
    PdfReader = None

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = BASE_DIR / "data" / "universities_master.json"
OUTPUT_FILE = BASE_DIR / "data" / "courses_master.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; AcademicCatalogueCollector/1.0)"
}

MAX_PAGES = 15
WORKERS = 8
TIMEOUT = 18

COURSE_CODE = re.compile(
    r"\b([A-Z]{2,5})[\s-]?(\d{3}[A-Z]?)\b",
    re.IGNORECASE
)

COURSE_KEYWORDS = (
    "course", "curriculum", "curricula", "programme",
    "program", "undergraduate", "department", "academic",
    "study", "catalogue", "catalog", "handbook", "syllabus"
)


def load_universities():
    with open(INPUT_FILE, encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict):
        data = data.get("universities", [])

    return data


def normalize_url(url):
    if not url:
        return None

    url = str(url).strip()

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    return url.rstrip("/")


def same_domain(url, domain):
    return urlparse(url).netloc.lower().removeprefix("www.") == domain


def extract_pdf(url, response):
    if PdfReader is None:
        return []

    try:
        reader = PdfReader(BytesIO(response.content))
        return [
            page.extract_text() or ""
            for page in reader.pages
        ]
    except Exception:
        return []


def extract_courses_from_text(text, source_url):
    courses = {}

    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()

        if not line or len(line) > 350:
            continue

        match = COURSE_CODE.search(line)

        if not match:
            continue

        code = f"{match.group(1)} {match.group(2)}".upper()

        remainder = line[match.end():].strip(" :-–—|.\t")

        if not remainder:
            continue

        title = re.split(
            r"\s{2,}|\s+\d{1,2}\s*$|\s+(?:2|3|4)\s+units?\b",
            remainder,
            maxsplit=1,
            flags=re.IGNORECASE
        )[0].strip(" :-–—|.")

        if len(title) < 4 or len(title) > 180:
            continue

        if title.lower() in COURSE_KEYWORDS:
            continue

        if not re.search(r"[a-zA-Z]{3,}", title):
            continue

        courses[code] = {
            "code": code,
            "title": title,
            "description": None,
            "source_url": source_url
        }

    return courses


def extract_html_courses(soup, source_url):
    courses = {}

    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = [
                cell.get_text(" ", strip=True)
                for cell in row.find_all(["td", "th"])
            ]

            if len(cells) < 2:
                continue

            joined = " | ".join(cells)
            found = extract_courses_from_text(joined, source_url)

            for code, course in found.items():
                match = COURSE_CODE.search(cells[0])

                if match:
                    course["title"] = cells[1][:180]

                courses[code] = course

    for element in soup.find_all(["p", "li", "h2", "h3", "h4"]):
        text = element.get_text(" ", strip=True)

        for code, course in extract_courses_from_text(
            text, source_url
        ).items():
            courses.setdefault(code, course)

    return courses


def get_page(session, url):
    try:
        response = session.get(
            url,
            headers=HEADERS,
            timeout=TIMEOUT
        )

        if response.status_code != 200:
            return None

        return response

    except requests.RequestException:
        return None


def collect_university(university):
    name = university.get("name")

    website = normalize_url(university.get("website"))

    result = {
        "university": name,
        "website": website,
        "courses": [],
        "pages_checked": 0
    }

    if not name or not website:
        return result

    domain = urlparse(website).netloc.lower().removeprefix("www.")

    session = requests.Session()

    queue = [website]
    visited = set()
    courses = {}

    while queue and len(visited) < MAX_PAGES:
        url = queue.pop(0).split("#")[0].rstrip("/")

        if url in visited:
            continue

        if not same_domain(url, domain):
            continue

        visited.add(url)

        response = get_page(session, url)

        if response is None:
            continue

        result["pages_checked"] += 1

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if "pdf" in content_type or url.lower().endswith(".pdf"):
            if PdfReader:
                for page_text in extract_pdf(url, response):
                    for code, course in extract_courses_from_text(
                        page_text, url
                    ).items():
                        courses.setdefault(code, course)
            continue

        if "html" not in content_type and not response.text:
            continue

        soup = BeautifulSoup(response.text, "html.parser")

        for code, course in extract_html_courses(
            soup, url
        ).items():
            courses.setdefault(code, course)

        for link in soup.find_all("a", href=True):
            href = urljoin(url, link["href"]).split("#")[0]
            label = link.get_text(" ", strip=True).lower()
            path = urlparse(href).path.lower()

            if not same_domain(href, domain):
                continue

            if href.lower().endswith((".pdf", ".html", ".htm")):
                relevant = True
            else:
                relevant = any(
                    word in label or word in path
                    for word in COURSE_KEYWORDS
                )

            if relevant and href not in visited:
                queue.append(href)

        time.sleep(0.15)

    result["courses"] = sorted(
        courses.values(),
        key=lambda item: item["code"]
    )

    print(
        f"{name}: {len(result['courses'])} courses "
        f"from {result['pages_checked']} pages"
    )

    return result


def main():
    universities = load_universities()

    print(f"Collecting courses from {len(universities)} universities")

    results = []

    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        futures = {
            executor.submit(collect_university, university): university
            for university in universities
        }

        for future in as_completed(futures):
            university = futures[future]

            try:
                results.append(future.result())
            except Exception as exc:
                print(f"Failed: {university.get('name')}: {exc}")

    results.sort(key=lambda item: item["university"] or "")

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    total = sum(len(item["courses"]) for item in results)
    universities_found = sum(bool(item["courses"]) for item in results)

    print("\nCollection complete")
    print(f"Universities processed: {len(results)}")
    print(f"Universities with courses: {universities_found}")
    print(f"Total courses collected: {total}")
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

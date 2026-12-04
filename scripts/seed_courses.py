import argparse
import asyncio
import json
import re
from collections import defaultdict
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.database import AsyncSessionLocal
from app.models import Course, University


ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "courses_master.json"
COURSE_CODE = re.compile(r"^([A-Z]{2,6})\s*-?\s*(\d{3}[A-Z]?)$", re.I)
NOISE_TITLE = re.compile(
    r"\b(nigeria|street|shall|average|timetable|admission|examination|"
    r"website|contact|lecture room|semester calendar|acceptance fee|"
    r"level|vacate campus|attendance will not|degree programme)\b",
    re.I,
)
NOISE_CODE_PREFIXES = {
    "ABOUT",
    "AND",
    "ANY",
    "ARE",
    "AT",
    "BE",
    "FOR",
    "FROM",
    "INTO",
    "LEVEL",
    "NOT",
    "NGN",
    "OF",
    "OUR",
    "OVER",
    "THE",
    "THIS",
    "THAN",
    "WITH",
    "YOU",
}
COURSE_CODE_IN_TITLE = re.compile(r"\b[A-Z]{2,6}\s?-?\d{3}[A-Z]?\b")
PRICE_IN_TITLE = re.compile(r"(?:\bNGN\s*\d|₦\s*\d|\b\d{1,3}(?:,\d{3})+\b)", re.I)


def normalize_university_name(value: str) -> str:
    return " ".join(value.casefold().split())


def load_course_rows():
    with DATA_FILE.open(encoding="utf-8") as file:
        dataset = json.load(file)
    if not isinstance(dataset, list):
        raise ValueError(f"Expected a list in {DATA_FILE}")

    grouped = defaultdict(dict)
    conflicts = set()
    skipped = 0
    for university in dataset:
        if not isinstance(university, dict) or not isinstance(
            university.get("university"), str
        ):
            skipped += 1
            continue

        university_name = normalize_university_name(university["university"])
        courses = university.get("courses")
        if not isinstance(courses, list):
            skipped += 1
            continue

        for item in courses:
            if not isinstance(item, dict):
                skipped += 1
                continue
            raw_code = item.get("code")
            title = item.get("title")
            if not isinstance(raw_code, str) or not isinstance(title, str):
                skipped += 1
                continue

            match = COURSE_CODE.fullmatch(raw_code.strip())
            clean_title = " ".join(title.split()).strip(" .:-–—|")
            if (
                match is None
                or match.group(1).upper() in NOISE_CODE_PREFIXES
                or not 5 <= len(clean_title) <= 255
                or len(set(re.findall(r"[A-Za-z]{3,}", clean_title.casefold()))) < 2
                or NOISE_TITLE.search(clean_title)
                or PRICE_IN_TITLE.search(clean_title)
                or clean_title.lower().startswith(("or ", "and ", "level "))
                or clean_title.lower().endswith(
                    (" and", " or", " of", " to", " for", " with", ",", "-")
                )
                or COURSE_CODE_IN_TITLE.search(clean_title)
            ):
                skipped += 1
                continue

            code = f"{match.group(1).upper()} {match.group(2).upper()}"
            existing = grouped[university_name].get(code)
            if existing is not None and existing.casefold() != clean_title.casefold():
                conflicts.add((university_name, code))
            else:
                grouped[university_name][code] = clean_title

    for university_name, code in conflicts:
        grouped[university_name].pop(code, None)

    rows = [
        {
            "university_name": university_name,
            "code": code,
            "title": title,
        }
        for university_name, courses in grouped.items()
        for code, title in courses.items()
    ]
    return rows, skipped, len(conflicts)


async def seed(dry_run: bool) -> None:
    rows, skipped, conflicts = load_course_rows()
    async with AsyncSessionLocal() as session:
        async with session.begin():
            university_rows = (
                await session.execute(select(University.id, University.name))
            ).all()
            university_ids = {
                normalize_university_name(name): university_id
                for university_id, name in university_rows
            }
            course_rows = [
                {
                    "university_id": university_ids[row["university_name"]],
                    "code": row["code"],
                    "title": row["title"],
                }
                for row in rows
                if row["university_name"] in university_ids
            ]
            missing_universities = len(rows) - len(course_rows)

            if dry_run:
                print(f"Would process up to {len(course_rows)} course records.")
            elif course_rows:
                for start in range(0, len(course_rows), 500):
                    await session.execute(
                        insert(Course)
                        .values(course_rows[start : start + 500])
                        .on_conflict_do_nothing(
                            index_elements=[Course.university_id, Course.code]
                        )
                    )
                print(
                    f"Course import completed: {len(course_rows)} valid rows processed."
                )
            else:
                print(
                    "No course records matched existing universities; "
                    "nothing was written."
                )

    print(f"Skipped invalid rows: {skipped}")
    print(f"Skipped ambiguous course codes: {conflicts}")
    print(f"Rows with no matching university record: {missing_universities}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report how many records would be inserted without writing them.",
    )
    arguments = parser.parse_args()
    asyncio.run(seed(arguments.dry_run))

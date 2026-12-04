
import argparse
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "universities.json"
OUTPUT = ROOT / "data" / "universities_master.json"


def normalize_departments(departments):
    result = []

    if isinstance(departments, dict):
        for name, abbreviation in departments.items():
            result.append({
                "name": name,
                "abbreviation": abbreviation or None
            })

    elif isinstance(departments, list):
        for department in departments:
            if isinstance(department, str):
                result.append({
                    "name": department,
                    "abbreviation": None
                })
            elif isinstance(department, dict):
                result.append({
                    "name": department.get("name"),
                    "abbreviation": department.get("abbreviation") or department.get("abbv")
                })

    return result


def normalize_faculties(faculties):
    result = []

    if isinstance(faculties, dict):
        for name, details in faculties.items():
            details = details or {}

            if not isinstance(details, dict):
                details = {}

            result.append({
                "name": name,
                "abbreviation": details.get("abbreviation") or details.get("abbv"),
                "departments": normalize_departments(details.get("departments", {
                    key: value
                    for key, value in details.items()
                    if key not in {"abbv", "abbreviation"}
                }))
            })

    elif isinstance(faculties, list):
        for faculty in faculties:
            if not isinstance(faculty, dict):
                continue

            result.append({
                "name": faculty.get("name"),
                "abbreviation": faculty.get("abbreviation") or faculty.get("abbv"),
                "departments": normalize_departments(faculty.get("departments", []))
            })

    return result


def build_master():
    if not SOURCE.exists():
        raise FileNotFoundError(f"Source dataset not found: {SOURCE}")

    with SOURCE.open("r", encoding="utf-8") as file:
        original = json.load(file)

    if not isinstance(original, dict):
        raise ValueError("Expected the existing university dataset to be a dictionary.")

    universities = []

    for name, details in original.items():
        if not isinstance(details, dict):
            details = {}

        universities.append({
            "name": name,
            "abbreviation": details.get("abbreviation") or details.get("abbv"),
            "description": details.get("description"),
            "location": details.get("location"),
            "image_url": details.get("image_url"),
            "website": details.get("website"),
            "established_year": details.get("established_year"),
            "institution_type": details.get("institution_type"),
            "faculties": normalize_faculties(details.get("faculties", {})),
            "sources": {}
        })

    names = [university["name"].strip().casefold() for university in universities]

    if len(names) != len(set(names)):
        raise ValueError("Duplicate university names detected. Nothing was written.")

    master = {
        "schema_version": 1,
        "dataset": "Nigerian Universities",
        "university_count": len(universities),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "universities": universities
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    if OUTPUT.exists():
        raise FileExistsError(
            f"{OUTPUT} already exists. Nothing was overwritten. "
            "Inspect it before choosing to replace it."
        )

    temporary = OUTPUT.with_suffix(".json.tmp")

    try:
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(master, file, ensure_ascii=False, indent=2)
            file.write("\n")

        temporary.replace(OUTPUT)

    finally:
        if temporary.exists():
            temporary.unlink()

    faculty_count = sum(len(u["faculties"]) for u in universities)
    department_count = sum(
        len(faculty["departments"])
        for university in universities
        for faculty in university["faculties"]
    )

    print("\nMASTER DATASET CREATED")
    print(f"Universities: {len(universities)}")
    print(f"Faculties: {faculty_count}")
    print(f"Departments: {department_count}")
    print(f"Output: {OUTPUT}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()

    if args.replace and OUTPUT.exists():
        backup = OUTPUT.with_name(
            f"{OUTPUT.stem}.{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak"
        )
        shutil.copy2(OUTPUT, backup)
        OUTPUT.unlink()
        print(f"Previous master backed up to: {backup}")

    build_master()

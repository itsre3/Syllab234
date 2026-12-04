import asyncio
import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from app.database import AsyncSessionLocal
from app.models import University, Faculty, Department

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "universities.json"
BATCH_SIZE = 500

async def insert_batches(session, model, rows, conflict_columns):
    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i:i + BATCH_SIZE]
        if batch:
            await session.execute(
                insert(model).values(batch).on_conflict_do_nothing(
                    index_elements=conflict_columns
                )
            )

async def seed():
    with open(DATA_FILE, encoding="utf-8") as file:
        data = json.load(file)

    university_rows = []
    for name, info in data.items():
        university_rows.append({
            "name": name,
            "abbreviation": info["abbv"]
        })

    faculty_data = []
    for university_name, info in data.items():
        for faculty_name, faculty_info in info.get("faculties", {}).items():
            faculty_data.append({
                "university_name": university_name,
                "name": faculty_name,
                "abbreviation": faculty_info["abbv"],
            })

    async with AsyncSessionLocal() as session:
        async with session.begin():
            await insert_batches(
                session, University, university_rows, [University.name]
            )

            result = await session.execute(
                select(University.id, University.name).where(
                    University.name.in_([row["name"] for row in university_rows])
                )
            )
            university_ids = {name: uid for uid, name in result.all()}

            faculty_rows = [
                {
                    "university_id": university_ids[row["university_name"]],
                    "name": row["name"],
                    "abbreviation": row["abbreviation"],
                }
                for row in faculty_data
            ]

            await insert_batches(
                session, Faculty, faculty_rows,
                [Faculty.university_id, Faculty.name]
            )

            university_id_values = list(university_ids.values())

            result = await session.execute(
                select(Faculty.id, Faculty.university_id, Faculty.name).where(
                    Faculty.university_id.in_(university_id_values)
                )
            )
            faculty_ids = {
                (university_id, name): faculty_id
                for faculty_id, university_id, name in result.all()
            }

            department_rows = []

            for university_name, info in data.items():
                university_id = university_ids[university_name]

                for faculty_name, faculty_info in info.get("faculties", {}).items():
                    faculty_id = faculty_ids[(university_id, faculty_name)]

                    for department_name, abbreviation in faculty_info.items():
                        if department_name == "abbv":
                            continue

                        department_rows.append({
                            "faculty_id": faculty_id,
                            "name": department_name,
                            "abbreviation": abbreviation,
                        })

            await insert_batches(
                session, Department, department_rows,
                [Department.faculty_id, Department.name]
            )

    print("University seed completed successfully.")
    print(f"Universities: {len(university_rows)}")
    print(f"Faculties: {len(faculty_rows)}")
    print(f"Departments: {len(department_rows)}")


if __name__ == "__main__":
    asyncio.run(seed())
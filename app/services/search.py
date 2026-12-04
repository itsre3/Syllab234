
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import University, Faculty, Department, Course, Material


def matches_all_terms(terms, *columns):
    return and_(*[
        or_(*[column.ilike(f"%{term}%") for column in columns])
        for term in terms
    ])


async def search_academics(
    db: AsyncSession,
    q: str,
    category: str = "all",
    university_id: int | None = None
):
    terms = q.strip().split()

    if not terms:
        return []

    results = []

    if category in ("all", "universities"):
        stmt = select(University).where(
            matches_all_terms(
                terms,
                University.name,
                University.abbreviation
            )
        ).limit(30)

        for item in (await db.scalars(stmt)).all():
            results.append({
                "type": "university",
                "id": item.id,
                "name": item.name,
                "code": item.abbreviation,
                "university_name": item.name,
                "university_abbreviation": item.abbreviation
            })

    if category in ("all", "faculties"):
        stmt = select(
            Faculty, University.name, University.abbreviation
        ).join(
            University, Faculty.university_id == University.id
        ).where(
            matches_all_terms(
                terms,
                Faculty.name,
                Faculty.abbreviation,
                University.name,
                University.abbreviation
            )
        )

        if university_id:
            stmt = stmt.where(Faculty.university_id == university_id)

        for item, university_name, university_abbreviation in (
            await db.execute(stmt.limit(100))
        ).all():
            results.append({
                "type": "faculty",
                "id": item.id,
                "name": item.name,
                "code": item.abbreviation,
                "university_name": university_name,
                "university_abbreviation": university_abbreviation
            })

    if category in ("all", "departments"):
        stmt = select(
            Department,
            Faculty.name,
            University.name,
            University.abbreviation
        ).join(
            Faculty, Department.faculty_id == Faculty.id
        ).join(
            University, Faculty.university_id == University.id
        ).where(
            matches_all_terms(
                terms,
                Department.name,
                Department.abbreviation,
                Faculty.name,
                Faculty.abbreviation,
                University.name,
                University.abbreviation
            )
        )

        if university_id:
            stmt = stmt.where(Faculty.university_id == university_id)

        for item, faculty_name, university_name, university_abbreviation in (
            await db.execute(stmt.limit(100))
        ).all():
            results.append({
                "type": "department",
                "id": item.id,
                "name": item.name,
                "code": item.abbreviation,
                "faculty_name": faculty_name,
                "university_name": university_name,
                "university_abbreviation": university_abbreviation
            })

    if category in ("all", "courses"):
        stmt = select(
            Course, University.id, University.name, University.abbreviation
        ).join(
            University, Course.university_id == University.id
        ).where(
            matches_all_terms(
                terms,
                Course.code,
                Course.title,
                Course.description,
                University.name,
                University.abbreviation
            )
        )

        if university_id:
            stmt = stmt.where(Course.university_id == university_id)

        for item, university_id, university_name, university_abbreviation in (
            await db.execute(stmt.limit(100))
        ).all():
            results.append({
                "type": "course",
                "id": item.id,
                "name": item.title,
                "code": item.code,
                "university_id": university_id,
                "university_name": university_name,
                "university_abbreviation": university_abbreviation
            })

    if category in ("all", "materials"):
        stmt = select(
            Material, University.id, University.name, University.abbreviation,
            Course.code, Course.title
        ).join(
            University, Material.university_id == University.id
        ).join(
            Course,
            and_(
                Material.course_id == Course.id,
                Material.university_id == Course.university_id,
            )
        ).where(
            Material.is_approved.is_(True),
            matches_all_terms(
                terms,
                Material.title,
                Material.description,
                Material.material_type,
                Course.code,
                Course.title,
                University.name,
                University.abbreviation
            )
        )

        if university_id:
            stmt = stmt.where(Material.university_id == university_id)

        for item, university_id, university_name, university_abbreviation, course_code, course_title in (
            await db.execute(stmt.limit(100))
        ).all():
            results.append({
                "type": "material",
                "id": item.id,
                "name": item.title,
                "code": course_code,
                "course_title": course_title,
                "university_id": university_id,
                "university_name": university_name,
                "university_abbreviation": university_abbreviation
            })

    return results

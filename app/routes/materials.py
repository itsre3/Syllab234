import logging
import uuid
from pathlib import PurePosixPath

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy import and_, delete, exists, false, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import (
    Course,
    Material,
    MaterialLike,
    Profile,
    University,
)
from app.services.auth import (
    AuthenticatedUser,
    get_optional_user,
    require_same_origin,
    require_user,
)
from app.services.materials import (
    MATERIAL_CATEGORIES,
    MAX_UPLOAD_BYTES,
    detect_content_type,
    sanitize_filename,
)
from app.services.storage import (
    StorageError,
    delete_object,
    get_object_url,
    put_object,
)
from app.templates_config import templates


logger = logging.getLogger(__name__)
router = APIRouter()


def _material_query(profile: Profile | None):
    like_count = (
        select(func.count(MaterialLike.id))
        .where(MaterialLike.material_id == Material.id)
        .correlate(Material)
        .scalar_subquery()
    )
    if profile is None:
        liked = false()
    else:
        liked = exists().where(
            MaterialLike.material_id == Material.id,
            MaterialLike.profile_id == profile.id,
        )

    return (
        select(Material, like_count.label("like_count"), liked.label("liked"))
        .options(
            selectinload(Material.course).selectinload(Course.university),
            selectinload(Material.university),
            selectinload(Material.uploader),
        )
        .where(Material.is_approved.is_(True))
    )


def _material_rows(result):
    return [
        {
            "material": material,
            "like_count": like_count,
            "liked": liked,
        }
        for material, like_count, liked in result.all()
    ]


def _terms_match(terms: list[str], *columns):
    return and_(
        *(
            or_(*(column.ilike(f"%{term}%") for column in columns))
            for term in terms
        )
    )


async def _get_course(
    db: AsyncSession,
    university_id: int,
    course_id: int,
) -> Course:
    course = await db.scalar(
        select(Course)
        .options(selectinload(Course.university))
        .where(
            Course.id == course_id,
            Course.university_id == university_id,
        )
    )
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return course


@router.get("/universities/{university_id}/courses", response_class=HTMLResponse)
async def courses_page(
    university_id: int,
    request: Request,
    q: str = "",
    page: int = 1,
    db: AsyncSession = Depends(get_db),
):
    if page < 1:
        raise HTTPException(status_code=422, detail="Page must be a positive number.")
    university = await db.get(University, university_id)
    if university is None:
        raise HTTPException(status_code=404, detail="University not found")

    material_count = (
        select(func.count(Material.id))
        .where(
            Material.course_id == Course.id,
            Material.university_id == university_id,
            Material.is_approved.is_(True),
        )
        .correlate(Course)
        .scalar_subquery()
    )
    filters = [Course.university_id == university_id]
    query = q.strip()
    if len(query) > 120:
        raise HTTPException(status_code=422, detail="Course search is too long.")
    if query:
        filters.append(
            or_(Course.code.ilike(f"%{query}%"), Course.title.ilike(f"%{query}%"))
        )

    total_courses = await db.scalar(
        select(func.count(Course.id)).where(*filters)
    ) or 0
    page_size = 100
    total_pages = max(1, (total_courses + page_size - 1) // page_size)
    if page > total_pages:
        raise HTTPException(status_code=404, detail="Course page not found")
    stmt = (
        select(Course, material_count.label("material_count"))
        .where(*filters)
        .order_by(Course.code, Course.title)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    courses = (
        await db.execute(stmt)
    ).all()
    return templates.TemplateResponse(
        request=request,
        name="pages/courses.html",
        context={
            "university": university,
            "courses": courses,
            "query": query,
            "page": page,
            "total_pages": total_pages,
            "total_courses": total_courses,
        },
    )


@router.get("/api/universities/{university_id}/courses")
async def university_courses_api(
    university_id: int,
    q: str = "",
    course_id: int | None = None,
    db: AsyncSession = Depends(get_db),
):
    university_exists = await db.scalar(
        select(University.id).where(University.id == university_id)
    )
    if university_exists is None:
        raise HTTPException(status_code=404, detail="University not found")
    stmt = select(Course).where(Course.university_id == university_id)
    if course_id is not None:
        stmt = stmt.where(Course.id == course_id)
    elif q.strip():
        if len(q) > 120:
            raise HTTPException(status_code=422, detail="Course search is too long.")
        stmt = stmt.where(
            or_(
                Course.code.ilike(f"%{q.strip()}%"),
                Course.title.ilike(f"%{q.strip()}%"),
            )
        )
    courses = (
        await db.scalars(stmt.order_by(Course.code, Course.title).limit(100))
    ).all()
    return [
        {"id": course.id, "code": course.code, "title": course.title}
        for course in courses
    ]


@router.get(
    "/universities/{university_id}/courses/{course_id}",
    response_class=HTMLResponse,
)
async def course_page(
    university_id: int,
    course_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser | None = Depends(get_optional_user),
):
    course = await _get_course(db, university_id, course_id)
    stmt = (
        _material_query(current_user.profile if current_user else None)
        .join(Course, Material.course_id == Course.id)
        .where(
            Course.id == course_id,
            Course.university_id == university_id,
            Material.university_id == university_id,
        )
        .order_by(Material.created_at.desc())
        .limit(100)
    )
    materials = _material_rows(await db.execute(stmt))
    return templates.TemplateResponse(
        request=request,
        name="pages/course.html",
        context={
            "course": course,
            "university": course.university,
            "materials": materials,
            "current_user": current_user.profile if current_user else None,
        },
    )


@router.get("/materials", response_class=HTMLResponse)
async def materials_page(
    request: Request,
    q: str = "",
    university_id: int | None = None,
    category: str = "",
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser | None = Depends(get_optional_user),
):
    query = q.strip()
    if category and category not in MATERIAL_CATEGORIES:
        raise HTTPException(status_code=422, detail="Choose a valid material category.")
    profile = current_user.profile if current_user else None
    stmt = (
        _material_query(profile)
        .join(Course, Material.course_id == Course.id)
        .join(University, Course.university_id == University.id)
        .where(Material.university_id == Course.university_id)
    )
    if university_id is not None:
        stmt = stmt.where(Course.university_id == university_id)
    if category in MATERIAL_CATEGORIES:
        stmt = stmt.where(Material.material_type == category)
    if query:
        stmt = stmt.where(
            _terms_match(
                query.split(),
                Material.title,
                Material.description,
                Course.code,
                Course.title,
                University.name,
            )
        )
    result = await db.execute(stmt.order_by(Material.created_at.desc()).limit(100))
    universities = (await db.scalars(select(University).order_by(University.name))).all()
    return templates.TemplateResponse(
        request=request,
        name="pages/materials.html",
        context={
            "materials": _material_rows(result),
            "universities": universities,
            "categories": MATERIAL_CATEGORIES,
            "query": query,
            "university_id": university_id,
            "category": category,
        },
    )


@router.get("/materials/upload", response_class=HTMLResponse)
async def material_upload_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser | None = Depends(get_optional_user),
):
    universities = (await db.scalars(select(University).order_by(University.name))).all()
    return templates.TemplateResponse(
        request=request,
        name="pages/material_upload.html",
        context={
            "universities": universities,
            "categories": MATERIAL_CATEGORIES,
            "current_user": current_user.profile if current_user else None,
        },
    )


@router.post("/materials/upload")
async def upload_material(
    request: Request,
    university_id: int = Form(...),
    course_id: int = Form(...),
    title: str = Form(..., max_length=255),
    material_type: str = Form(..., max_length=50),
    description: str = Form("", max_length=5000),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_user),
):
    require_same_origin(request)
    clean_title = title.strip()
    if not clean_title:
        raise HTTPException(status_code=422, detail="A material title is required.")
    if material_type not in MATERIAL_CATEGORIES:
        raise HTTPException(status_code=422, detail="Choose a valid material category.")

    course = await _get_course(db, university_id, course_id)
    original_filename = sanitize_filename(file.filename or "")
    if not original_filename:
        raise HTTPException(status_code=422, detail="The uploaded file needs a filename.")

    body = bytearray()
    while chunk := await file.read(1024 * 1024):
        body.extend(chunk)
        if len(body) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Files must be 20 MB or smaller.",
            )
    try:
        content_type = detect_content_type(original_filename, bytes(body))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    extension = PurePosixPath(original_filename).suffix.lower()
    object_key = f"materials/{university_id}/{uuid.uuid4().hex}{extension}"
    try:
        await put_object(object_key, bytes(body), content_type)
    except StorageError as exc:
        logger.exception("Object storage upload failed for course %s", course.id)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    material = Material(
        title=clean_title,
        description=description.strip() or None,
        material_type=material_type,
        university_id=university_id,
        course_id=course.id,
        uploader_id=current_user.profile.id,
        object_key=object_key,
        original_filename=original_filename,
        mime_type=content_type,
        file_size=len(body),
    )
    db.add(material)
    try:
        await db.commit()
    except SQLAlchemyError as exc:
        await db.rollback()
        try:
            await delete_object(object_key)
        except StorageError:
            logger.exception("Could not clean up failed upload %s", object_key)
        logger.exception("Could not save material metadata for course %s", course.id)
        raise HTTPException(
            status_code=500,
            detail="The material could not be saved.",
        ) from exc

    return RedirectResponse(
        url=f"/universities/{university_id}/courses/{course.id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/materials/{material_id}", response_class=HTMLResponse)
async def material_detail(
    material_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser | None = Depends(get_optional_user),
):
    profile = current_user.profile if current_user else None
    stmt = (
        _material_query(profile)
        .join(Course, Material.course_id == Course.id)
        .where(
            Material.id == material_id,
            Material.university_id == Course.university_id,
        )
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Material not found")

    material, like_count, liked = row
    return templates.TemplateResponse(
        request=request,
        name="pages/material.html",
        context={
            "material": material,
            "course": material.course,
            "university": material.university,
            "like_count": like_count,
            "liked": liked,
            "current_user": profile,
            "is_owner": profile is not None and material.uploader_id == profile.id,
        },
    )


@router.get("/materials/{material_id}/file")
async def material_file(
    material_id: int,
    db: AsyncSession = Depends(get_db),
):
    material = await db.scalar(
        select(Material)
        .join(Course, Material.course_id == Course.id)
        .where(
            Material.id == material_id,
            Material.is_approved.is_(True),
            Material.university_id == Course.university_id,
        )
    )
    if material is None:
        raise HTTPException(status_code=404, detail="Material not found")
    try:
        signed_url = await get_object_url(
            material.object_key,
            material.original_filename,
            material.mime_type,
        )
    except StorageError as exc:
        logger.exception("Could not create file link for material %s", material_id)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return RedirectResponse(url=signed_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)


@router.post("/api/materials/{material_id}/like")
async def like_material(
    material_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_user),
):
    require_same_origin(request)
    material_exists = await db.scalar(
        select(Material.id)
        .join(Course, Material.course_id == Course.id)
        .where(
            Material.id == material_id,
            Material.is_approved.is_(True),
            Material.university_id == Course.university_id,
        )
    )
    if material_exists is None:
        raise HTTPException(status_code=404, detail="Material not found")

    statement = (
        insert(MaterialLike)
        .values(material_id=material_id, profile_id=current_user.profile.id)
        .on_conflict_do_nothing(constraint="uq_material_like_material_profile")
    )
    await db.execute(statement)
    await db.commit()
    count = await db.scalar(
        select(func.count(MaterialLike.id)).where(
            MaterialLike.material_id == material_id
        )
    )
    return JSONResponse({"liked": True, "like_count": count or 0})


@router.delete("/api/materials/{material_id}/like")
async def unlike_material(
    material_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_user),
):
    require_same_origin(request)
    material_exists = await db.scalar(
        select(Material.id)
        .join(Course, Material.course_id == Course.id)
        .where(
            Material.id == material_id,
            Material.is_approved.is_(True),
            Material.university_id == Course.university_id,
        )
    )
    if material_exists is None:
        raise HTTPException(status_code=404, detail="Material not found")
    await db.execute(
        delete(MaterialLike).where(
            MaterialLike.material_id == material_id,
            MaterialLike.profile_id == current_user.profile.id,
        )
    )
    await db.commit()
    count = await db.scalar(
        select(func.count(MaterialLike.id)).where(
            MaterialLike.material_id == material_id
        )
    )
    return JSONResponse({"liked": False, "like_count": count or 0})


@router.get("/my/materials", response_class=HTMLResponse)
async def my_materials_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_user),
):
    stmt = (
        _material_query(current_user.profile)
        .join(Course, Material.course_id == Course.id)
        .where(Material.uploader_id == current_user.profile.id)
        .where(Material.university_id == Course.university_id)
        .order_by(Material.created_at.desc())
    )
    materials = _material_rows(await db.execute(stmt.limit(200)))
    return templates.TemplateResponse(
        request=request,
        name="pages/my_materials.html",
        context={
            "materials": materials,
            "current_user": current_user.profile,
            "current_user_image": current_user.image_url,
        },
    )


@router.get("/materials/{material_id}/edit", response_class=HTMLResponse)
async def edit_material_page(
    material_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_user),
):
    material = await db.scalar(
        select(Material)
        .where(
            Material.id == material_id,
            Material.uploader_id == current_user.profile.id,
        )
        .options(selectinload(Material.course).selectinload(Course.university))
    )
    if material is None:
        raise HTTPException(status_code=404, detail="Material not found")
    return templates.TemplateResponse(
        request=request,
        name="pages/material_edit.html",
        context={
            "material": material,
            "categories": MATERIAL_CATEGORIES,
            "current_user": current_user.profile,
        },
    )


@router.post("/materials/{material_id}/edit")
async def edit_material(
    material_id: int,
    request: Request,
    title: str = Form(..., max_length=255),
    description: str = Form("", max_length=5000),
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_user),
):
    require_same_origin(request)
    clean_title = title.strip()
    if not clean_title:
        raise HTTPException(status_code=422, detail="A material title is required.")
    material = await db.scalar(
        select(Material).where(
            Material.id == material_id,
            Material.uploader_id == current_user.profile.id,
        )
    )
    if material is None:
        raise HTTPException(status_code=404, detail="Material not found")
    material.title = clean_title
    material.description = description.strip() or None
    await db.commit()
    return RedirectResponse(
        url=f"/materials/{material_id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/materials/{material_id}/delete")
async def delete_material(
    material_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_user),
):
    require_same_origin(request)
    material = await db.scalar(
        select(Material).where(
            Material.id == material_id,
            Material.uploader_id == current_user.profile.id,
        )
    )
    if material is None:
        raise HTTPException(status_code=404, detail="Material not found")
    object_key = material.object_key
    await db.delete(material)
    await db.commit()
    try:
        await delete_object(object_key)
    except StorageError as exc:
        logger.exception("Material %s deleted but object cleanup failed", material_id)
        raise HTTPException(
            status_code=502,
            detail="The material was deleted, but its stored file could not be removed.",
        ) from exc
    return RedirectResponse(
        url="/my/materials",
        status_code=status.HTTP_303_SEE_OTHER,
    )

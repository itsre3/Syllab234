from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models import University, Faculty
from app.templates_config import templates

router = APIRouter()

@router.get("/universities", response_class=HTMLResponse)
async def universities_page(request: Request, db: AsyncSession = Depends(get_db)):
    stmt = select(University).order_by(University.name)
    universities = (await db.scalars(stmt)).all()

    return templates.TemplateResponse(
        request=request,
        name="pages/universities.html",
        context={"universities": universities}
    )

@router.get("/universities/{university_id}", response_class=HTMLResponse)
async def university_page(
    university_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    stmt = (
        select(University)
        .options(
            selectinload(University.faculties)
            .selectinload(Faculty.departments)
        )
        .where(University.id == university_id)
    )

    university = await db.scalar(stmt)

    if not university:
        raise HTTPException(status_code=404, detail="University not found")

    return templates.TemplateResponse(
        request=request,
        name="pages/university.html",
        context={"university": university}
    )
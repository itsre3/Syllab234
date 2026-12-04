from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.services.search import search_academics

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/search")
async def search_page(
    request: Request,
    q: str = "",
    category: str = "all",
    university_id: int | None = None,
    db: AsyncSession = Depends(get_db)
):
    results = await search_academics(db, q, category, university_id)

    return templates.TemplateResponse(
        request=request,
        name="pages/search.html",
        context={
            "query": q,
            "category": category,
            "university_id": university_id,
            "results": results
        }
    )
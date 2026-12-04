from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates
from app.config import settings

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

@router.get("/")
async def homepage(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="pages/home.html",
        context={"app_name": settings.APP_NAME}
    )
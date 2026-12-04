from .web import router as web_router
from .search import router as search_router
from .university import router as university_router
from .materials import router as materials_router
from fastapi import APIRouter

router = APIRouter()
router.include_router(web_router)
router.include_router(search_router, tags=["search"])
router.include_router(university_router, tags=["universities"])
router.include_router(materials_router, tags=["materials"])
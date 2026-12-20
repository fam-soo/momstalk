from fastapi import APIRouter

from app.api.v1 import auth, posts, schools, dm, admin, academies, notifications, saju

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(schools.router)
api_router.include_router(posts.router)
api_router.include_router(dm.router)
api_router.include_router(admin.router)
api_router.include_router(academies.router)
api_router.include_router(notifications.router)
api_router.include_router(saju.router)  # SAJU_ENABLED=false면 전부 404

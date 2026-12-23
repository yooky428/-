from fastapi import APIRouter

from app.api.v1.endpoints import health
from app.modules.accounts.router import router as accounts_router
from app.modules.auth.router import router as auth_router
from app.modules.avatars.router import router as avatars_router
from app.modules.documents.router import router as documents_router
from app.modules.feedback.router import router as feedback_router
from app.modules.history.router import router as history_router
from app.modules.home.router import router as home_router
from app.modules.knowledge.router import router as knowledge_router
from app.modules.notifications.router import router as notifications_router
from app.modules.qa.router import router as qa_router
from app.modules.search.router import router as search_router
from app.modules.tickets.router import router as tickets_router

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth_router)
api_router.include_router(avatars_router)
api_router.include_router(accounts_router)
api_router.include_router(knowledge_router)
api_router.include_router(documents_router)
api_router.include_router(qa_router)
api_router.include_router(search_router)
api_router.include_router(tickets_router)
api_router.include_router(notifications_router)
api_router.include_router(history_router)
api_router.include_router(feedback_router)
api_router.include_router(home_router)

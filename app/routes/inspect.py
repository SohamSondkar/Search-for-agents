"""POST /inspect: outline of a page, without its text."""
from fastapi import APIRouter

from app.routes.contract import ContractRequest
from app.services.pages import get_page
from app.services.slices import outline, warnings_for

router = APIRouter()


class InspectRequest(ContractRequest):
    query: str


@router.post("/inspect")
async def inspect(request: InspectRequest) -> dict:
    page = await get_page(request.url)
    return {"outline": outline(page, request.query) if page.access == "ok" else [],
            "warnings": warnings_for(page, page.sections)}

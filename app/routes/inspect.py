"""POST /inspect: outline of a page, without its text."""
from fastapi import APIRouter

from app.schemas.models import InspectRequest, InspectResponse
from app.services.limits import inspect_response
from app.services.pages import get_page
from app.services.slices import outline, page_warnings

router = APIRouter()


@router.post("/inspect", response_model=InspectResponse)
async def inspect(request: InspectRequest) -> InspectResponse:
    page = await get_page(request.url, request.account)
    return inspect_response(
        outline(page, request.query) if page.access == "ok" else [],
        page_warnings(page))

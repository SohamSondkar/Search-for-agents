"""POST /open: the content of one slice."""
from fastapi import APIRouter

from app.routes.contract import ApiError, ContractRequest
from app.services.pages import get_page
from app.services.slices import kind, warnings_for

router = APIRouter()


class OpenRequest(ContractRequest):
    slice_id: str


@router.post("/open")
async def open_slice(request: OpenRequest) -> dict:
    page = await get_page(request.url)
    if page.access != "ok":
        status = 404 if page.access == "not_found" else 502
        raise ApiError(status, page.access, page.error or "Page is not readable.")
    section = next((s for s in page.sections if s.id == request.slice_id and s.text), None)
    if section is None:
        raise ApiError(404, "not_found", "No such slice.")
    return {"slice_id": section.id, "kind": kind(section), "content": section.text,
            "date": page.updated[:10] if page.updated else None,
            "warnings": warnings_for(page, [section])}

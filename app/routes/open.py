"""POST /open: the content of one slice."""
from fastapi import APIRouter

from app.routes.contract import ApiError, ContractRequest
from app.services.pages import get_page
from app.services.slices import page_slices, slice_warnings

router = APIRouter()


class OpenRequest(ContractRequest):
    slice_id: str


@router.post("/open")
async def open_slice(request: OpenRequest) -> dict:
    page = await get_page(request.url)
    if page.access != "ok":
        status = 404 if page.access == "not_found" else 502
        raise ApiError(status, page.access, page.error or "Page is not readable.")
    item = next((s for s in page_slices(page) if s.slice_id == request.slice_id), None)
    if item is None:
        raise ApiError(404, "not_found", "No such slice.")
    return {"slice_id": item.slice_id, "kind": item.kind, "content": item.content,
            "date": page.updated[:10] if page.updated else None,
            "warnings": slice_warnings(item)}

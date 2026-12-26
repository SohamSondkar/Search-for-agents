"""POST /open: the content of one slice."""
from datetime import date

from fastapi import APIRouter

from app.routes.contract import ApiError, ContractRequest
from app.schemas.models import OpenResponse
from app.services.pages import get_page
from app.services.slices import page_slices, slice_warnings

router = APIRouter()


class OpenRequest(ContractRequest):
    slice_id: str


def _date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text[:10]) if text else None
    except ValueError:
        return None


@router.post("/open", response_model=OpenResponse)
async def open_slice(request: OpenRequest) -> dict:
    page = await get_page(request.url)
    if page.access != "ok":
        status = 404 if page.access == "not_found" else 502
        code = {"blocked": "blocked", "login_required": "blocked",
                "not_found": "not_found", "unsupported": "unsupported"}.get(page.access, "internal")
        raise ApiError(status, code, page.error or "Page is not readable.")
    item = next((s for s in page_slices(page) if s.slice_id == request.slice_id), None)
    if item is None:
        raise ApiError(404, "not_found", "No such slice.")
    return {"slice_id": item.slice_id, "kind": item.kind, "content": item.content,
            "date": _date(page.updated),
            "warnings": slice_warnings(item)}

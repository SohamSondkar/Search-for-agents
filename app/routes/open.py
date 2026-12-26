"""POST /open: the content of one slice."""
from fastapi import APIRouter

from app.routes.contract import ApiError
from app.schemas.models import OpenRequest, OpenResponse, WarningItem
from app.services.limits import open_response
from app.services.pages import get_page
from app.services.slices import page_slices, slice_warnings

router = APIRouter()

# page.access -> (HTTP status, contract error code)
_ERRORS = {"not_found": (404, "not_found"), "blocked": (502, "blocked"),
           "unsupported": (502, "unsupported"),
           "timeout": (502, "internal"), "error": (502, "internal")}


@router.post("/open", response_model=OpenResponse)
async def open_slice(request: OpenRequest) -> OpenResponse:
    page = await get_page(request.url, request.account)
    if page.access == "login_required":
        return OpenResponse(
            slice_id=request.slice_id, kind="section", content="",
            warnings=[WarningItem(code="login_required",
                                  detail="Authentication could not be completed.")])
    if page.access != "ok":
        status, code = _ERRORS[page.access]
        raise ApiError(status, code, page.error or f"Page is not readable: {page.access}")
    item = next((s for s in page_slices(page) if s.slice_id == request.slice_id), None)
    if item is None:
        raise ApiError(404, "not_found", "No such slice.")
    return open_response(OpenResponse(
        slice_id=item.slice_id, kind=item.kind, content=item.content,
        date=page.updated, warnings=slice_warnings(item)))

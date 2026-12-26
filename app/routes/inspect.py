"""POST /inspect: return a page outline without the full text."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.pages import get_page
from app.utils.url_safety import UnsafeURLError

PREVIEW_CHARS = 160
router = APIRouter()


class InspectRequest(BaseModel):
    url: str


@router.post("/inspect")
async def inspect(request: InspectRequest) -> dict:
    try:
        page = await get_page(request.url)
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result = page.model_dump(include={"url", "access", "rendered", "title",
                                      "updated", "version", "error"})
    result["sections"] = [
        {"id": s.id, "heading": s.heading, "level": s.level, "chars": len(s.text),
         "preview": " ".join(s.text.split())[:PREVIEW_CHARS]}
        for s in page.sections
    ]
    return result

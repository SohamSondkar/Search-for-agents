"""POST /open: return the passages of a page that answer a need."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.extraction_placeholder import extract
from app.services.pages import get_page
from app.utils.url_safety import UnsafeURLError

router = APIRouter()


class OpenRequest(BaseModel):
    url: str
    need: str = Field(min_length=1)
    section_ids: list[str] = Field(default_factory=list)  # empty = whole page
    max_chars: int = Field(default=2000, gt=0, le=20000)


@router.post("/open")
async def open_page(request: OpenRequest) -> dict:
    try:
        page = await get_page(request.url)
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    warnings, evidence = [], []
    if page.access != "ok":
        warnings.append(f"Page not readable ({page.access}): {page.error or 'no details'}")
    else:
        if request.section_ids:
            known = {s.id for s in page.sections}
            unknown = [i for i in request.section_ids if i not in known]
            if unknown:
                warnings.append(f"Unknown section_ids: {', '.join(unknown)}")
            wanted = [s for s in page.sections if s.id in request.section_ids]
            page = page.model_copy(update={"sections": wanted})
        evidence = await extract(page, request.need, request.max_chars)

    return {"url": page.url, "retrieved_at": page.retrieved_at, "warnings": warnings,
            "evidence": [item.model_dump() for item in evidence]}

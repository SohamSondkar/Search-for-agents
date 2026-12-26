"""Keep serialized JSON replies within the contract's byte limits."""
from app.config import settings
from app.schemas.models import (InspectResponse, OpenResponse, OutlineSlice,
                                WarningItem)

MAX_SLICES = 150  # the contract allows 200


def size(response) -> int:
    """Bytes of the compact UTF-8 JSON that FastAPI sends."""
    return len(response.model_dump_json().encode("utf-8"))


def _partial(detail: str) -> WarningItem:
    return WarningItem(code="partial", detail=detail)


def inspect_response(outline: list[OutlineSlice],
                     warnings: list[WarningItem]) -> InspectResponse:
    """Drop the lowest-ranked entries until the reply fits, and say so."""
    kept = outline[:MAX_SLICES]
    while True:
        extra = [_partial("Outline was shortened to fit the response limits.")
                 ] if len(kept) < len(outline) else []
        response = InspectResponse(outline=kept, warnings=warnings + extra)
        if not kept or size(response) <= settings.FIND_INSPECT_MAX_BYTES:
            return response
        kept = kept[:-1]


def open_response(response: OpenResponse) -> OpenResponse:
    """If too large, limit warnings first, then cut the end of the content."""
    limit = settings.OPEN_MAX_BYTES
    if size(response) <= limit:
        return response
    note = _partial("Reply was shortened to fit the size limit.")
    unique = {(w.code, w.detail): w for w in response.warnings}
    warnings = list(unique.values())[:20] + [note]
    content, low, high = response.content, 0, len(response.content)
    while low < high:  # longest prefix that fits
        middle = (low + high + 1) // 2
        trial = response.model_copy(
            update={"content": content[:middle], "warnings": warnings})
        if size(trial) <= limit:
            low = middle
        else:
            high = middle - 1
    return response.model_copy(update={"content": content[:low], "warnings": warnings})

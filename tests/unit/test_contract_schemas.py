"""Unit tests for the shared agent-search/1 Pydantic contract models."""

import pytest
from pydantic import ValidationError

from app.schemas.models import (
    AccountCredentials,
    FindRequest,
    FindResponse,
    FindResultItem,
    FreshnessFilter,
    InspectRequest,
    InspectResponse,
    OpenRequest,
    OutlineSlice,
    SourceHint,
    WarningItem,
)


def test_valid_request_models():
    find_req = FindRequest(
        contract="agent-search/1",
        query="Pine Harbor ferry weekend schedule",
        role=None,
        freshness=FreshnessFilter(max_age_days=30),
        source=SourceHint(search_url="https://example.org/search"),
    )
    inspect_req = InspectRequest(
        contract="agent-search/1",
        url="https://example.org/ferry",
        query="Pine Harbor ferry weekend schedule",
    )
    open_req = OpenRequest(
        contract="agent-search/1",
        url="https://example.org/ferry",
        slice_id="weekends",
    )

    assert find_req.contract == "agent-search/1"
    assert inspect_req.contract == "agent-search/1"
    assert open_req.contract == "agent-search/1"


@pytest.mark.parametrize(
    ("model_cls", "kwargs"),
    [
        (FindRequest, {"query": "ferry"}),
        (InspectRequest, {"url": "https://example.org/ferry", "query": "ferry"}),
        (OpenRequest, {"url": "https://example.org/ferry", "slice_id": "s1"}),
    ],
)
def test_rejects_invalid_contract_version(model_cls, kwargs):
    with pytest.raises(ValidationError):
        model_cls(contract="agent-search/2", **kwargs)


def test_find_response_rejects_more_than_10_results():
    item = FindResultItem(
        url="https://example.org/ferry",
        title="Pine Harbor ferry",
        date="2026-12-26",
        trust=0.9,
        why="Lists weekend departures.",
    )
    assert len(FindResponse(results=[item] * 10).results) == 10

    with pytest.raises(ValidationError):
        FindResponse(results=[item] * 11)


def test_inspect_response_rejects_more_than_200_outline_slices():
    slice_item = OutlineSlice(
        slice_id="s1",
        kind="section",
        title="Introduction",
        tokens=12,
    )
    assert len(InspectResponse(outline=[slice_item] * 200, warnings=[]).outline) == 200

    with pytest.raises(ValidationError):
        InspectResponse(outline=[slice_item] * 201, warnings=[])


@pytest.mark.parametrize("kind", ["section", "table", "chart"])
def test_outline_slice_accepts_valid_kinds(kind):
    item = OutlineSlice(slice_id="s1", kind=kind, title="Section", tokens=0)
    assert item.kind == kind


@pytest.mark.parametrize("invalid_kind", ["text", "hidden", "image"])
def test_outline_slice_rejects_invalid_kinds(invalid_kind):
    with pytest.raises(ValidationError):
        OutlineSlice(slice_id="s1", kind=invalid_kind, title="Section", tokens=10)


def test_outline_slice_rejects_negative_tokens():
    with pytest.raises(ValidationError):
        OutlineSlice(slice_id="s1", kind="section", title="Section", tokens=-1)


@pytest.mark.parametrize(
    "code",
    ["login_required", "not_found", "outdated", "injection", "partial", "other"],
)
def test_warning_item_accepts_valid_codes_and_300_char_detail(code):
    warning = WarningItem(code=code, detail="x" * 300)
    assert warning.code == code
    assert len(warning.detail) == 300


@pytest.mark.parametrize("invalid_code", ["hidden_text", "injection_risk", "blocked"])
def test_warning_item_rejects_invalid_codes(invalid_code):
    with pytest.raises(ValidationError):
        WarningItem(code=invalid_code, detail="warning")


def test_warning_item_rejects_detail_over_300_chars():
    with pytest.raises(ValidationError):
        WarningItem(code="injection", detail="x" * 301)


@pytest.mark.parametrize("bad_trust", [-0.01, 1.01])
def test_find_result_item_rejects_out_of_bounds_trust(bad_trust):
    with pytest.raises(ValidationError):
        FindResultItem(
            url="https://example.org/ferry",
            title="Ferry",
            trust=bad_trust,
            why="Reason",
        )


def test_find_result_item_rejects_why_over_300_chars():
    with pytest.raises(ValidationError):
        FindResultItem(
            url="https://example.org/ferry",
            title="Ferry",
            trust=0.5,
            why="x" * 301,
        )


@pytest.mark.parametrize("bad_slice_id", ["", "a" * 201])
def test_open_request_rejects_invalid_slice_id_length(bad_slice_id):
    with pytest.raises(ValidationError):
        OpenRequest(
            contract="agent-search/1",
            url="https://example.org/ferry",
            slice_id=bad_slice_id,
        )


def test_account_credentials_repr_redacts_secrets():
    creds = AccountCredentials(
        username="agent",
        password="super-secret-password",
        login_url="https://example.org/login",
        cookie="session=super-secret-cookie",
    )
    rendered = repr(creds)
    assert "super-secret-password" not in rendered
    assert "super-secret-cookie" not in rendered
    assert "agent" in rendered


def test_valid_account_credentials_accepted_in_all_requests():
    creds = AccountCredentials(
        username="agent",
        password="pw",
        login_url="https://example.org/login",
        cookie="sid=123",
    )
    find_req = FindRequest(contract="agent-search/1", query="ferry", account=creds)
    inspect_req = InspectRequest(
        contract="agent-search/1",
        url="https://example.org/ferry",
        query="ferry",
        account=creds,
    )
    open_req = OpenRequest(
        contract="agent-search/1",
        url="https://example.org/ferry",
        slice_id="s1",
        account=creds,
    )

    assert find_req.account == creds
    assert inspect_req.account == creds
    assert open_req.account == creds

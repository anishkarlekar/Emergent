"""MongoDB models and helpers."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any, List, Optional

from bson import ObjectId
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _coerce_object_id(v: Any) -> str:
    if isinstance(v, ObjectId):
        return str(v)
    return str(v)


PyObjectId = Annotated[str, BeforeValidator(_coerce_object_id)]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BaseDocument(BaseModel):
    model_config = ConfigDict(populate_by_name=True, arbitrary_types_allowed=True)

    id: Optional[PyObjectId] = Field(default=None, alias="_id")

    @classmethod
    def from_mongo(cls, doc: dict | None):
        if doc is None:
            return None
        return cls(**doc)

    def to_mongo(self) -> dict:
        d = self.model_dump(by_alias=True, exclude_none=True)
        if "_id" in d and d["_id"] is None:
            del d["_id"]
        return d


# ---- Domain models ----------------------------------------------------------


class KeywordSet(BaseDocument):
    name: str
    keywords: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utcnow)


class WatchlistCompany(BaseModel):
    name: str
    bse_code: Optional[str] = None
    nse_symbol: Optional[str] = None


class Watchlist(BaseDocument):
    name: str
    companies: List[WatchlistCompany] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utcnow)


class FilingMatch(BaseModel):
    company_name: str
    scrip_code: Optional[str] = None
    nse_symbol: Optional[str] = None
    headline: str
    filing_date: Optional[str] = None
    pdf_url: Optional[str] = None
    matched_keywords: List[str] = Field(default_factory=list)
    snippet: Optional[str] = None
    source: str  # "BSE" or "NSE_INSIDER"
    in_watchlist: bool = False
    watchlist_names: List[str] = Field(default_factory=list)


class Scan(BaseDocument):
    name: Optional[str] = None
    source: str  # "BSE" or "NSE_INSIDER"
    from_date: str  # ISO YYYY-MM-DD
    to_date: str
    keywords: List[str] = Field(default_factory=list)
    scan_pdf_content: bool = True
    watchlist_ids: List[str] = Field(default_factory=list)
    status: str = "queued"  # queued, running, completed, cancelled, error
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: Optional[datetime] = None
    total_filings: int = 0
    processed_filings: int = 0
    matches_count: int = 0
    current_activity: str = ""
    error: Optional[str] = None
    matches: List[FilingMatch] = Field(default_factory=list)

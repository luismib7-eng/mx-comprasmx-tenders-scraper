"""Pydantic v2 models: Actor input and flat output item (one ComprasMX procurement procedure)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProcedureCategory(str, Enum):
    LICITACION_PUBLICA = "Licitación Pública"
    INVITACION = "Invitación a cuando menos tres personas"
    ADJUDICACION_DIRECTA = "Adjudicación Directa"


class StatusFilter(str, Enum):
    ACTIVE = "active"
    ALL = "all"


class SortBy(str, Enum):
    PUBLICATION_DESC = "publication_desc"
    DEADLINE_ASC = "deadline_asc"


class ActorInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    keywords: list[str] = Field(default_factory=list)
    cucop_codes: list[str] = Field(default_factory=list, alias="cucopCodes")
    procedure_types: list[ProcedureCategory] = Field(default_factory=list, alias="procedureTypes")
    status: StatusFilter = StatusFilter.ACTIVE
    max_results: int = Field(default=50, alias="maxResults", ge=1, le=10000)
    include_drafts: bool = Field(default=False, alias="includeDrafts")
    year: int | None = Field(default=None, ge=2025, le=2100)
    sort_by: SortBy = Field(default=SortBy.PUBLICATION_DESC, alias="sortBy")
    force_refresh: bool = Field(default=False, alias="forceRefresh")

    @field_validator("keywords", mode="before")
    @classmethod
    def _clean_keywords(cls, v: object) -> object:
        if isinstance(v, str):
            v = [v]
        if isinstance(v, list):
            return [s.strip() for s in v if isinstance(s, str) and s.strip()]
        return v

    @field_validator("cucop_codes", mode="before")
    @classmethod
    def _clean_cucop(cls, v: object) -> object:
        if isinstance(v, (str, int)):
            v = [v]
        if not isinstance(v, list):
            return v
        out: list[str] = []
        for raw in v:
            digits = "".join(ch for ch in str(raw) if ch.isdigit())
            if not digits:
                continue
            if len(digits) > 9:
                raise ValueError(f"cucopCodes: '{raw}' is not a CUCoP code (expected up to 9 digits, e.g. '33901' or '21101001')")
            out.append(digits)
        return out

    @field_validator("procedure_types", mode="before")
    @classmethod
    def _procedure_aliases(cls, v: object) -> object:
        """Accept the official labels plus accent/case-insensitive variants (agents often drop accents)."""
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, list):
            return v
        from .scraper import fold  # local import: avoid a cycle at module load

        aliases = {fold(c.value): c for c in ProcedureCategory}
        aliases |= {"licitacion": ProcedureCategory.LICITACION_PUBLICA, "invitacion": ProcedureCategory.INVITACION,
                    "adjudicacion": ProcedureCategory.ADJUDICACION_DIRECTA, "itp": ProcedureCategory.INVITACION}
        out = []
        for item in v:
            if isinstance(item, ProcedureCategory):
                out.append(item)
                continue
            key = fold(str(item))
            if key not in aliases:
                raise ValueError(f"procedureTypes: unknown value '{item}'. Use one of: {[c.value for c in ProcedureCategory]}")
            out.append(aliases[key])
        return out


class Tender(BaseModel):
    """One public procurement procedure (procedimiento de contratación) published on ComprasMX. Flat, MCP-friendly."""

    tender_id: str
    expediente_code: str
    title: str
    description: str | None
    buying_entity: str
    buying_entity_acronym: str | None
    buying_unit: str | None
    government_level: str | None  # APF (federal) | GEM (state/municipal entity using federal funds)
    state: str | None
    procedure_type: str
    procedure_category: str | None
    procedure_character: str | None
    contract_type: str | None
    record_type: str  # "procedure" | "call_draft" (proyecto de convocatoria)
    cucop_codes: list[str]
    status: str
    publication_date: str | None
    clarification_meeting_date: str | None
    submission_deadline: str | None
    award_date: str | None
    estimated_amount: float | None = None
    currency: str | None = None
    source_url: str
    scraped_at: str

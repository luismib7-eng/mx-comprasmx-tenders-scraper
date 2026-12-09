"""Offline tests use 30 real rows of Expedientes_ComprasMX_2026.csv (captured 2026-12-09, Latin-1, original
quoting and embedded newlines; operator name/e-mail columns blanked). They cover every active status, finished
statuses (ADJUDICADO, DESIERTO, CANCELADO, SUSPENDIDO, EXPIRADO, FINALIZADO), call drafts, multi-partida rows,
federal (APF) and state (GEM) buyers, and a row without publication date.

Live tests (`pytest -m live`) download the full ~100 MB file (run them on a machine that can reach .gob.mx)."""

from __future__ import annotations

import gzip
import io
import time
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from src.models import ActorInput, ProcedureCategory, Tender
from src.scraper import (
    CSV_URL_TEMPLATE,
    MX_TZ,
    SLIM_COLUMNS,
    SourceFormatError,
    cache_keys,
    fold,
    iter_csv_rows,
    iter_slim,
    load_year,
    make_client,
    normalize_keyword,
    parse_mx_datetime,
    procedure_category,
    select_tenders,
    slim_gzip,
    split_partidas,
    years_for,
)

FIX = Path(__file__).parent / "fixtures" / "expedientes_sample.csv"
NOW = datetime(2026, 12, 9, 13, 50, tzinfo=MX_TZ)


def rows():
    with FIX.open("r", encoding="latin-1", newline="") as fh:
        return list(iter_csv_rows(fh))


def run(**kw):
    return select_tenders(rows(), ActorInput.model_validate(kw), now=NOW, scraped_at=NOW.isoformat())


def ids(tenders):
    return [t.tender_id for t in tenders]


# --------------------------------------------------------------------------- parsing


def test_fixture_parses_with_embedded_newlines_and_latin1():
    rs = rows()
    assert len(rs) == 30
    toner = next(r for r in rs if r["Número de procedimiento/proyecto"] == "IA-70-042-911048970-N-39-2026")
    assert "\n\n35 PIEZAS" in toner["Descripción anuncio"]
    assert rs[0]["Título del expediente"].startswith("CONTRATACIÓN DEL SERVICIO")  # accents decoded


def test_full_mapping_of_one_record():
    tenders, _ = run(keywords=["telepeaje"], maxResults=5)
    assert len(tenders) == 1
    t = tenders[0]
    assert t.model_dump() == {
        "tender_id": "LA-09-J0U-009J0U996-N-34-2026",
        "expediente_code": "E-2026-00129434",
        "title": "CONTRATACIÓN DEL SERVICIO DE SUMINISTRO E INSTALACIÓN DE MATERIALES IMPRESOS",
        "description": "LA-09-J0U-009J0U996-N-34-2026, PARA LA CONTRATACIÓN DEL SERVICIO DE SUMINISTRO E INSTALACIÓN DE "
                       "MATERIALES IMPRESOS PARA CARRILES EXCLUSIVOS DE TELEPEAJE DE LA UNIDAD REGIONAL SALTILLO DE CAPUFE.",
        "buying_entity": "CAMINOS Y PUENTES FEDERALES DE INGRESOS Y SERVICIOS CONEXOS",
        "buying_entity_acronym": "CAPUFE",
        "buying_unit": "SUBGERENCIA ADMINISTRATIVA, UNIDAD REGIONAL SALTILLO",
        "government_level": "APF",
        "state": "COAHUILA DE ZARAGOZA",
        "procedure_type": "LICITACIÓN PÚBLICA",
        "procedure_category": "Licitación Pública",
        "procedure_character": "NACIONAL",
        "contract_type": "SERVICIOS",
        "record_type": "procedure",
        "cucop_codes": ["33602"],
        "status": "VIGENTE",
        "publication_date": "2026-12-03T10:54:51-06:00",
        "clarification_meeting_date": "2026-12-07T13:00:00-06:00",
        "submission_deadline": "2026-12-14T13:00:00-06:00",
        "award_date": "2026-12-17T13:00:00-06:00",
        "estimated_amount": None,
        "currency": None,
        "source_url": "https://comprasmx.buengobierno.gob.mx/sitiopublico/#/sitiopublico/detalle/"
                      "b1a47b2781684b04a6bfe333e607b4a7/procedimiento",
        "scraped_at": "2026-12-09T13:50:00-06:00",
    }


def test_helpers():
    assert split_partidas("24601, 24701, 24601") == ["24601", "24701"]
    assert split_partidas("") == []
    assert parse_mx_datetime("2026-12-14 13:00:00").isoformat() == "2026-12-14T13:00:00-06:00"
    assert parse_mx_datetime("") is None and parse_mx_datetime("n/a") is None
    assert fold("  Licitación   PÚBLICA ") == "licitacion publica"
    assert procedure_category("ADJUDICACIÓN DIRECTA SIN SOLICITUD DE COTIZACIÓN") is ProcedureCategory.ADJUDICACION_DIRECTA
    assert procedure_category("LICITACIÓN PÚBLICA (CONCURSO)") is ProcedureCategory.LICITACION_PUBLICA
    assert procedure_category("CONTRATO ESPECÍFICO DERIVADO DE ACUERDO MARCO") is None


def test_missing_columns_raise():
    with pytest.raises(SourceFormatError):
        list(iter_csv_rows(io.StringIO("a,b\n1,2\n")))


# --------------------------------------------------------------------------- status filter


def test_active_default_excludes_closed_expired_and_drafts():
    tenders, total = run(maxResults=100)
    statuses = {t.status for t in tenders}
    assert statuses <= {"VIGENTE", "EN ACLARACIONES", "EN REPREGUNTAS", "PENDIENTE DE APERTURA"}
    got = set(ids(tenders))
    # deadline already passed on 2026-12-09 13:50 -> excluded even though the daily snapshot says VIGENTE
    assert "LA-50-GYR-050GYR005-N-10-2027" not in got  # apertura 2026-12-09 11:00
    assert "IA-48-L8P-048L8P001-N-114-2026" not in got  # apertura 2026-12-09 11:00
    assert "LA-80-U88-921002997-N-29-2026" in got  # apertura 2026-12-09 14:30 (still open)
    assert "LA-07-110-007000999-N-53-2027" not in got  # EN APERTURA: proposals already opened
    assert "IA-70-042-911048970-N-39-2026" not in got  # PENDIENTE DE APERTURA but deadline 2026-12-08
    assert not any(t.record_type == "call_draft" for t in tenders)
    assert total == len(tenders) == 15


def test_active_includes_each_open_status():
    got = {t.status: t.tender_id for t in run(maxResults=100)[0]}
    assert got["EN ACLARACIONES"] == "LA-85-X02-926001991-N-18-2026"
    assert got["EN REPREGUNTAS"] == "LA-50-GYR-050GYR033-N-135-2026"


def test_include_drafts():
    tenders, _ = run(includeDrafts=True, maxResults=100)
    drafts = [t for t in tenders if t.record_type == "call_draft"]
    assert {t.tender_id for t in drafts} == {"PC-2026-00002305", "PC-2026-00002312"}
    assert all(t.submission_deadline is None for t in drafts)


def test_status_all_returns_every_status():
    tenders, total = run(status="all", includeDrafts=True, maxResults=100)
    assert total == 30
    assert {"ADJUDICADO", "DESIERTO", "CANCELADO", "SUSPENDIDO", "EXPIRADO", "FINALIZADO", "EN APERTURA"} <= {
        t.status for t in tenders}
    no_pub = next(t for t in tenders if t.tender_id == "EP-55-500-055500001-N-10-2026")
    assert no_pub.publication_date is None
    assert tenders[-1].tender_id == "EP-55-500-055500001-N-10-2026"  # null publication sorts last


# --------------------------------------------------------------------------- other filters


def test_keywords_accent_and_case_insensitive_or_logic():
    a = ids(run(keywords=["hemodiálisis"], includeDrafts=True)[0])
    b = ids(run(keywords=["HEMODIALISIS"], includeDrafts=True)[0])
    assert a == b == ["PC-2026-00002312"]
    both = ids(run(keywords=["telepeaje", "planta de emergencia"])[0])
    assert set(both) == {"LA-09-J0U-009J0U996-N-34-2026", "LA-85-X02-926001991-N-18-2026"}


def test_keyword_servicios():
    tenders, total = run(keywords=["servicios"], maxResults=100)
    assert total == 6 and all("servicio" in fold(t.title + " " + (t.description or "")) for t in tenders)
    assert normalize_keyword("Adquisiciones  de Servicios") == "adquisicion de servicio"


def test_keyword_not_found():
    tenders, total = run(keywords=["zzz-no-existe-xyz"])
    assert tenders == [] and total == 0


def test_cucop_full_code_prefix_and_generic():
    assert ids(run(cucopCodes=["33602001"])[0]) == ["LA-09-J0U-009J0U996-N-34-2026"]  # full CUCoP -> partida 33602
    assert ids(run(cucopCodes=["33602-0001"])[0]) == ["LA-09-J0U-009J0U996-N-34-2026"]  # catalogue "CUCoP +" form
    multi = set(ids(run(cucopCodes=["56201"], maxResults=100)[0]))  # matches inside multi-partida rows
    assert multi == {"LA-67-018-908040998-N-15-2026", "LA-80-U88-921002997-N-29-2026"}
    generic = set(ids(run(cucopCodes=["562"], maxResults=100)[0]))
    assert "LA-67-018-908040998-N-15-2026" in generic


def test_procedure_types():
    tenders, _ = run(procedureTypes=["Invitación a cuando menos tres personas"], maxResults=100)
    assert tenders and all(t.procedure_type == "INVITACIÓN A CUANDO MENOS TRES PERSONAS" for t in tenders)
    adj, _ = run(procedureTypes=["adjudicacion directa"], status="all")
    assert ids(adj) == ["AA-13-KDN-013KDN001-N-323-2026"]
    with pytest.raises(ValueError):
        ActorInput.model_validate({"procedureTypes": ["Subasta"]})


def test_max_results_and_sorting():
    newest = run(maxResults=3)[0]
    assert ids(newest)[0] == "IO-64-020-805018972-N-28-2026"  # published 2026-12-08 16:00
    pubs = [t.publication_date for t in newest]
    assert pubs == sorted(pubs, reverse=True) and len(newest) == 3
    soon = run(sortBy="deadline_asc", maxResults=3)[0]
    deadlines = [t.submission_deadline for t in soon]
    assert deadlines == sorted(deadlines) and deadlines[0] == "2026-12-09T14:30:00-06:00"


def test_input_defaults_and_validation():
    cfg = ActorInput.model_validate({})
    assert (cfg.status.value, cfg.max_results, cfg.keywords, cfg.cucop_codes) == ("active", 50, [], [])
    assert ActorInput.model_validate({"keywords": "  limpieza "}).keywords == ["limpieza"]
    with pytest.raises(ValueError):
        ActorInput.model_validate({"cucopCodes": ["1234567890123"]})
    with pytest.raises(ValueError):
        ActorInput.model_validate({"maxResults": 0})


def test_years_for():
    assert years_for(ActorInput(), NOW) == [2026]
    assert years_for(ActorInput(), datetime(2027, 1, 5, tzinfo=MX_TZ)) == [2027, 2026]
    assert years_for(ActorInput(status="all"), datetime(2027, 1, 5, tzinfo=MX_TZ)) == [2027]
    assert years_for(ActorInput(year=2025), NOW) == [2025]


def test_output_model_has_requested_fields():
    required = {"tender_id", "expediente_code", "title", "buying_entity", "procedure_type", "cucop_codes", "status",
                "publication_date", "clarification_meeting_date", "submission_deadline", "estimated_amount",
                "currency", "source_url", "scraped_at"}
    assert required <= set(Tender.model_fields)


# --------------------------------------------------------------------------- cache / download


def test_slim_gzip_roundtrip_drops_personal_columns(tmp_path):
    blob = slim_gzip(FIX)
    back = list(iter_slim(blob))
    assert len(back) == 30 and list(back[0].keys()) == SLIM_COLUMNS
    assert "Correo anuncio" not in back[0] and "Operador anuncio" not in back[0]
    assert back[0]["Título del expediente"] == rows()[0]["Título del expediente"]


class MemStore:
    def __init__(self):
        self.data = {}

    async def get_value(self, key, default_value=None):
        return self.data.get(key, default_value)

    async def set_value(self, key, value, content_type=None):
        self.data[key] = value


def _mock_client(calls, status=200):
    body = FIX.read_bytes()

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(status, content=body if status == 200 else b"", headers={"content-type": "text/csv"})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_load_year_network_then_cache_then_stale():
    store, calls = MemStore(), []
    async with _mock_client(calls) as client:
        blob, meta, origin = await load_year(store, client, 2026)
        assert origin == "network" and calls == [CSV_URL_TEMPLATE.format(year=2026)]
        assert meta["raw_bytes"] == FIX.stat().st_size and len(list(iter_slim(blob))) == 30
        _, _, origin2 = await load_year(store, client, 2026)
        assert origin2 == "cache" and len(calls) == 1
        _, _, origin3 = await load_year(store, client, 2026, force_refresh=True)
        assert origin3 == "network" and len(calls) == 2
    # expire cache + failing server -> stale cache used
    store.data[cache_keys(2026)[1]]["fetched_at"] = time.time() - 10 * 3600
    async with _mock_client(calls, status=503) as client:
        import src.scraper as s
        orig = s.download_to_file

        async def fast(client, url, dest, **kw):
            return await orig(client, url, dest, retries=1, base_delay=0.01)

        s.download_to_file = fast
        try:
            _, _, origin4 = await load_year(store, client, 2026)
        finally:
            s.download_to_file = orig
    assert origin4 == "stale-cache"


async def test_load_year_404_raises():
    async with _mock_client([], status=404) as client:
        with pytest.raises(FileNotFoundError):
            await load_year(None, client, 2031)


# --------------------------------------------------------------------------- live


@pytest.mark.live
async def test_live_full_csv_servicios():
    async with make_client() as client:
        blob, meta, origin = await load_year(None, client, datetime.now(MX_TZ).year)
    print(f"\nlive meta: {meta}")
    assert meta["raw_bytes"] > 10_000_000
    all_rows = list(iter_slim(blob))
    assert len(all_rows) > 50_000
    tenders, total = select_tenders(all_rows, ActorInput(keywords=["servicios"], maxResults=50))
    print(f"live: {total} active tenders match 'servicios'; first: {tenders[0].model_dump() if tenders else None}")
    assert 0 < len(tenders) <= 50 and total >= len(tenders)
    for t in tenders:
        assert t.source_url.startswith("https://comprasmx.buengobierno.gob.mx/sitiopublico/")
        assert t.status in {"VIGENTE", "EN ACLARACIONES", "EN REPREGUNTAS", "EN ATENCIÓN DE PREGUNTAS",
                            "PENDIENTE DE APERTURA", "EN OSD"}
        assert t.publication_date is None or t.publication_date.endswith("-06:00")


@pytest.mark.live
async def test_live_all_statuses_present():
    async with make_client() as client:
        blob, _, _ = await load_year(None, client, datetime.now(MX_TZ).year)
    statuses = {r["Estatus procedimiento"] for r in iter_slim(blob)}
    assert {"VIGENTE", "ADJUDICADO", "DESIERTO", "CANCELADO"} <= statuses
    assert select_tenders(iter_slim(blob), ActorInput(keywords=["zzz-no-existe-xyz"], status="all"))[1] == 0

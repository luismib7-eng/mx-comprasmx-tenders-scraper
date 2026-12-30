"""Apify orchestrator: input -> cached ComprasMX open-data CSV -> filtered tenders charged per `tender-record` event."""

from __future__ import annotations

from itertools import chain

from apify import Actor
from pydantic import ValidationError

from .models import ActorInput
from .scraper import (
    CACHE_STORE_NAME,
    SourceFormatError,
    iter_slim,
    load_year,
    make_client,
    now_mx,
    select_tenders,
    years_for,
)

EVENT_NAME = "tender-record"


async def main() -> None:
    async with Actor:
        try:
            cfg = ActorInput.model_validate(await Actor.get_input() or {})
        except ValidationError as exc:
            err = exc.errors()[0]
            await Actor.fail(status_message=f"Invalid input ({'.'.join(map(str, err['loc']))}): {err['msg']}")
            return

        now = now_mx()
        store = await Actor.open_key_value_store(name=CACHE_STORE_NAME)
        blobs = []
        async with make_client() as client:
            for year in years_for(cfg, now):
                try:
                    blob, meta, origin = await load_year(store, client, year, force_refresh=cfg.force_refresh)
                except FileNotFoundError:
                    Actor.log.warning("ComprasMX has no open-data file for %s yet; skipping.", year)
                    continue
                Actor.log.info("ComprasMX %s expedientes loaded from %s (snapshot fetched %s)",
                               year, origin, meta.get("fetched_at_iso"))
                blobs.append(blob)
        if not blobs:
            await Actor.fail(status_message="No ComprasMX open-data file could be downloaded.")
            return

        try:
            tenders, total = select_tenders(chain.from_iterable(iter_slim(b) for b in blobs), cfg, now=now)
        except SourceFormatError as exc:
            await Actor.fail(status_message=str(exc))
            return
        Actor.log.info("%d procedures match; returning %d.", total, len(tenders))

        pushed = 0
        for tender in tenders:
            charge = await Actor.push_data(tender.model_dump(mode="json"), charged_event_name=EVENT_NAME)
            pushed += 1
            if charge is not None and charge.event_charge_limit_reached:
                Actor.log.info("Max charge limit reached after %d tenders; stopping cleanly.", pushed)
                await Actor.set_status_message(f"Stopped at charge limit after {pushed} tenders.", is_terminal=True)
                break
        else:
            await Actor.set_status_message(f"Done: {pushed} tenders returned ({total} matched).", is_terminal=True)

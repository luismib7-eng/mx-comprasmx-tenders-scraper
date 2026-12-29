# Mexico Government Tenders API — ComprasMX Licitaciones (MCP-ready)

Find **open Mexican government tenders** (licitaciones públicas, invitaciones a cuando menos tres personas, adjudicaciones directas) published on **ComprasMX**, the federal public procurement platform that replaced CompraNet. Filter by **keyword**, **CUCoP / partida**, **procedure type** and **status**, and get flat JSON with the buyer, CUCoP partidas, status, publication date, **junta de aclaraciones** and **proposal submission deadline** in ISO 8601 (UTC-6).

Built for **B2G sales teams, bid/tender alert services, market intelligence, compliance analysts and AI agents (MCP)**. One input field is enough; pay only per tender returned.

> **Coverage:** federal contracting published in **ComprasMX** (APF agencies such as IMSS, ISSSTE, SEDENA, CAPUFE, SAT, CONAGUA…, plus state and municipal entities when they contract with federal funds under LAASSP / LOPSRM). **It does NOT cover CFE or PEMEX**, which run their own procurement portals ([CFE](https://msc.cfe.mx/Aplicaciones/NCFE/Concursos/), [PEMEX](https://www.pemex.com/procura/procedimientos-de-contratacion/Paginas/default.aspx)), nor state portals for purely state-funded purchases.

## Why this Actor

- **Official, public source only**: the open-data file ComprasMX publishes on its [Datos Abiertos](https://comprasmx.buengobierno.gob.mx/datos-abiertos) page, *"Expedientes publicados en Compras MX <year>"* (`Expedientes_ComprasMX_<year>.csv`, ~93,000 procedures and ~100 MB for 2026). Every item links to its public detail page on the [ComprasMX public site](https://comprasmx.buengobierno.gob.mx/sitiopublico/#/).
- **No browser, no tricks**: plain HTTP (`httpx`) and the standard CSV parser. The interactive search on the public site uses an API protected by a client-side token; this Actor does not bypass it and instead uses the file the government publishes for reuse. That makes it stable, legal and cheap.
- **Cached**: the CSV is downloaded at most every **6 hours** and kept (only the needed columns, gzip) in the named Key-Value Store `mx-comprasmx-cache`. Cached runs take a few seconds.
- **Smart "active" filter**: statuses where suppliers can still act (VIGENTE, EN ACLARACIONES, EN REPREGUNTAS, EN ATENCIÓN DE PREGUNTAS, PENDIENTE DE APERTURA, EN OSD) **and** whose submission deadline has not passed (Mexico City time).
- **Accent-insensitive keyword search** with Spanish plural folding ("servicios" matches "SERVICIO", "adquisiciones" matches "ADQUISICIÓN").
- **All dates in ISO 8601, Guadalajara / Central time** (`2026-12-14T13:00:00-06:00`).

## Pricing (Pay-Per-Event)

| Event | When it is charged | Price |
|---|---|---|
| `tender-record` | Each structured tender returned in the dataset | **$0.015** ($15.00 per 1,000 tenders) |
| `apify-actor-start` | Once per run (synthetic) | Apify default |

Typical costs: 50 active tenders for a keyword = **$0.75**; a daily alert with 10 new tenders = **$0.15**. The Actor stops cleanly as soon as your maximum charge per run is reached (`event_charge_limit_reached`). Platform usage is low: one ~100 MB download every 6 h, no browser, 256–1024 MB memory.

## Input

| Field | Type | Default | Description |
|---|---|---|---|
| `keywords` | string[] | `[]` | Words searched in the tender name, expediente title and description. ANY keyword matches. |
| `cucopCodes` | string[] | `[]` | CUCoP codes or prefixes, e.g. `33901001`, `33901-0001`, `33901`, `339`. |
| `procedureTypes` | string[] | `[]` | `Licitación Pública`, `Invitación a cuando menos tres personas`, `Adjudicación Directa`. |
| `status` | enum | `active` | `active` (open for proposals) or `all` (historical, every status). |
| `maxResults` | integer | `50` | Max tenders returned (= max billable events). |
| `sortBy` | enum | `publication_desc` | `publication_desc` or `deadline_asc` (closing soonest first). |
| `includeDrafts` | boolean | `false` | Also return *proyectos de convocatoria* (draft calls, no dates yet). |
| `year` | integer | current | Open-data year (2025+). |
| `forceRefresh` | boolean | `false` | Bypass the 6 h cache. |

### Example input

```json
{
  "keywords": ["servicios"],
  "procedureTypes": ["Licitación Pública"],
  "status": "active",
  "maxResults": 10
}
```

## Output

One flat item per procedure:

```json
{
  "tender_id": "LA-09-J0U-009J0U996-N-34-2026",
  "expediente_code": "E-2026-00129434",
  "title": "CONTRATACIÓN DEL SERVICIO DE SUMINISTRO E INSTALACIÓN DE MATERIALES IMPRESOS",
  "description": "LA-09-J0U-009J0U996-N-34-2026, PARA LA CONTRATACIÓN DEL SERVICIO DE SUMINISTRO E INSTALACIÓN DE MATERIALES IMPRESOS PARA CARRILES EXCLUSIVOS DE TELEPEAJE DE LA UNIDAD REGIONAL SALTILLO DE CAPUFE.",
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
  "estimated_amount": null,
  "currency": null,
  "source_url": "https://comprasmx.buengobierno.gob.mx/sitiopublico/#/sitiopublico/detalle/b1a47b2781684b04a6bfe333e607b4a7/procedimiento",
  "scraped_at": "2026-12-09T13:50:00-06:00"
}
```

### What the official data does and does not contain

- **`cucop_codes`**: ComprasMX open data publishes the **5-digit partida específica** for each procedure (several if the procedure has several). A CUCoP key is that partida plus a consecutive (`33901-0001` → partida `33901`), so this field holds the **CUCoP prefix**; the full 8-digit CUCoP per line item is not published.
- **`estimated_amount` / `currency`**: always `null`. ComprasMX does not publish estimated amounts for procedures; amounts appear only in the separate contracts dataset after award.
- **`award_date`** is the *scheduled* fallo date; **`submission_deadline`** is the *fecha de presentación y apertura de proposiciones*.
- **Freshness**: ComprasMX regenerates the file once a day (on 2026-12-09 at 13:50 the newest publication in it was from 2026-12-08 17:39). Tenders published today may appear tomorrow.
- **`government_level`**: `APF` = federal public administration; `GEM` = state or municipal entity contracting with federal funds in ComprasMX.
- Public servants' names and e-mails present in the source file are **not** output.

## Use with AI agents (MCP)

```json
{
  "mcpServers": {
    "apify": {
      "command": "npx",
      "args": ["-y", "@apify/actors-mcp-server", "--actors", "mibaowlaw/mx-comprasmx-tenders-scraper"],
      "env": { "APIFY_TOKEN": "<YOUR_APIFY_TOKEN>" }
    }
  }
}
```

Or the hosted server: `https://mcp.apify.com/?tools=mibaowlaw/mx-comprasmx-tenders-scraper`.

Example prompts: *"Open Mexican government tenders for cleaning services closing this week"*, *"Licitaciones públicas vigentes de IMSS para medicamentos"*, *"Active ComprasMX tenders with CUCoP partida 33801 (vigilancia)"*.

## API example

```bash
curl -X POST "https://api.apify.com/v2/acts/mibaowlaw~mx-comprasmx-tenders-scraper/run-sync-get-dataset-items?token=$APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"keywords":["limpieza"],"maxResults":5,"sortBy":"deadline_asc"}'
```

## FAQ

**Does it include CFE and PEMEX tenders?** No. They are not published in ComprasMX.

**Can I get historical tenders?** Yes: `status: "all"` returns every status for the selected `year` (2025 onward).

**Is this personal data?** No. It is public procurement open data published by the Mexican government (Secretaría Anticorrupción y Buen Gobierno).

**Keywords**: Mexico government tenders, licitaciones México, ComprasMX, CompraNet, licitaciones públicas vigentes, invitación a cuando menos tres personas, adjudicación directa, CUCoP, LAASSP, LOPSRM, compras de gobierno, B2G Mexico, tender alerts API, MCP tool.
---

## More Mexico Public Data Actors (MCP-Ready)

All Actors in this suite run on lightweight HTTP (no browser overhead), return flat JSON with ISO 8601 timestamps (`UTC-6`), and support Pay-Per-Event pricing with `Limited permissions` for AI agents via `https://mcp.apify.com`.

| Actor | Official Source | Best For | Pricing (Free Tier) |
| :--- | :--- | :--- | :--- |
| **[Mexico SAT 69-B EFOS Blacklist Checker](https://apify.com/mibaowlaw/mx-sat-69b-checker)** | SAT (Art. 69-B CFF) | RFC compliance, KYC, supplier due diligence | `$5.00 / 1,000` checks |
| **[Mexico DOF Intelligence Scraper](https://apify.com/mibaowlaw/mx-dof-intelligence-scraper)** | Diario Oficial de la Federación | Daily regulatory monitoring & clean Markdown for RAG | `$10.00 / 1,000` documents |
| **[Mexico Gas Prices API (CNE)](https://apify.com/mibaowlaw/mx-fuel-prices-cne)** | CNE (ex-CRE) Open Data | Current Magna, Premium & Diesel prices by GPS radius or state | `$2.00 / 1,000` stations |
| **[Mexico Government Tenders API (ComprasMX)](https://apify.com/mibaowlaw/mx-comprasmx-tenders-scraper)** | ComprasMX Open Data | Federal *licitaciones públicas*, CUCoP codes & deadlines | `$15.00 / 1,000` tenders |
| **[Mexico Trademark Search API (IMPI)](https://apify.com/mibaowlaw/mx-impi-trademark-monitor)** | IMPI Marcanet 2.0 | Brand clearance, Nice class lookup & expiration tracking | `$20.00 / 1,000` records |
| **[Mexico B2B Leads API (INEGI DENUE)](https://apify.com/mibaowlaw/mx-inegi-denue-prospector)** | INEGI DENUE (5M+ businesses) | B2B prospecting by SCIAN activity, state or GPS radius | `$3.00 / 1,000` leads |
| **[Mexico Gas Prices API & MCP Server](https://apify.com/mibaowlaw/mexico-gas-prices-mcp-server-live-cne-fuel-prices-by-station)** | CNE + INEGI DENUE | Price trends, price changes, city rankings and station reports for AI agents | from `$0.01` per tool call |
| **[Home Depot Mexico Scraper & API](https://apify.com/mibaowlaw/home-depot-mexico-mcp-server-prices-stock-by-store-deals)** | homedepot.com.mx public catalog | Prices, promotions and stock by store | `$2.00 / 1,000` products |

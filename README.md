# Signal-Based Lead Scoring Engine

A transparent, explainable lead scoring pipeline that takes a raw ICP-matched
lead feed, scores each lead against a weighted signal model, and routes the
result into HubSpot with the correct lifecycle stage — with a Slack alert
fired the moment a "Hot" lead appears.

Built to demonstrate the core of what a **GTM & Growth Marketer** actually ships:
signal-based prospecting, transparent scoring logic (not a black box),
CRM-native routing, and orchestration via n8n.

> **Data note:** every lead and company in this repo is 100% synthetic,
> generated with [Faker](https://faker.readthedocs.io/). Nothing here is
> scraped, and no real company or personal data is used anywhere in this
> project. The shape of the data mirrors what a real ICP-matching pipeline
> (e.g. a LinkedIn/Apify scrape) would produce, so the scoring and routing
> logic is a faithful stand-in for a production system.

## Why this exists

Most "lead scoring" demos are either a spreadsheet with arbitrary weights or
a black-box ML model nobody can explain to a sales team. This project does
neither: every score comes with a plain-English rationale string, broken
down by factor, so a RevOps team can see exactly why a lead is Hot vs. Cold
and tune the weights with confidence.

## Architecture

```mermaid
flowchart LR
    A[Synthetic Lead Feed<br/>generate_synthetic_leads.py] --> B[Scoring Engine<br/>score_leads.py]
    B --> C{Band Router}
    C -->|Hot >=75| D[HubSpot Upsert<br/>lifecycle: SQL]
    C -->|Warm 50-74| E[HubSpot Upsert<br/>lifecycle: MQL]
    C -->|Cold <50| F[HubSpot Upsert<br/>lifecycle: Subscriber]
    D --> G[Slack Alert]
```

The same logic is also implemented as an importable **n8n workflow**
(`n8n/signal-based-lead-scoring.json`) so it can run as a live, scheduled
pipeline rather than a one-off script — swap the CSV-read node for a Google
Sheets or webhook trigger and it's production-ready.

## Scoring model

100 points total, split across four transparent factors:

| Factor | Points | Logic |
|---|---|---|
| Seniority fit | 0-30 | C-Level (30) → VP (26) → Director (20) → Manager (12) → IC (4) |
| Company size fit | 0-25 | Peaks at the ideal ICP band (51-200 employees), tapers at either extreme |
| Signal recency | 0-25 | Linear decay — a signal from today scores near 25, a 120-day-old signal scores 0 |
| Intent / stack fit | 0-20 | Up to 10 pts for hiring velocity (open GTM/revenue roles), up to 10 pts for overlap with a target tool stack |

Bands: **Hot** (≥75) → **Warm** (50-74) → **Cold** (<50)

Every scored lead carries a `score_rationale` field, e.g.:

```
Seniority 'C-Level' -> 30/30 | Company size '51-200' -> 25/25 | Signal age 8d -> 23/25 | Hiring signal (6 open roles) -> 10/10, Stack fit (1 tools: Zapier) -> 4/10
```

The weights and bands are config values at the top of `score_leads.py` —
in a real deployment these would be tuned against actual conversion data
instead of hand-picked defaults.

## Repo structure

```
signal-lead-scoring/
├── scripts/
│   ├── generate_synthetic_leads.py   # builds the fake input feed
│   ├── score_leads.py                # the scoring engine
│   └── push_to_hubspot.py            # batch upsert to HubSpot (dry-run by default)
├── n8n/
│   └── signal-based-lead-scoring.json  # importable n8n workflow (same logic, orchestrated)
├── data/
│   ├── sample_leads.csv              # generated synthetic input
│   └── scored_leads.csv              # scored + banded output
├── requirements.txt
├── .env.example
└── README.md
```

## Setup

```bash
pip install -r requirements.txt

# 1. Generate a synthetic lead feed
cd scripts
python generate_synthetic_leads.py --count 200 --seed 42

# 2. Score it
python score_leads.py

# 3. Preview the HubSpot push (no API calls made — safe to run with no account at all)
python push_to_hubspot.py --band Hot
```

### HubSpot setup (optional — only needed for a live push)

Push to a **free HubSpot developer test portal**, never a production account:

1. Create a free account at [developers.hubspot.com](https://developers.hubspot.com) → "Test accounts" → create a new test portal.
2. In that test portal: Settings → Integrations → Private Apps → create a private app with `crm.objects.contacts.write` and `crm.objects.contacts.read` scopes.
3. Copy the generated access token into a `.env` file (see `.env.example`) as `HUBSPOT_ACCESS_TOKEN`.
4. Run live:
   ```bash
   python push_to_hubspot.py --live
   ```

Without a token, `push_to_hubspot.py` runs in `--dry-run` mode by default and
prints exactly what it would have sent — so the logic is fully reviewable
without any HubSpot account.

### Running the n8n version

Import `n8n/signal-based-lead-scoring.json` into any n8n instance
(self-hosted or cloud), add HubSpot and Slack credentials, and swap the
CSV-read node for a live data source (Google Sheets, a webhook, or an Apify
run) to move from demo to production.

## What this demonstrates

- Signal-based ICP scoring with **auditable, tunable weights** — not a black box
- Batch **HubSpot API** integration (custom properties, lifecycle stage automation, upsert-by-email)
- **n8n orchestration** of the same logic for live, scheduled operation
- Clean separation between data generation, scoring, and routing — each stage independently testable

"""
push_to_hubspot.py

Takes the scored lead queue and upserts it into HubSpot as Contacts, with:
  - standard properties (email, firstname, lastname, jobtitle, company)
  - custom properties (lead_score, lead_band, score_rationale, signal_source)
  - lifecycle stage set based on band (Hot -> "salesqualifiedlead", Warm -> "marketingqualifiedlead", Cold -> "subscriber")

Auth: HubSpot Private App access token, read from HUBSPOT_ACCESS_TOKEN env var
(create a free HubSpot developer test account + private app — see README).

Safety: runs in --dry-run mode by default. Nothing is sent to HubSpot unless
you explicitly pass --live. This lets the pipeline be reviewed/demoed without
a HubSpot account at all.

Usage:
    python push_to_hubspot.py --in ../data/scored_leads.csv --dry-run
    python push_to_hubspot.py --in ../data/scored_leads.csv --live
"""

import argparse
import csv
import os
import sys
import time
from pathlib import Path

import requests

HUBSPOT_BASE = "https://api.hubapi.com"

CUSTOM_PROPERTIES = [
    {
        "name": "lead_score",
        "label": "Lead Score",
        "type": "number",
        "fieldType": "number",
        "groupName": "contactinformation",
        "description": "0-100 composite ICP/signal score from the Signal-Based Lead Scoring Engine",
    },
    {
        "name": "lead_band",
        "label": "Lead Band",
        "type": "enumeration",
        "fieldType": "select",
        "groupName": "contactinformation",
        "description": "Hot / Warm / Cold band derived from lead_score",
        "options": [
            {"label": "Hot", "value": "Hot"},
            {"label": "Warm", "value": "Warm"},
            {"label": "Cold", "value": "Cold"},
        ],
    },
    {
        "name": "score_rationale",
        "label": "Score Rationale",
        "type": "string",
        "fieldType": "textarea",
        "groupName": "contactinformation",
        "description": "Auditable breakdown of how the lead_score was calculated",
    },
    {
        "name": "signal_source",
        "label": "Signal Source",
        "type": "string",
        "fieldType": "text",
        "groupName": "contactinformation",
        "description": "Where this lead's signal data originated",
    },
]

LIFECYCLE_BY_BAND = {
    "Hot": "salesqualifiedlead",
    "Warm": "marketingqualifiedlead",
    "Cold": "subscriber",
}


def get_token() -> str:
    token = os.environ.get("HUBSPOT_ACCESS_TOKEN")
    if not token:
        print("ERROR: HUBSPOT_ACCESS_TOKEN not set. See README for how to create a free "
              "HubSpot developer test account + private app token.", file=sys.stderr)
        sys.exit(1)
    return token


def ensure_custom_properties(token: str, dry_run: bool):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    existing = set()
    if not dry_run:
        resp = requests.get(f"{HUBSPOT_BASE}/crm/v3/properties/contacts", headers=headers)
        resp.raise_for_status()
        existing = {p["name"] for p in resp.json().get("results", [])}

    for prop in CUSTOM_PROPERTIES:
        if dry_run:
            print(f"[DRY RUN] Would ensure custom property exists: {prop['name']}")
            continue
        if prop["name"] in existing:
            continue
        resp = requests.post(
            f"{HUBSPOT_BASE}/crm/v3/properties/contacts", headers=headers, json=prop
        )
        if resp.status_code not in (200, 201):
            print(f"WARNING: could not create property {prop['name']}: {resp.text}", file=sys.stderr)
        else:
            print(f"Created custom property: {prop['name']}")


def build_contact_payload(row: dict) -> dict:
    return {
        "properties": {
            "email": row["email"],
            "firstname": row["first_name"],
            "lastname": row["last_name"],
            "jobtitle": row["title"],
            "company": row["company_name"],
            "industry": row["industry"],
            "lead_score": row["lead_score"],
            "lead_band": row["lead_band"],
            "score_rationale": row["score_rationale"][:65000],  # textarea limit safety
            "signal_source": row["source"],
            "lifecyclestage": LIFECYCLE_BY_BAND.get(row["lead_band"], "subscriber"),
        }
    }


def batch_upsert(token: str, rows: list[dict], dry_run: bool, batch_size: int = 100):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        inputs = [
            {"idProperty": "email", "id": r["email"], **build_contact_payload(r)} for r in batch
        ]

        if dry_run:
            print(f"[DRY RUN] Would upsert batch of {len(batch)} contacts "
                  f"(e.g. {batch[0]['email']}, band={batch[0]['lead_band']})")
            continue

        resp = requests.post(
            f"{HUBSPOT_BASE}/crm/v3/objects/contacts/batch/upsert",
            headers=headers,
            json={"inputs": inputs},
        )
        if resp.status_code == 429:
            print("Rate limited, backing off 5s...")
            time.sleep(5)
            resp = requests.post(
                f"{HUBSPOT_BASE}/crm/v3/objects/contacts/batch/upsert",
                headers=headers,
                json={"inputs": inputs},
            )
        if resp.status_code not in (200, 201):
            print(f"ERROR upserting batch starting at {i}: {resp.text}", file=sys.stderr)
        else:
            print(f"Upserted batch of {len(batch)} contacts (offset {i})")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="infile", type=str, default="../data/scored_leads.csv")
    parser.add_argument("--live", action="store_true", help="Actually call the HubSpot API")
    parser.add_argument("--band", type=str, default=None,
                         help="Optional filter: only push leads in this band (Hot/Warm/Cold)")
    args = parser.parse_args()
    dry_run = not args.live

    in_path = Path(__file__).parent / args.infile
    with open(in_path, newline="") as f:
        rows = list(csv.DictReader(f))

    if args.band:
        rows = [r for r in rows if r["lead_band"] == args.band]

    print(f"{'DRY RUN — no API calls will be made' if dry_run else 'LIVE — pushing to HubSpot'}")
    print(f"Loaded {len(rows)} leads from {in_path.name}")

    token = None if dry_run and not os.environ.get("HUBSPOT_ACCESS_TOKEN") else get_token()
    if dry_run and token is None:
        token = "dry-run-placeholder"

    ensure_custom_properties(token, dry_run)
    batch_upsert(token, rows, dry_run)

    print("Done.")


if __name__ == "__main__":
    main()

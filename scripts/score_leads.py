"""
score_leads.py

Applies a transparent, weighted ICP scoring model to a lead feed and outputs
a ranked, banded queue ready for CRM routing.

Design principle: every score must be explainable. Instead of a black-box
model, each lead gets a rationale string showing exactly how its 0-100 score
was built — this is the auditability piece GTM/RevOps teams need to trust
and tune a scoring model over time.

Scoring model (100 pts total):
  - Seniority fit        : 0-30
  - Company size fit      : 0-25
  - Signal recency        : 0-25
  - Intent / stack signal : 0-20

Bands:
  Hot  >= 75
  Warm 50-74
  Cold  < 50

Usage:
    python score_leads.py --in ../data/sample_leads.csv --out ../data/scored_leads.csv
"""

import argparse
import csv
from pathlib import Path

# --- Configurable scoring weights (tune these against real conversion data) ---

SENIORITY_POINTS = {
    "C-Level": 30,
    "VP": 26,
    "Director": 20,
    "Manager": 12,
    "IC": 4,
}

# Ideal customer company size band gets full marks; scores taper off either side
SIZE_BAND_ORDER = ["1-10", "11-50", "51-200", "201-500", "501-1000", "1000+"]
IDEAL_SIZE_BAND = "51-200"
SIZE_BAND_POINTS = {
    "51-200": 25,
    "11-50": 20,
    "201-500": 20,
    "1-10": 10,
    "501-1000": 12,
    "1000+": 6,
}

TARGET_STACK_TOOLS = {"HubSpot", "Salesforce", "Clay", "Apollo", "n8n", "Zapier", "Outreach"}


def score_seniority(row: dict) -> tuple[int, str]:
    pts = SENIORITY_POINTS.get(row["seniority_level"], 0)
    return pts, f"Seniority '{row['seniority_level']}' -> {pts}/30"


def score_company_size(row: dict) -> tuple[int, str]:
    pts = SIZE_BAND_POINTS.get(row["company_size_band"], 0)
    return pts, f"Company size '{row['company_size_band']}' -> {pts}/25"


def score_recency(row: dict) -> tuple[int, str]:
    days = int(row["signal_recency_days"])
    # Linear decay: 0 days old = 25 pts, 120+ days old = 0 pts
    pts = max(0, round(25 * (1 - days / 120)))
    return pts, f"Signal age {days}d -> {pts}/25"


def score_intent(row: dict) -> tuple[int, str]:
    open_roles = int(row["hiring_signal_open_roles"])
    stack_hits = [t for t in row["tech_stack_hits"].split("|") if t]

    hiring_pts = min(10, open_roles * 2)  # up to 10 pts for hiring velocity
    stack_pts = min(10, len(stack_hits) * 4)  # up to 10 pts for stack fit

    total = hiring_pts + stack_pts
    detail = (
        f"Hiring signal ({open_roles} open roles) -> {hiring_pts}/10, "
        f"Stack fit ({len(stack_hits)} tools: {', '.join(stack_hits) or 'none'}) -> {stack_pts}/10"
    )
    return total, detail


def band_for_score(score: int) -> str:
    if score >= 75:
        return "Hot"
    if score >= 50:
        return "Warm"
    return "Cold"


def score_lead(row: dict) -> dict:
    s_pts, s_detail = score_seniority(row)
    c_pts, c_detail = score_company_size(row)
    r_pts, r_detail = score_recency(row)
    i_pts, i_detail = score_intent(row)

    total = s_pts + c_pts + r_pts + i_pts
    band = band_for_score(total)

    rationale = " | ".join([s_detail, c_detail, r_detail, i_detail])

    row = dict(row)
    row["lead_score"] = total
    row["lead_band"] = band
    row["score_rationale"] = rationale
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="infile", type=str, default="../data/sample_leads.csv")
    parser.add_argument("--out", dest="outfile", type=str, default="../data/scored_leads.csv")
    args = parser.parse_args()

    in_path = Path(__file__).parent / args.infile
    out_path = Path(__file__).parent / args.outfile

    with open(in_path, newline="") as f:
        reader = csv.DictReader(f)
        rows = [score_lead(row) for row in reader]

    rows.sort(key=lambda r: r["lead_score"], reverse=True)

    fieldnames = list(rows[0].keys())
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    band_counts = {"Hot": 0, "Warm": 0, "Cold": 0}
    for r in rows:
        band_counts[r["lead_band"]] += 1

    print(f"Scored {len(rows)} leads -> {out_path.resolve()}")
    print(f"Bands: Hot={band_counts['Hot']}  Warm={band_counts['Warm']}  Cold={band_counts['Cold']}")


if __name__ == "__main__":
    main()

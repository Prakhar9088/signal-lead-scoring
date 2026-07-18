"""
generate_synthetic_leads.py

Generates a fully synthetic B2B lead dataset that mimics the shape of data
produced by a real ICP-matching scrape (e.g. Apify/LinkedIn), WITHOUT scraping
anything or touching real company/personal data.

Every field is fake but structurally realistic, so the downstream scoring
engine and HubSpot push scripts operate on data that looks like a genuine
GTM signal feed.

Usage:
    python generate_synthetic_leads.py --count 200 --seed 42
"""

import argparse
import csv
import random
from pathlib import Path

from faker import Faker

fake = Faker()

TITLES_BY_SENIORITY = {
    "C-Level": ["CEO", "CTO", "CRO", "CMO", "Chief Revenue Officer"],
    "VP": ["VP of Sales", "VP of Marketing", "VP of RevOps", "VP of Growth"],
    "Director": ["Director of Sales", "Director of Marketing Ops", "Director of Demand Gen"],
    "Manager": ["Sales Manager", "Marketing Ops Manager", "Growth Manager"],
    "IC": ["Sales Development Rep", "Marketing Associate", "Growth Analyst"],
}

SENIORITY_WEIGHTS = {"C-Level": 0.12, "VP": 0.18, "Director": 0.25, "Manager": 0.25, "IC": 0.20}

INDUSTRIES = [
    "B2B SaaS", "Fintech", "MarTech", "HR Tech", "Cybersecurity",
    "E-commerce Enablement", "DevTools", "Healthtech", "Consulting", "AI Infrastructure",
]

COMPANY_SIZE_BANDS = ["1-10", "11-50", "51-200", "201-500", "501-1000", "1000+"]
SIZE_BAND_WEIGHTS = [0.10, 0.25, 0.30, 0.20, 0.10, 0.05]

FUNDING_STAGES = ["Bootstrapped", "Seed", "Series A", "Series B", "Series C+", "Public"]
FUNDING_WEIGHTS = [0.15, 0.20, 0.25, 0.20, 0.12, 0.08]

TARGET_STACK_TOOLS = ["HubSpot", "Salesforce", "Clay", "Apollo", "n8n", "Zapier", "Outreach"]


def pick_weighted(options, weights):
    return random.choices(options, weights=weights, k=1)[0]


def make_lead(lead_id: int) -> dict:
    seniority = pick_weighted(list(SENIORITY_WEIGHTS.keys()), list(SENIORITY_WEIGHTS.values()))
    title = random.choice(TITLES_BY_SENIORITY[seniority])

    first_name = fake.first_name()
    last_name = fake.last_name()
    company_name = fake.company().replace(",", "").replace(".", "")
    company_domain = f"{company_name.lower().replace(' ', '')[:14]}.example.com"

    size_band = pick_weighted(COMPANY_SIZE_BANDS, SIZE_BAND_WEIGHTS)
    funding_stage = pick_weighted(FUNDING_STAGES, FUNDING_WEIGHTS)

    # Hiring signal: proxy for "company is growing / has budget" — open GTM/revenue roles
    open_roles = max(0, int(random.gauss(3, 4)))

    # Tech stack signal: does this company already use a tool in our target stack?
    tech_stack_hits = random.sample(TARGET_STACK_TOOLS, k=random.randint(0, 3))

    # Signal recency: days since the most recent detected signal (funding, hiring spike, etc.)
    signal_recency_days = random.randint(0, 120)

    return {
        "lead_id": lead_id,
        "first_name": first_name,
        "last_name": last_name,
        "title": title,
        "seniority_level": seniority,
        "email": f"{first_name.lower()}.{last_name.lower()}@{company_domain}",
        "linkedin_url": f"https://linkedin.com/in/{first_name.lower()}-{last_name.lower()}-{lead_id}",
        "company_name": company_name,
        "company_domain": company_domain,
        "industry": random.choice(INDUSTRIES),
        "company_size_band": size_band,
        "funding_stage": funding_stage,
        "hiring_signal_open_roles": open_roles,
        "tech_stack_hits": "|".join(tech_stack_hits),
        "signal_recency_days": signal_recency_days,
        "source": "Synthetic ICP Feed (simulated LinkedIn/Apify signal)",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=str, default="../data/sample_leads.csv")
    args = parser.parse_args()

    random.seed(args.seed)
    Faker.seed(args.seed)

    leads = [make_lead(i + 1) for i in range(args.count)]

    out_path = Path(__file__).parent / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(leads[0].keys()))
        writer.writeheader()
        writer.writerows(leads)

    print(f"Generated {len(leads)} synthetic leads -> {out_path.resolve()}")


if __name__ == "__main__":
    main()

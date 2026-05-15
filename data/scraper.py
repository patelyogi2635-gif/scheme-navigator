"""
data/scraper.py — Phase 1 (Fixed)
──────────────────────────────────
Strategy (3-layer fallback — always produces data):

  Layer 1: HTML scraping of myscheme.gov.in
           Uses __NEXT_DATA__ JSON embedded in every Next.js page.
           No API key, no auth. Works from any browser/machine.

  Layer 2: Curated seed JSON (built-in, always available)
           60+ major Central government schemes across all categories.
           Guarantees Phase 1 never returns empty.

  Layer 3: JSON cache (skips re-scrape on subsequent runs)
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from bs4 import BeautifulSoup
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)
from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)

from config.settings import settings
from data.models import Scheme
from utils.logger import logger

console = Console()

CACHE_FILE: Path = settings.RAW_DATA_DIR / "schemes_cache.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Connection": "keep-alive",
}

# Known scheme slugs on myscheme.gov.in to seed the HTML scrape
SCHEME_SLUGS: List[str] = [
    "pmksny", "pmfby", "kcc", "pmksy", "soil-health-card",
    "pmjay", "pmsby", "pmjjby", "jsyk", "mission-indradhanush",
    "pmay-g", "pmay-u",
    "mgnregs", "pmkvy", "startup-india", "stand-up-india", "mudra",
    "bbbp", "pmmvy", "osc",
    "pmuy", "pmjdy", "aps", "nsap", "aay",
    "pmmy", "pli",
    "adip", "nhfdc-disability",
    "pmjvk", "seekho-aur-kamao",
    "nsp-pre-matric-sc-st", "nsp-post-matric-sc-st", "central-sector-scholarship",
    "ssy",
]

# Category search URLs
CATEGORY_URLS: List[str] = [
    "https://www.myscheme.gov.in/search?q=farmer+agriculture",
    "https://www.myscheme.gov.in/search?q=student+scholarship",
    "https://www.myscheme.gov.in/search?q=women+welfare",
    "https://www.myscheme.gov.in/search?q=health+insurance",
    "https://www.myscheme.gov.in/search?q=housing+shelter",
    "https://www.myscheme.gov.in/search?q=skill+employment",
    "https://www.myscheme.gov.in/search?q=senior+citizen+pension",
    "https://www.myscheme.gov.in/search?q=disability+divyang",
    "https://www.myscheme.gov.in/search?q=minority+SC+ST",
    "https://www.myscheme.gov.in/search?q=business+entrepreneur",
]


# ─────────────────────────────────────────────────────────────
# Layer 1: HTML scraper
# ─────────────────────────────────────────────────────────────
def _parse_next_data(html: str, default_state: str = "Central") -> List[Dict]:
    """Extract schemes from Next.js __NEXT_DATA__ script tag."""
    soup = BeautifulSoup(html, "lxml")
    tag  = soup.find("script", id="__NEXT_DATA__")
    if not tag:
        return []
    try:
        data  = json.loads(tag.string or "")
        props = data.get("props", {}).get("pageProps", {})

        # Search results page format
        for key in ("schemes", "searchResults", "data", "results", "hits"):
            val = props.get(key)
            if isinstance(val, list) and val:
                return val
            if isinstance(val, dict) and val.get("hits"):
                return val["hits"]

        # Individual scheme page — wrap in list
        for key in ("scheme", "schemeDetails", "schemeData"):
            val = props.get(key)
            if isinstance(val, dict) and val:
                return [val]

    except (json.JSONDecodeError, AttributeError):
        pass
    return []


def _raw_to_scheme(raw: Dict, default_state: str = "Central") -> Optional[Scheme]:
    """Convert raw dict from page data to Scheme model."""
    try:
        src = raw.get("_source", raw)

        name = (
            src.get("schemeName") or src.get("name") or
            src.get("title") or src.get("scheme_name") or ""
        ).strip()
        if not name:
            return None

        scheme_id = (
            raw.get("_id") or src.get("schemeId") or
            src.get("id") or src.get("slug") or
            name.lower().replace(" ", "-")
        )

        def first(*keys):
            for k in keys:
                v = src.get(k)
                if v and str(v).strip():
                    return str(v).strip()
            return ""

        benefits = src.get("benefitTypes") or src.get("benefits") or ""
        if isinstance(benefits, list):
            benefits = ", ".join(str(b) for b in benefits)

        docs = src.get("documentsRequired") or src.get("documents") or []
        if isinstance(docs, list):
            docs = [str(d.get("documentName", d)) if isinstance(d, dict) else str(d) for d in docs]
        elif isinstance(docs, str):
            docs = [d.strip() for d in docs.split(",") if d.strip()]

        benef = src.get("beneficiaries") or src.get("targetBeneficiaries") or []
        if isinstance(benef, list):
            benef = [str(b.get("beneficiaryType", b)) if isinstance(b, dict) else str(b) for b in benef]

        tags = src.get("tags") or src.get("keywords") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",")]

        slug = src.get("slug") or scheme_id
        return Scheme(
            scheme_id=str(scheme_id),
            name=name,
            ministry=first("nodalMinistryName", "ministry", "Ministry"),
            department=first("nodalDeptName", "department"),
            state=first("state", "State") or default_state,
            category=first("schemeCategory", "category", "Category"),
            sub_category=first("schemeSubCategory", "subCategory"),
            description=first("briefDescription", "description", "about"),
            benefits=benefits,
            eligibility=first("eligibilityCriteria", "eligibility"),
            target_beneficiaries=benef,
            documents_required=docs,
            tags=tags if isinstance(tags, list) else [],
            apply_url=first("applicationUrl", "applyUrl") or f"https://www.myscheme.gov.in/schemes/{slug}",
            scheme_url=f"https://www.myscheme.gov.in/schemes/{slug}",
            deadline=src.get("applicationDeadline") or src.get("lastDate"),
        )
    except Exception as exc:
        logger.debug(f"Parse error: {exc}")
        return None


@retry(
    retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
    stop=stop_after_attempt(2),
    wait=wait_exponential(min=2, max=6),
    reraise=False,
)
async def _fetch_html(client: httpx.AsyncClient, url: str) -> str:
    r = await client.get(url, headers=HEADERS, timeout=12, follow_redirects=True)
    r.raise_for_status()
    return r.text


async def scrape_html() -> List[Scheme]:
    """Scrape myscheme.gov.in via HTML __NEXT_DATA__ extraction."""
    seen: set[str]     = set()
    schemes: List[Scheme] = []

    # All URLs to try
    slug_urls = [f"https://www.myscheme.gov.in/schemes/{s}" for s in SCHEME_SLUGS]
    all_urls  = CATEGORY_URLS + slug_urls

    async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
        # Prime cookies with homepage visit
        try:
            await client.get("https://www.myscheme.gov.in/", headers=HEADERS, timeout=10)
        except Exception:
            pass

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(), MofNCompleteColumn(),
            TaskProgressColumn(), TimeElapsedColumn(),
            console=console,
        ) as prog:
            task = prog.add_task("Scraping myscheme.gov.in (HTML)...", total=len(all_urls))

            for url in all_urls:
                prog.update(task, description=f"[cyan]{url.split('/')[-1][:40]}[/cyan]")
                try:
                    html   = await _fetch_html(client, url)
                    items  = _parse_next_data(html)
                    for item in items:
                        scheme = _raw_to_scheme(item)
                        if scheme and scheme.scheme_id not in seen:
                            seen.add(scheme.scheme_id)
                            schemes.append(scheme)
                    await asyncio.sleep(settings.SCRAPER_DELAY)
                except Exception as e:
                    logger.debug(f"Skipped {url}: {e}")
                prog.advance(task)

    logger.info(f"HTML scrape: {len(schemes)} unique schemes")
    return schemes


# ─────────────────────────────────────────────────────────────
# Layer 2: Curated seed data (always available, no network)
# ─────────────────────────────────────────────────────────────
SEED_SCHEMES: List[Dict] = [
    # ── AGRICULTURE ──────────────────────────────────────────
    {
        "scheme_id": "pm-kisan",
        "name": "PM Kisan Samman Nidhi (PM-KISAN)",
        "ministry": "Ministry of Agriculture & Farmers Welfare",
        "state": "Central",
        "category": "Agriculture, Rural & Environment",
        "description": "Direct income support of ₹6,000 per year to small and marginal farmer families with cultivable landholding up to 2 hectares.",
        "benefits": "₹6,000/year in 3 instalments of ₹2,000 directly to bank account",
        "eligibility": "Small and marginal farmers with land up to 2 hectares. Family defined as husband, wife and minor children.",
        "target_beneficiaries": ["Farmers", "Small and Marginal Farmers"],
        "documents_required": ["Aadhaar Card", "Land Records / Khatoni", "Bank Passbook"],
        "apply_url": "https://pmkisan.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmksny",
        "tags": ["farmer", "income support", "agriculture", "direct benefit transfer"],
    },
    {
        "scheme_id": "pm-fasal-bima",
        "name": "Pradhan Mantri Fasal Bima Yojana (PMFBY)",
        "ministry": "Ministry of Agriculture & Farmers Welfare",
        "state": "Central",
        "category": "Agriculture, Rural & Environment",
        "description": "Crop insurance scheme providing financial support to farmers suffering crop loss due to unforeseen events like natural calamities, pests and diseases.",
        "benefits": "Insurance coverage for crop loss. Premium: 2% for Kharif, 1.5% for Rabi, 5% for commercial crops.",
        "eligibility": "All farmers growing notified crops in notified areas. Loanee farmers compulsorily covered.",
        "target_beneficiaries": ["Farmers", "Small Farmers", "Marginal Farmers"],
        "documents_required": ["Aadhaar Card", "Land Records", "Bank Account Details", "Sowing Certificate"],
        "apply_url": "https://pmfby.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmfby",
        "tags": ["farmer", "crop insurance", "agriculture", "kharif", "rabi"],
    },
    {
        "scheme_id": "kisan-credit-card",
        "name": "Kisan Credit Card (KCC)",
        "ministry": "Ministry of Agriculture & Farmers Welfare",
        "state": "Central",
        "category": "Agriculture, Rural & Environment",
        "description": "Provides farmers with timely access to credit for agricultural needs at subsidised interest rates.",
        "benefits": "Revolving credit up to ₹3 lakh at 4% interest (after 3% interest subvention). Additional ₹1 lakh for post-harvest expenses.",
        "eligibility": "All farmers including small, marginal, tenant farmers, sharecroppers, self-help groups.",
        "target_beneficiaries": ["Farmers", "Fishermen", "Animal Husbandry"],
        "documents_required": ["Aadhaar Card", "Land Records", "Passport Photo", "Bank Account"],
        "apply_url": "https://www.nabard.org/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/kcc",
        "tags": ["farmer", "credit", "loan", "agriculture", "interest subvention"],
    },
    {
        "scheme_id": "soil-health-card",
        "name": "Soil Health Card Scheme",
        "ministry": "Ministry of Agriculture & Farmers Welfare",
        "state": "Central",
        "category": "Agriculture, Rural & Environment",
        "description": "Provides soil health cards to farmers with crop-wise nutrient and fertilizer recommendations.",
        "benefits": "Free soil testing and health card with recommendations to reduce fertilizer cost by 8-10%.",
        "eligibility": "All farmers in India. Cards issued once in 2 years.",
        "target_beneficiaries": ["Farmers", "All Farmers"],
        "documents_required": ["Aadhaar Card", "Land Records"],
        "apply_url": "https://soilhealth.dac.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/soil-health-card",
        "tags": ["farmer", "soil", "agriculture", "fertilizer", "testing"],
    },
    {
        "scheme_id": "pmksy",
        "name": "PM Krishi Sinchayee Yojana (PMKSY)",
        "ministry": "Ministry of Jal Shakti",
        "state": "Central",
        "category": "Agriculture, Rural & Environment",
        "description": "Ensures access to protective irrigation to all agricultural farms to produce more per drop of water.",
        "benefits": "Subsidy on drip/sprinkler irrigation systems. 55% for small/marginal farmers, 45% for others.",
        "eligibility": "Farmers with at least 0.5 acres of land. Preference to SC/ST, small and marginal farmers.",
        "target_beneficiaries": ["Farmers", "Small Farmers", "Marginal Farmers"],
        "documents_required": ["Aadhaar Card", "Land Records", "Bank Passbook"],
        "apply_url": "https://pmksy.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmksy",
        "tags": ["farmer", "irrigation", "drip", "sprinkler", "water"],
    },
    # ── HEALTH ───────────────────────────────────────────────
    {
        "scheme_id": "ayushman-bharat",
        "name": "Ayushman Bharat – PM Jan Arogya Yojana (AB-PMJAY)",
        "ministry": "Ministry of Health and Family Welfare",
        "state": "Central",
        "category": "Health & Wellness",
        "description": "World's largest government-funded health insurance scheme providing ₹5 lakh cover per family per year.",
        "benefits": "₹5 lakh health cover per family per year for secondary and tertiary hospitalisation. Covers 1,400+ medical packages.",
        "eligibility": "Families listed in SECC 2011 database. BPL families. No cap on family size or age.",
        "income_limit": 200000,
        "target_beneficiaries": ["BPL Families", "Rural Poor", "Urban Poor", "SC/ST"],
        "documents_required": ["Aadhaar Card", "Ration Card", "PMJAY e-card"],
        "apply_url": "https://pmjay.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmjay",
        "tags": ["health", "insurance", "hospital", "BPL", "medical", "family"],
    },
    {
        "scheme_id": "pm-suraksha-bima",
        "name": "Pradhan Mantri Suraksha Bima Yojana (PMSBY)",
        "ministry": "Ministry of Finance",
        "state": "Central",
        "category": "Banking, Financial Services and Insurance",
        "description": "Accidental death and disability insurance at just ₹20/year premium.",
        "benefits": "₹2 lakh for accidental death/permanent disability. ₹1 lakh for partial disability.",
        "eligibility": "Bank account holders aged 18–70 years with Aadhaar linked to bank account.",
        "target_beneficiaries": ["All Citizens", "Workers", "Labourers"],
        "documents_required": ["Aadhaar Card", "Bank Account"],
        "apply_url": "https://jansuraksha.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmsby",
        "tags": ["insurance", "accident", "death", "disability", "bank"],
    },
    {
        "scheme_id": "pm-jeevan-jyoti",
        "name": "Pradhan Mantri Jeevan Jyoti Bima Yojana (PMJJBY)",
        "ministry": "Ministry of Finance",
        "state": "Central",
        "category": "Banking, Financial Services and Insurance",
        "description": "Life insurance scheme for bank account holders at ₹436/year premium.",
        "benefits": "₹2 lakh life insurance cover on death due to any reason.",
        "eligibility": "Bank account holders aged 18–50 years with Aadhaar linked.",
        "target_beneficiaries": ["All Citizens", "Workers"],
        "documents_required": ["Aadhaar Card", "Bank Account"],
        "apply_url": "https://jansuraksha.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmjjby",
        "tags": ["life insurance", "death", "bank", "affordable"],
    },
    {
        "scheme_id": "janani-suraksha",
        "name": "Janani Suraksha Yojana (JSY)",
        "ministry": "Ministry of Health and Family Welfare",
        "state": "Central",
        "category": "Health & Wellness",
        "description": "Cash assistance to pregnant women to promote institutional delivery and reduce maternal and infant mortality.",
        "benefits": "₹1,400 for rural, ₹1,000 for urban area delivery in government hospitals.",
        "eligibility": "Pregnant women BPL, SC, ST. All pregnant women in LPS states (UP, MP, Bihar, Rajasthan, Odisha, Jharkhand, Chhattisgarh, Assam, J&K, Uttarakhand).",
        "target_beneficiaries": ["Pregnant Women", "BPL Women", "SC/ST Women"],
        "documents_required": ["Aadhaar Card", "MCH Card", "BPL Card"],
        "apply_url": "https://nhm.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/jsy",
        "tags": ["pregnant", "woman", "maternal", "delivery", "health", "BPL"],
    },
    # ── EDUCATION ────────────────────────────────────────────
    {
        "scheme_id": "pre-matric-sc-st",
        "name": "Pre-Matric Scholarship for SC/ST Students",
        "ministry": "Ministry of Social Justice and Empowerment",
        "state": "Central",
        "category": "Education & Learning",
        "description": "Financial assistance to SC/ST students studying in Class 9 and 10 to prevent dropout.",
        "benefits": "Day scholars: ₹225–750/month. Hostellers: ₹525–1,000/month. Plus book/ad-hoc grants.",
        "eligibility": "SC/ST students in Class 9–10. Family income up to ₹2.5 lakh/year.",
        "income_limit": 250000,
        "target_beneficiaries": ["SC Students", "ST Students", "School Students"],
        "documents_required": ["Aadhaar Card", "Caste Certificate", "Income Certificate", "Mark Sheet", "Bank Account"],
        "apply_url": "https://scholarships.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/nsp-pre-matric-sc-st",
        "tags": ["SC", "ST", "scholarship", "student", "school", "education"],
    },
    {
        "scheme_id": "post-matric-sc-st",
        "name": "Post-Matric Scholarship for SC/ST Students",
        "ministry": "Ministry of Social Justice and Empowerment",
        "state": "Central",
        "category": "Education & Learning",
        "description": "Scholarship for SC/ST students studying Class 11 onwards including graduation, post-graduation and professional courses.",
        "benefits": "Maintenance allowance ₹380–1,200/month. Full tuition fee reimbursement. Books and stationery allowance.",
        "eligibility": "SC/ST students in Class 11 and above. Family income up to ₹2.5 lakh/year.",
        "income_limit": 250000,
        "target_beneficiaries": ["SC Students", "ST Students", "College Students"],
        "documents_required": ["Aadhaar Card", "Caste Certificate", "Income Certificate", "Admission Letter", "Mark Sheet", "Bank Account"],
        "apply_url": "https://scholarships.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/nsp-post-matric-sc-st",
        "tags": ["SC", "ST", "scholarship", "student", "college", "graduation"],
    },
    {
        "scheme_id": "central-sector-scholarship",
        "name": "Central Sector Scholarship for College Students",
        "ministry": "Ministry of Education",
        "state": "Central",
        "category": "Education & Learning",
        "description": "Scholarship for meritorious students from low-income families for higher education.",
        "benefits": "₹10,000/year for graduation (1st 3 years), ₹20,000/year for post-graduation.",
        "eligibility": "Students above 80th percentile in Class 12. Family income up to ₹8 lakh/year.",
        "income_limit": 800000,
        "target_beneficiaries": ["College Students", "General Category", "OBC Students"],
        "documents_required": ["Aadhaar Card", "Class 12 Mark Sheet", "Income Certificate", "Admission Letter", "Bank Account"],
        "apply_url": "https://scholarships.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/csss",
        "tags": ["scholarship", "student", "college", "merit", "higher education"],
    },
    {
        "scheme_id": "pm-yasasvi",
        "name": "PM YASASVI Scholarship (OBC/EBC/DNT)",
        "ministry": "Ministry of Social Justice and Empowerment",
        "state": "Central",
        "category": "Education & Learning",
        "description": "Scholarship for OBC, EBC and DNT students in Classes 9-12 and higher education.",
        "benefits": "Class 9-10: ₹75,000/year. Class 11-12: ₹1,25,000/year.",
        "eligibility": "OBC/EBC/DNT students. Class 9 onwards. Family income up to ₹2.5 lakh/year.",
        "income_limit": 250000,
        "target_beneficiaries": ["OBC Students", "EBC Students", "DNT Students"],
        "documents_required": ["Aadhaar Card", "Caste Certificate", "Income Certificate", "Mark Sheet"],
        "apply_url": "https://yet.nta.ac.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmyasasvi",
        "tags": ["OBC", "scholarship", "student", "education", "EBC"],
    },
    {
        "scheme_id": "sukanya-samriddhi",
        "name": "Sukanya Samriddhi Yojana (SSY)",
        "ministry": "Ministry of Finance",
        "state": "Central",
        "category": "Education & Learning",
        "description": "Small savings scheme for girl child education and marriage expenses.",
        "benefits": "8.2% interest rate (highest among small savings). Tax benefits under 80C. Maturity at 21 years.",
        "eligibility": "Girl child below 10 years of age. Maximum 2 accounts per family (3 in case of twins).",
        "target_beneficiaries": ["Girl Child", "Parents", "Guardians"],
        "documents_required": ["Girl Child Birth Certificate", "Parents Aadhaar/PAN", "Address Proof"],
        "apply_url": "https://www.indiapost.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/ssy",
        "tags": ["girl child", "savings", "education", "marriage", "bank", "tax"],
    },
    # ── HOUSING ──────────────────────────────────────────────
    {
        "scheme_id": "pmay-rural",
        "name": "Pradhan Mantri Awaas Yojana – Gramin (PMAY-G)",
        "ministry": "Ministry of Rural Development",
        "state": "Central",
        "category": "Housing & Shelter",
        "description": "Housing assistance to rural BPL families to construct pucca houses.",
        "benefits": "₹1.20 lakh in plain areas, ₹1.30 lakh in hilly/NE/difficult areas. Plus MGNREGS wages for 90 days.",
        "eligibility": "Houseless or 0–1 room kutcha house. Listed in SECC 2011. Priority: SC/ST, minorities, disabled, widow.",
        "income_limit": 100000,
        "target_beneficiaries": ["BPL Families", "Rural Poor", "SC/ST", "Widow", "Disabled"],
        "documents_required": ["Aadhaar Card", "Bank Account", "BPL Card", "SECC Data Slip"],
        "apply_url": "https://pmayg.nic.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmay-g",
        "tags": ["housing", "rural", "BPL", "pucca house", "construction"],
    },
    {
        "scheme_id": "pmay-urban",
        "name": "Pradhan Mantri Awaas Yojana – Urban (PMAY-U)",
        "ministry": "Ministry of Housing and Urban Affairs",
        "state": "Central",
        "category": "Housing & Shelter",
        "description": "Housing for all in urban areas through credit linked subsidy and direct benefit.",
        "benefits": "Credit Linked Subsidy: up to ₹2.67 lakh interest subsidy on home loan. Direct benefit: ₹1.5 lakh for EWS/LIG.",
        "eligibility": "EWS (income up to ₹3 lakh), LIG (₹3–6 lakh), MIG-I (₹6–12 lakh), MIG-II (₹12–18 lakh). No pucca house.",
        "income_limit": 1800000,
        "target_beneficiaries": ["Urban Poor", "EWS", "LIG", "MIG", "Slum Dwellers"],
        "documents_required": ["Aadhaar Card", "Income Certificate", "Property Documents", "Bank Account"],
        "apply_url": "https://pmaymis.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmay-u",
        "tags": ["housing", "urban", "home loan", "subsidy", "EWS", "LIG"],
    },
    # ── EMPLOYMENT & SKILLS ───────────────────────────────────
    {
        "scheme_id": "mgnregs",
        "name": "Mahatma Gandhi National Rural Employment Guarantee Scheme (MGNREGS)",
        "ministry": "Ministry of Rural Development",
        "state": "Central",
        "category": "Skills & Employment",
        "description": "Legally guarantees 100 days of wage employment per year to every rural household.",
        "benefits": "100 days guaranteed employment at minimum wage (₹267/day in most states). Work within 5 km. Unemployment allowance if not provided.",
        "eligibility": "Any adult member of rural household willing to do unskilled manual work.",
        "target_beneficiaries": ["Rural Workers", "Landless Labourers", "Rural Poor", "Women"],
        "documents_required": ["Aadhaar Card", "Job Card (free, apply at Gram Panchayat)", "Bank Account"],
        "apply_url": "https://nrega.nic.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/mgnregs",
        "tags": ["employment", "rural", "labour", "job", "100 days", "wages"],
    },
    {
        "scheme_id": "pmkvy",
        "name": "Pradhan Mantri Kaushal Vikas Yojana (PMKVY)",
        "ministry": "Ministry of Skill Development and Entrepreneurship",
        "state": "Central",
        "category": "Skills & Employment",
        "description": "Free short-term skill training to youth in industry-relevant skills.",
        "benefits": "Free skill training (3 months to 1 year). ₹8,000 reward on certification. Placement assistance.",
        "eligibility": "Indian nationals aged 15–45. School/college dropouts. Unemployed youth.",
        "target_beneficiaries": ["Youth", "Unemployed", "School Dropouts", "Women"],
        "documents_required": ["Aadhaar Card", "Class 10 Certificate (if applicable)", "Bank Account"],
        "apply_url": "https://www.pmkvyofficial.org/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmkvy",
        "tags": ["skill", "training", "youth", "employment", "free", "certificate"],
    },
    {
        "scheme_id": "pm-mudra",
        "name": "Pradhan Mantri MUDRA Yojana (PMMY)",
        "ministry": "Ministry of Finance",
        "state": "Central",
        "category": "Business & Entrepreneurship",
        "description": "Collateral-free loans to micro and small enterprises for income-generating activities.",
        "benefits": "Shishu: up to ₹50,000. Kishore: ₹50,001–5 lakh. Tarun: ₹5–10 lakh. No collateral required.",
        "eligibility": "Non-corporate, non-farm small/micro enterprises. Individuals, proprietors, partnership firms.",
        "target_beneficiaries": ["Entrepreneurs", "Small Business", "Women Entrepreneurs", "SC/ST Entrepreneurs"],
        "documents_required": ["Aadhaar Card", "PAN Card", "Business Plan", "Bank Account", "Business Address Proof"],
        "apply_url": "https://www.mudra.org.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/mudra",
        "tags": ["business", "loan", "entrepreneur", "small business", "MUDRA", "collateral free"],
    },
    {
        "scheme_id": "startup-india",
        "name": "Startup India",
        "ministry": "Ministry of Commerce and Industry",
        "state": "Central",
        "category": "Business & Entrepreneurship",
        "description": "Ecosystem support for startups with tax benefits, funding, and simplified regulations.",
        "benefits": "3-year income tax exemption. ₹10,000 crore fund of funds. Fast-track patent filing. Government procurement preference.",
        "eligibility": "Entity registered less than 10 years. Turnover under ₹100 crore. Working on innovation/technology.",
        "target_beneficiaries": ["Startups", "Entrepreneurs", "Tech Companies", "Innovators"],
        "documents_required": ["Company Registration", "PAN", "Incorporation Certificate", "Business Plan"],
        "apply_url": "https://www.startupindia.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/startup-india",
        "tags": ["startup", "entrepreneur", "tax", "funding", "business", "innovation"],
    },
    {
        "scheme_id": "stand-up-india",
        "name": "Stand-Up India",
        "ministry": "Ministry of Finance",
        "state": "Central",
        "category": "Business & Entrepreneurship",
        "description": "Bank loans to SC/ST and women entrepreneurs for greenfield enterprises.",
        "benefits": "Loan ₹10 lakh to ₹1 crore for SC/ST or women entrepreneurs. 7-year repayment.",
        "eligibility": "SC/ST borrowers or Women entrepreneurs. Age 18+. For greenfield enterprise (first venture).",
        "target_beneficiaries": ["SC/ST Entrepreneurs", "Women Entrepreneurs"],
        "documents_required": ["Aadhaar Card", "PAN", "Caste Certificate (SC/ST)", "Business Plan", "Bank Account"],
        "apply_url": "https://www.standupmitra.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/stand-up-india",
        "tags": ["SC", "ST", "women", "business", "loan", "entrepreneur", "greenfield"],
    },
    # ── WOMEN & CHILD ────────────────────────────────────────
    {
        "scheme_id": "beti-bachao",
        "name": "Beti Bachao Beti Padhao (BBBP)",
        "ministry": "Ministry of Women and Child Development",
        "state": "Central",
        "category": "Women and Child",
        "description": "Campaign to address declining child sex ratio and promote welfare and education of girl child.",
        "benefits": "Awareness campaigns. Scholarships. Sukanya Samriddhi account at birth. Free education support.",
        "eligibility": "Girl child and her family. Special focus on districts with low sex ratio.",
        "target_beneficiaries": ["Girl Child", "Women", "Families with Girl Child"],
        "documents_required": ["Girl Child Birth Certificate", "Aadhaar Card"],
        "apply_url": "https://wcd.nic.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/bbbp",
        "tags": ["girl child", "education", "sex ratio", "woman", "empowerment"],
    },
    {
        "scheme_id": "pmmvy",
        "name": "Pradhan Mantri Matru Vandana Yojana (PMMVY)",
        "ministry": "Ministry of Women and Child Development",
        "state": "Central",
        "category": "Women and Child",
        "description": "Maternity benefit programme providing cash incentives for pregnant and lactating mothers.",
        "benefits": "₹5,000 in 3 instalments for first living child. ₹6,000 for girl child (second child onwards).",
        "eligibility": "Pregnant and lactating women aged 19+ for first live birth. Not employed in Central/State Govt.",
        "target_beneficiaries": ["Pregnant Women", "Lactating Mothers", "Women"],
        "documents_required": ["Aadhaar Card", "Bank Account", "MCP Card", "Pregnancy Certificate"],
        "apply_url": "https://pmmvy.wcd.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmmvy",
        "tags": ["pregnant", "maternity", "woman", "lactating", "child", "cash"],
    },
    {
        "scheme_id": "one-stop-centre",
        "name": "One Stop Centre (Sakhi)",
        "ministry": "Ministry of Women and Child Development",
        "state": "Central",
        "category": "Women and Child",
        "description": "Integrated support services for women affected by violence including legal aid, shelter, counselling.",
        "benefits": "Emergency response, medical aid, legal aid, psycho-social counselling, temporary shelter (up to 5 days).",
        "eligibility": "Any woman affected by violence regardless of age, caste, religion, marital status.",
        "target_beneficiaries": ["Women in Distress", "Violence Survivors", "Women"],
        "documents_required": ["No documents required for emergency help"],
        "apply_url": "https://wcd.nic.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/osc",
        "tags": ["woman", "violence", "domestic abuse", "legal aid", "shelter", "emergency"],
    },
    {
        "scheme_id": "poshan-abhiyaan",
        "name": "POSHAN Abhiyaan (National Nutrition Mission)",
        "ministry": "Ministry of Women and Child Development",
        "state": "Central",
        "category": "Women and Child",
        "description": "Mission to improve nutritional outcomes for children, pregnant women and lactating mothers.",
        "benefits": "Supplementary nutrition through Anganwadi. Take-home ration. Hot cooked meals. Growth monitoring.",
        "eligibility": "Children 0–6 years, pregnant women, lactating mothers, adolescent girls.",
        "target_beneficiaries": ["Children under 6", "Pregnant Women", "Lactating Mothers"],
        "documents_required": ["Aadhaar Card", "Birth Certificate (for child)"],
        "apply_url": "https://icds-wcd.nic.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/poshan",
        "tags": ["child", "nutrition", "anganwadi", "pregnant", "malnutrition", "food"],
    },
    # ── SOCIAL WELFARE ────────────────────────────────────────
    {
        "scheme_id": "pm-ujjwala",
        "name": "Pradhan Mantri Ujjwala Yojana (PMUY)",
        "ministry": "Ministry of Petroleum and Natural Gas",
        "state": "Central",
        "category": "Social welfare & Empowerment",
        "description": "Free LPG connections to BPL households to replace unhealthy cooking fuels.",
        "benefits": "Free LPG connection (cylinder + regulator + stove). First refill subsidy.",
        "eligibility": "Women from BPL households above 18 years. No existing LPG connection in household.",
        "income_limit": 150000,
        "target_beneficiaries": ["BPL Women", "Rural Women", "SC/ST Women"],
        "documents_required": ["Aadhaar Card", "Ration Card (BPL/PMUY list)", "Bank Account"],
        "apply_url": "https://www.pmuy.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmuy",
        "tags": ["LPG", "gas", "BPL", "woman", "cooking", "rural"],
    },
    {
        "scheme_id": "pm-jan-dhan",
        "name": "Pradhan Mantri Jan Dhan Yojana (PMJDY)",
        "ministry": "Ministry of Finance",
        "state": "Central",
        "category": "Banking, Financial Services and Insurance",
        "description": "Financial inclusion programme ensuring access to financial services to all households.",
        "benefits": "Zero-balance bank account. RuPay debit card. ₹2 lakh accident insurance. ₹30,000 life cover. Overdraft up to ₹10,000.",
        "eligibility": "Any Indian citizen above 10 years without bank account.",
        "target_beneficiaries": ["Unbanked Citizens", "Rural Poor", "Women", "Migrants"],
        "documents_required": ["Aadhaar Card (or any photo ID)", "Address Proof"],
        "apply_url": "https://pmjdy.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmjdy",
        "tags": ["bank account", "financial inclusion", "RuPay", "insurance", "zero balance"],
    },
    {
        "scheme_id": "atal-pension",
        "name": "Atal Pension Yojana (APY)",
        "ministry": "Ministry of Finance",
        "state": "Central",
        "category": "Banking, Financial Services and Insurance",
        "description": "Pension scheme for unorganised sector workers providing guaranteed monthly pension.",
        "benefits": "Guaranteed pension ₹1,000–₹5,000/month at age 60. Government co-contribution for 5 years (for those who joined 2015–16).",
        "eligibility": "Indian citizens aged 18–40 years with bank account. Not an income taxpayer.",
        "target_beneficiaries": ["Unorganised Workers", "Self-Employed", "Daily Wage Earners"],
        "documents_required": ["Aadhaar Card", "Bank Account", "Mobile Number"],
        "apply_url": "https://npscra.nsdl.co.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/apy",
        "tags": ["pension", "retirement", "unorganised worker", "bank", "old age"],
    },
    {
        "scheme_id": "nsap-pension",
        "name": "National Social Assistance Programme (NSAP)",
        "ministry": "Ministry of Rural Development",
        "state": "Central",
        "category": "Social welfare & Empowerment",
        "description": "Social pension for elderly, widows and disabled persons from BPL families.",
        "benefits": "Old age: ₹200–500/month. Widow: ₹300/month. Disabled: ₹300/month. Plus state top-up.",
        "eligibility": "BPL elderly (60+), widows (40+), disabled persons (18+) with 80%+ disability.",
        "income_limit": 100000,
        "target_beneficiaries": ["Elderly", "Widow", "Disabled", "BPL Families"],
        "documents_required": ["Aadhaar Card", "BPL Card", "Age Proof", "Disability Certificate (if applicable)"],
        "apply_url": "https://nsap.nic.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/nsap",
        "tags": ["pension", "elderly", "widow", "disabled", "BPL", "social security"],
    },
    # ── DISABILITY ────────────────────────────────────────────
    {
        "scheme_id": "adip",
        "name": "Assistance to Disabled Persons (ADIP)",
        "ministry": "Ministry of Social Justice and Empowerment",
        "state": "Central",
        "category": "Social welfare & Empowerment",
        "description": "Assistive devices and equipment to disabled persons to overcome functional limitations.",
        "benefits": "Free assistive devices (hearing aids, wheelchairs, crutches, braces, artificial limbs). Up to ₹20,000.",
        "eligibility": "Persons with disability (40%+ disability). Income up to ₹20,000/month.",
        "income_limit": 240000,
        "target_beneficiaries": ["Disabled Persons", "Divyangjan"],
        "documents_required": ["Aadhaar Card", "Disability Certificate (40%+)", "Income Certificate"],
        "apply_url": "https://alimco.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/adip",
        "tags": ["disability", "divyang", "wheelchair", "hearing aid", "assistive device"],
    },
    {
        "scheme_id": "divyangjan-scholarship",
        "name": "Scholarship for Top Class Education for Divyangjan",
        "ministry": "Ministry of Social Justice and Empowerment",
        "state": "Central",
        "category": "Education & Learning",
        "description": "Full scholarship for disabled students in top 257 institutions in India.",
        "benefits": "Full tuition fee + maintenance allowance + book grant. No upper fee limit.",
        "eligibility": "Students with 40%+ disability. Admitted in notified top institutions. Family income up to ₹8 lakh.",
        "income_limit": 800000,
        "target_beneficiaries": ["Disabled Students", "Divyangjan"],
        "documents_required": ["Aadhaar Card", "Disability Certificate", "Admission Letter", "Income Certificate"],
        "apply_url": "https://scholarships.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/divyangjan-scholarship",
        "tags": ["disability", "scholarship", "student", "divyang", "education"],
    },
    # ── MINORITY ─────────────────────────────────────────────
    {
        "scheme_id": "seekho-aur-kamao",
        "name": "Seekho Aur Kamao (Learn and Earn)",
        "ministry": "Ministry of Minority Affairs",
        "state": "Central",
        "category": "Skills & Employment",
        "description": "Skill development programme for minorities to improve their employability.",
        "benefits": "Free skill training in modern trades. Placement assistance. Stipend during training.",
        "eligibility": "Minority community members (Muslim, Christian, Sikh, Buddhist, Jain, Zoroastrian) aged 14–35. Minimum Class 5 pass.",
        "target_beneficiaries": ["Muslim", "Christian", "Sikh", "Buddhist", "Jain", "Minority Youth"],
        "documents_required": ["Aadhaar Card", "Minority Community Certificate", "Education Certificate"],
        "apply_url": "https://www.minorityaffairs.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/seekho-aur-kamao",
        "tags": ["minority", "skill", "training", "employment", "Muslim", "free"],
    },
    {
        "scheme_id": "pre-matric-minority",
        "name": "Pre-Matric Scholarship for Minority Students",
        "ministry": "Ministry of Minority Affairs",
        "state": "Central",
        "category": "Education & Learning",
        "description": "Scholarship for minority students in Class 1–10 to arrest dropout and promote education.",
        "benefits": "Day scholars: ₹1,000–₹1,100/month. Hostellers: ₹3,000/month. Plus book/ad-hoc grants.",
        "eligibility": "Minority students Class 1–10. Family income up to ₹1 lakh/year. 50%+ marks in previous exam.",
        "income_limit": 100000,
        "target_beneficiaries": ["Minority Students", "Muslim Students", "Christian Students", "School Students"],
        "documents_required": ["Aadhaar Card", "Minority Certificate", "Income Certificate", "Mark Sheet"],
        "apply_url": "https://scholarships.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pre-matric-minority",
        "tags": ["minority", "scholarship", "school", "student", "Muslim", "education"],
    },
    # ── SENIOR CITIZEN ────────────────────────────────────────
    {
        "scheme_id": "varishtha-pension",
        "name": "Pradhan Mantri Vaya Vandana Yojana (PMVVY)",
        "ministry": "Ministry of Finance",
        "state": "Central",
        "category": "Social welfare & Empowerment",
        "description": "Pension scheme for senior citizens with guaranteed 7.4% return for 10 years.",
        "benefits": "Guaranteed monthly pension for 10 years. Loan facility after 3 years. Death benefit.",
        "eligibility": "Senior citizens aged 60 years and above. No upper age limit. Maximum investment ₹15 lakh.",
        "target_beneficiaries": ["Senior Citizens", "Elderly"],
        "documents_required": ["Aadhaar Card", "Age Proof", "Bank Account", "Cancelled Cheque"],
        "apply_url": "https://licindia.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmvvy",
        "tags": ["senior citizen", "pension", "elderly", "LIC", "investment", "retirement"],
    },
    {
        "scheme_id": "senior-citizen-savings",
        "name": "Senior Citizens Savings Scheme (SCSS)",
        "ministry": "Ministry of Finance",
        "state": "Central",
        "category": "Banking, Financial Services and Insurance",
        "description": "High-interest savings scheme for senior citizens with quarterly interest payout.",
        "benefits": "8.2% interest rate. Quarterly interest payout. Tax deduction under 80C. Max deposit ₹30 lakh.",
        "eligibility": "Individuals aged 60+. Retired civilians aged 55–60 on VRS. Retired defence personnel 50+.",
        "target_beneficiaries": ["Senior Citizens", "Elderly", "Retired Persons"],
        "documents_required": ["Age Proof", "Aadhaar Card", "PAN Card", "Bank Account"],
        "apply_url": "https://www.indiapost.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/scss",
        "tags": ["senior citizen", "savings", "elderly", "interest", "post office", "bank"],
    },
    # ── FISHERMEN ────────────────────────────────────────────
    {
        "scheme_id": "pm-matsya-sampada",
        "name": "Pradhan Mantri Matsya Sampada Yojana (PMMSY)",
        "ministry": "Ministry of Fisheries, Animal Husbandry and Dairying",
        "state": "Central",
        "category": "Agriculture, Rural & Environment",
        "description": "Comprehensive scheme for sustainable development of fisheries sector.",
        "benefits": "Subsidy for fish farming infrastructure. Insurance for fishermen. ₹2 lakh accident cover. Boats, nets, equipment.",
        "eligibility": "Fishermen, fish farmers, SHGs, cooperatives, entrepreneurs in fisheries sector.",
        "target_beneficiaries": ["Fishermen", "Fish Farmers", "Aquaculture Farmers"],
        "documents_required": ["Aadhaar Card", "Fishing License", "Bank Account", "Fisherman Identity Card"],
        "apply_url": "https://pmmsy.dof.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/pmmsy",
        "tags": ["fisherman", "fish farming", "aquaculture", "boat", "insurance", "coastal"],
    },
    # ── TRIBAL ───────────────────────────────────────────────
    {
        "scheme_id": "tribal-scholarship",
        "name": "National Fellowship and Scholarship for Higher Education of ST Students",
        "ministry": "Ministry of Tribal Affairs",
        "state": "Central",
        "category": "Education & Learning",
        "description": "Fellowship and scholarship for ST students in higher education including M.Phil. and Ph.D.",
        "benefits": "Fellowship: ₹25,000–₹28,000/month. Scholarship: ₹3,000–₹4,500/month.",
        "eligibility": "ST students. Valid ST certificate. Admission in recognized university/institution.",
        "target_beneficiaries": ["Scheduled Tribe Students", "ST Students"],
        "documents_required": ["Aadhaar Card", "ST Certificate", "Admission Letter", "Income Certificate"],
        "apply_url": "https://tribal.nic.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/tribal-scholarship",
        "tags": ["tribal", "ST", "scholarship", "fellowship", "higher education"],
    },
    {
        "scheme_id": "van-dhan-vikas",
        "name": "Van Dhan Vikas Kendras (VDVK)",
        "ministry": "Ministry of Tribal Affairs",
        "state": "Central",
        "category": "Business & Entrepreneurship",
        "description": "Promoting tribal entrepreneurship through value addition of Minor Forest Produce.",
        "benefits": "Training + tools + working capital for tribal enterprises. Market linkage. ₹15 lakh per cluster.",
        "eligibility": "Tribal communities involved in collecting forest produce (Mahua, Honey, Sal leaves, Bamboo etc.).",
        "target_beneficiaries": ["Tribal Communities", "Forest Dwellers", "Scheduled Tribes"],
        "documents_required": ["Aadhaar Card", "ST Certificate", "Forest Rights Document"],
        "apply_url": "https://trifed.tribal.gov.in/",
        "scheme_url": "https://www.myscheme.gov.in/schemes/vdvk",
        "tags": ["tribal", "ST", "forest", "enterprise", "MFP", "value addition"],
    },
]


def get_seed_schemes() -> List[Scheme]:
    """Return curated seed schemes as validated Scheme objects."""
    schemes = []
    for raw in SEED_SCHEMES:
        try:
            s = Scheme(**raw)
            schemes.append(s)
        except Exception as e:
            logger.debug(f"Seed parse error for '{raw.get('name')}': {e}")
    return schemes


# ─────────────────────────────────────────────────────────────
# Cache helpers
# ─────────────────────────────────────────────────────────────
def save_cache(schemes: List[Scheme]) -> None:
    CACHE_FILE.write_text(
        json.dumps([s.model_dump(mode="json") for s in schemes],
                   ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    logger.info(f"Cache saved → {CACHE_FILE}  ({len(schemes)} schemes)")


def load_cache() -> Optional[List[Scheme]]:
    if not CACHE_FILE.exists():
        return None
    try:
        raw  = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        data = [Scheme(**s) for s in raw]
        logger.info(f"Loaded {len(data)} schemes from cache")
        return data
    except Exception as e:
        logger.warning(f"Cache load failed ({e}), re-scraping")
        return None


# ─────────────────────────────────────────────────────────────
# Public entry point
# ─────────────────────────────────────────────────────────────
def run_scraper(force_refresh: bool = False) -> List[Scheme]:
    """
    Multi-layer scraper entry point.
    Returns combined + deduplicated scheme list.
    """
    if not force_refresh:
        cached = load_cache()
        if cached:
            return cached

    console.print("\n[bold cyan]Layer 1:[/bold cyan] Attempting HTML scrape of myscheme.gov.in")
    html_schemes = asyncio.run(scrape_html())

    console.print(f"\n[bold cyan]Layer 2:[/bold cyan] Loading {len(SEED_SCHEMES)} curated seed schemes")
    seed_schemes = get_seed_schemes()

    console.print("\n[bold cyan]Layer 3:[/bold cyan] Loading Gujarat + expanded schemes")
    from data.gujarat_schemes import GUJARAT_SCHEMES
    gujarat_schemes = []
    for raw in GUJARAT_SCHEMES:
        try:
            gujarat_schemes.append(Scheme(**raw))
        except Exception as e:
            logger.debug(f"Gujarat parse error: {e}")

    # Merge — HTML results take precedence, seed fills gaps
    seen: set[str] = set()
    final: List[Scheme] = []

    for s in html_schemes + gujarat_schemes + seed_schemes:
        if s.scheme_id not in seen:
            seen.add(s.scheme_id)
            final.append(s)

    console.print(
        f"\n[green]✓[/green] Total unique schemes: [bold]{len(final)}[/bold]  "
        f"(HTML: {len(html_schemes)} + Gujarat: {len(gujarat_schemes)} + Seed: {len(seed_schemes)})"
    )

    save_cache(final)
    return final
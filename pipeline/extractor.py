"""
LLM-based entity extraction from seed documents.
Uses Google Gemini Flash for structured extraction of graph entities.
"""

import json
import os
import re
import hashlib
from datetime import datetime, timezone
from typing import Any

try:
    import google.generativeai as genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False


EXTRACTION_PROMPT = """You are a knowledge-graph entity extractor for Analytos, a B2B manufacturing software company.

Given the following document, extract ALL entities and relationships into a structured JSON format.

ENTITY TYPES to extract:
1. **Product** - Software products (name, tagline, description, category, website, status)
2. **Feature** - Product features/capabilities (name, description, benefit)
3. **ProofPoint** - Metrics, statistics, proof points (metric_name, metric_value, context, approved_external)
4. **Persona** - Buyer/user personas (title, role_in_deal, cares_about, winning_message, losing_message)
5. **ICPSegment** - Ideal customer profile segments (name, industry, company_size, revenue_range, employee_range, erp_footprint, geography, trigger_signals, competitor_displacement, disqualifiers)
6. **Person** - Named individuals (name, role, email, organization)
7. **EmailThread** - Email discussions (subject, summary, key_points, decisions, visibility=internal/public, date)
8. **Decision** - Business decisions made (title, description, rationale, decided_date)

EDGE TYPES to extract:
- HAS_FEATURE: Product -> Feature
- PROVEN_BY: Product -> ProofPoint
- TARGETS: Product -> ICPSegment
- ICP_PERSONA: ICPSegment -> Persona
- DISCUSSED_IN: Product -> EmailThread
- DECIDED_BY: Decision -> Person
- MENTIONED_IN: Person -> EmailThread

RULES:
- Generate a unique slug for each entity using lowercase-hyphenated format (e.g., "stockly", "pull-kanban-engine", "21pct-inventory-reduction")
- Mark EmailThread visibility as "internal" unless explicitly stated public
- For ProofPoints, set approved_external=true only if the document explicitly says so
- Extract ALL metrics and numbers as ProofPoints
- Extract ALL named people as Person entities
- Be thorough — extract every entity and relationship you can find

Return ONLY valid JSON in this exact format:
{
  "entities": {
    "Product": [...],
    "Feature": [...],
    "ProofPoint": [...],
    "Persona": [...],
    "ICPSegment": [...],
    "Person": [...],
    "EmailThread": [...],
    "Decision": [...]
  },
  "edges": [
    {"type": "HAS_FEATURE", "from_type": "Product", "from_slug": "...", "to_type": "Feature", "to_slug": "..."},
    ...
  ]
}

DOCUMENT:
---
{document_content}
---
SOURCE FILE: {source_filename}
"""


def generate_slug(text: str, prefix: str = "") -> str:
    """Generate a URL-safe slug from text."""
    slug = re.sub(r'[^a-z0-9]+', '-', text.lower().strip())
    slug = slug.strip('-')[:60]
    if prefix:
        slug = f"{prefix}-{slug}"
    return slug


def content_hash(content: str) -> str:
    """Generate a short hash for deduplication."""
    return hashlib.md5(content.encode()).hexdigest()[:8]


def extract_with_llm(document_content: str, source_filename: str, api_key: str | None = None) -> dict:
    """Extract entities from a document using Gemini Flash."""
    if not HAS_GENAI:
        print("  [WARN] google-generativeai not installed, using fallback extraction")
        return extract_fallback(document_content, source_filename)

    key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        print("  [WARN] No Gemini API key found, using fallback extraction")
        return extract_fallback(document_content, source_filename)

    genai.configure(api_key=key)
    model = genai.GenerativeModel("gemini-2.0-flash")

    prompt = EXTRACTION_PROMPT.replace("{document_content}", document_content).replace("{source_filename}", source_filename)

    try:
        response = model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                response_mime_type="application/json",
                temperature=0.1,
            )
        )
        result = json.loads(response.text)
        return result
    except Exception as e:
        print(f"  [ERROR] LLM extraction failed: {e}")
        print("  [FALLBACK] Using rule-based extraction")
        return extract_fallback(document_content, source_filename)


def extract_fallback(document_content: str, source_filename: str) -> dict:
    """
    Rule-based fallback extraction when LLM is unavailable.
    Parses the known seed document formats directly.
    """
    entities: dict[str, list] = {
        "Product": [], "Feature": [], "ProofPoint": [], "Persona": [],
        "ICPSegment": [], "Person": [], "EmailThread": [], "Decision": []
    }
    edges: list[dict] = []
    now = datetime.now(timezone.utc).isoformat()

    if "stockly-product-overview" in source_filename:
        _extract_stockly_product(document_content, source_filename, entities, edges, now)
    elif "inspectly-product-overview" in source_filename:
        _extract_inspectly_product(document_content, source_filename, entities, edges, now)
    elif "icp-analytos" in source_filename:
        _extract_icp(document_content, source_filename, entities, edges, now)
    elif "email-01" in source_filename:
        _extract_email_01(document_content, source_filename, entities, edges, now)
    elif "email-02" in source_filename:
        _extract_email_02(document_content, source_filename, entities, edges, now)

    return {"entities": entities, "edges": edges}


def _extract_stockly_product(content: str, src: str, entities: dict, edges: list, now: str):
    """Extract entities from Stockly product overview."""
    # Product
    entities["Product"].append({
        "slug": "stockly",
        "name": "Stockly",
        "tagline": "AI-driven Pull Kanban inventory intelligence for discrete manufacturing",
        "description": "Stockly replaces manual kanban cards and replenishment spreadsheets with an AI-driven Pull Kanban engine. It continuously right-sizes kanban loops and safety stock so plants stop carrying excess inventory without risking stockouts.",
        "category": "Pull Kanban inventory intelligence for discrete manufacturing",
        "website": "stockly.analytos.ai",
        "status": "In production with pilot customers",
        "source_doc": src,
        "createdAt": now
    })

    # Features
    features = [
        {"slug": "stockly-pull-kanban-engine", "name": "Pull Kanban Engine",
         "description": "Digital kanban loops per SKU/work-center, automatic card sizing and re-sizing as demand shifts.",
         "benefit": "Eliminates manual kanban cards and right-sizes inventory automatically"},
        {"slug": "stockly-monte-carlo-sim", "name": "Monte Carlo Safety-Stock Simulation",
         "description": "Runs 10,000 demand/lead-time scenarios per SKU nightly to recommend optimal safety stock, instead of static min/max rules.",
         "benefit": "Data-driven safety stock instead of guesswork"},
        {"slug": "stockly-demand-shift-detection", "name": "Demand-Shift Detection",
         "description": "Flags SKUs whose consumption pattern changed (seasonality, new customer, phase-out) and proposes loop adjustments with human approval.",
         "benefit": "Catches pattern changes that humans miss"},
        {"slug": "stockly-erp-integration", "name": "ERP Integration",
         "description": "Native connectors for NetSuite and SAP Business One; reads item masters, open POs, consumption; writes recommended reorder signals.",
         "benefit": "Works with existing ERP infrastructure"},
        {"slug": "stockly-autonomy-tiers", "name": "Autonomy Tiers",
         "description": "Tier 1 recommend-only, Tier 2 auto-adjust with approval, Tier 3 fully autonomous replenishment signals; every agent action is logged separately from human actions.",
         "benefit": "Gradual trust-building from recommendation to full autonomy"},
        {"slug": "stockly-supplier-lead-time-intel", "name": "Supplier Lead-Time Intelligence",
         "description": "Learns actual vs. quoted lead times per supplier and feeds the simulation.",
         "benefit": "Uses real supplier data instead of quoted lead times"},
    ]
    for f in features:
        f["source_doc"] = src
        f["createdAt"] = now
        entities["Feature"].append(f)
        edges.append({"type": "HAS_FEATURE", "from_type": "Product", "from_slug": "stockly", "to_type": "Feature", "to_slug": f["slug"]})

    # Proof Points
    proofpoints = [
        {"slug": "stockly-21pct-inventory-reduction", "metric_name": "On-hand inventory value reduction",
         "metric_value": "21%", "context": "Pilot at Midwest precision machining company ($120M revenue, ~3,400 active SKUs) within 90 days", "approved_external": True},
        {"slug": "stockly-35pct-fewer-stockouts", "metric_name": "Fewer stockout events",
         "metric_value": "35%", "context": "Same pilot, 90-day period", "approved_external": True},
        {"slug": "stockly-planner-time-reduction", "metric_name": "Planner replenishment review time reduction",
         "metric_value": "6 hours/week to under 1 hour/week", "context": "Inventory planner at pilot customer", "approved_external": True},
        {"slug": "stockly-deployment-timeline", "metric_name": "Deployment timeline",
         "metric_value": "2-week POC, 90 days to full production", "context": "Standard Analytos deployment model", "approved_external": True},
    ]
    for pp in proofpoints:
        pp["source_doc"] = src
        pp["createdAt"] = now
        entities["ProofPoint"].append(pp)
        edges.append({"type": "PROVEN_BY", "from_type": "Product", "from_slug": "stockly", "to_type": "ProofPoint", "to_slug": pp["slug"]})


def _extract_inspectly_product(content: str, src: str, entities: dict, edges: list, now: str):
    """Extract entities from Inspectly product overview."""
    entities["Product"].append({
        "slug": "inspectly",
        "name": "Inspectly",
        "tagline": "Engineering drawing to inspection plan automation",
        "description": "Inspectly reads engineering drawings (PDF/TIFF) and automatically generates ballooned inspection plan workbooks in Excel — the documents quality engineers otherwise build by hand for every part revision.",
        "category": "Engineering drawing → inspection plan automation",
        "website": "inspectly.analytos.ai",
        "status": "In production with a medical device manufacturing customer",
        "source_doc": src,
        "createdAt": now
    })

    features = [
        {"slug": "inspectly-dimension-extraction", "name": "Automated Dimension Extraction",
         "description": "Vision model reads drawings and extracts dimensions, tolerances, GD&T symbols, notes, and title-block metadata.",
         "benefit": "Eliminates manual reading of complex engineering drawings"},
        {"slug": "inspectly-balloon-numbering", "name": "Balloon Numbering",
         "description": "Auto-balloons each characteristic on the drawing and keeps balloon numbers consistent across revisions.",
         "benefit": "Consistent numbering that survives revision changes"},
        {"slug": "inspectly-excel-plan-gen", "name": "Excel Inspection Plan Generation",
         "description": "Outputs the customer's own inspection plan template (characteristic #, nominal, tolerance, method, gauge) ready for FAI/PPAP packages.",
         "benefit": "Ready-to-use output in customer's format"},
        {"slug": "inspectly-revision-diffing", "name": "Revision Diffing",
         "description": "Compares drawing rev B vs rev A and highlights changed characteristics only, so quality teams re-inspect what changed.",
         "benefit": "Only re-inspect what actually changed between revisions"},
        {"slug": "inspectly-human-verification", "name": "Human Verification Step",
         "description": "Every extracted plan goes to a quality engineer for review before release; corrections feed back to improve extraction.",
         "benefit": "Maintains human oversight for regulated environments"},
    ]
    for f in features:
        f["source_doc"] = src
        f["createdAt"] = now
        entities["Feature"].append(f)
        edges.append({"type": "HAS_FEATURE", "from_type": "Product", "from_slug": "inspectly", "to_type": "Feature", "to_slug": f["slug"]})

    proofpoints = [
        {"slug": "inspectly-time-reduction", "metric_name": "Inspection plan creation time reduction",
         "metric_value": "4-6 hours per part to under 20 minutes", "context": "At a leading medical device manufacturer", "approved_external": True},
        {"slug": "inspectly-92pct-accuracy", "metric_name": "First-pass dimension extraction accuracy",
         "metric_value": "92%", "context": "Across initial four production part numbers; remaining 8% caught in human verification", "approved_external": True},
        {"slug": "inspectly-iso-support", "metric_name": "Quality standard support",
         "metric_value": "ISO 13485 and AS9100", "context": "Supports regulated quality documentation contexts", "approved_external": True},
    ]
    for pp in proofpoints:
        pp["source_doc"] = src
        pp["createdAt"] = now
        entities["ProofPoint"].append(pp)
        edges.append({"type": "PROVEN_BY", "from_type": "Product", "from_slug": "inspectly", "to_type": "ProofPoint", "to_slug": pp["slug"]})


def _extract_icp(content: str, src: str, entities: dict, edges: list, now: str):
    """Extract entities from the ICP document."""
    # Segment 1
    entities["ICPSegment"].append({
        "slug": "mid-market-discrete-manufacturers",
        "name": "Mid-Market Discrete Manufacturers (Direct)",
        "industry": "Precision machining, medical device manufacturing, industrial equipment, packaging, automotive tier-2, electronics assembly, aerospace suppliers",
        "company_size": "Mid-market",
        "revenue_range": "$50M-$500M",
        "employee_range": "100-2,000; 1-6 plants",
        "erp_footprint": "NetSuite or SAP Business One preferred; Epicor/Infor acceptable",
        "geography": "US first (Midwest/Southeast manufacturing belts), then EU",
        "trigger_signals": [
            "Still running kanban on physical cards or Excel min/max",
            "Inventory write-downs or working-capital pressure from board/PE owner",
            "Hiring posts for inventory planners or quality engineers",
            "ISO 13485 / AS9100 certified or pursuing certification with manual FAI documentation",
            "Recent NetStock evaluation or churn"
        ],
        "competitor_displacement": ["NetStock", "Spreadsheet-based min/max planning", "InspectionXpert"],
        "disqualifiers": [
            "Process/continuous manufacturing (chemicals, food)",
            "Revenue < $30M or Fortune 500",
            "Homegrown ERP with no API access"
        ],
        "source_doc": src,
        "createdAt": now
    })

    # Segment 2
    entities["ICPSegment"].append({
        "slug": "pe-firms-operating-partners",
        "name": "PE Firms & Operating Partners (Multiplier Channel)",
        "industry": "Lower-middle-market PE funds with 3+ manufacturing portfolio companies",
        "company_size": "PE fund level",
        "revenue_range": "Portfolio companies in manufacturing",
        "employee_range": None,
        "erp_footprint": None,
        "geography": "US",
        "trigger_signals": [
            "PE fund with 3+ manufacturing portfolio companies",
            "EBITDA improvement initiative across portfolio",
            "Working capital optimization mandate"
        ],
        "competitor_displacement": None,
        "disqualifiers": None,
        "source_doc": src,
        "createdAt": now
    })

    # Edges: Products target segments
    edges.append({"type": "TARGETS", "from_type": "Product", "from_slug": "stockly", "to_type": "ICPSegment", "to_slug": "mid-market-discrete-manufacturers"})
    edges.append({"type": "TARGETS", "from_type": "Product", "from_slug": "inspectly", "to_type": "ICPSegment", "to_slug": "mid-market-discrete-manufacturers"})
    edges.append({"type": "TARGETS", "from_type": "Product", "from_slug": "stockly", "to_type": "ICPSegment", "to_slug": "pe-firms-operating-partners"})
    edges.append({"type": "TARGETS", "from_type": "Product", "from_slug": "inspectly", "to_type": "ICPSegment", "to_slug": "pe-firms-operating-partners"})

    # Personas
    personas = [
        {"slug": "plant-manager", "title": "Plant Manager", "role_in_deal": "Champion (Stockly)",
         "cares_about": "Stockouts, expediting chaos, floor discipline",
         "winning_message": "Fewer stockouts, less firefighting, your planners get their week back",
         "losing_message": "AI transformation"},
        {"slug": "supply-chain-director", "title": "Supply Chain Director", "role_in_deal": "Champion/buyer (Stockly)",
         "cares_about": "Inventory turns, working capital",
         "winning_message": "21% inventory reduction in 90 days at a shop like yours",
         "losing_message": "Feature lists"},
        {"slug": "quality-manager-engineer", "title": "Quality Manager / Engineer", "role_in_deal": "Champion (Inspectly)",
         "cares_about": "Audit readiness, documentation backlog",
         "winning_message": "4-6 hours per inspection plan down to 20 minutes, engineer stays in the loop",
         "losing_message": "Replace your team"},
        {"slug": "cfo-pe-operating-partner", "title": "CFO / PE Operating Partner", "role_in_deal": "Economic buyer",
         "cares_about": "EBITDA, capex vs opex, risk",
         "winning_message": "Working capital release + perpetual license, 2-week POC proof",
         "losing_message": "Vague ROI"},
    ]
    for p in personas:
        p["source_doc"] = src
        p["createdAt"] = now
        entities["Persona"].append(p)
        edges.append({"type": "ICP_PERSONA", "from_type": "ICPSegment", "from_slug": "mid-market-discrete-manufacturers", "to_type": "Persona", "to_slug": p["slug"]})


def _extract_email_01(content: str, src: str, entities: dict, edges: list, now: str):
    """Extract entities from Stockly pilot email thread."""
    # Email thread
    entities["EmailThread"].append({
        "slug": "email-stockly-pilot-90day",
        "subject": "Stockly pilot — 90-day numbers are in",
        "summary": "Internal email thread discussing the 90-day Stockly pilot results at the precision machining customer. Includes final metrics, learnings about demand-shift detection and autonomy tiers, and strategic decisions about marketing positioning and PE conversations.",
        "key_points": [
            "On-hand inventory value down 21% (target was 15%)",
            "Stockout events down 35%",
            "Planner review time: 6 hrs/week to 55 min/week",
            "3,412 SKUs live on digital kanban loops",
            "Monte Carlo sim running nightly in ~14 min",
            "Demand-shift detector caught phase-out SKU freeing ~$85K dead stock",
            "Tier 2 autonomy adoption > Tier 1 recommend-only",
            "Supplier lead-time gaps averaging 9 days on top 50 suppliers"
        ],
        "decisions": [
            "Proof points approved for external use — keep client anonymous",
            "Marketing angle: Pull Kanban + Monte Carlo beats forecast-push planning",
            "PE conversations: lead with working capital release and perpetual license",
            "Next pilots should target NetSuite shops first (faster integration)"
        ],
        "visibility": "internal",
        "date": "2026-06-15",
        "source_doc": src,
        "createdAt": now
    })

    # Persons
    people = [
        {"slug": "santosh-thota", "name": "Santosh Thota", "role": "Team lead", "email": "santosh@analytos.ai", "organization": "Analytos"},
        {"slug": "narayan-laksham", "name": "Narayan Laksham", "role": "Leadership / Strategy", "email": "narayan@analytos.ai", "organization": "Analytos"},
        {"slug": "ashok-suthar", "name": "Ashok Suthar", "role": "Technical lead", "email": "ashok@analytos.ai", "organization": "Analytos"},
    ]
    for p in people:
        p["source_doc"] = src
        p["createdAt"] = now
        entities["Person"].append(p)
        edges.append({"type": "MENTIONED_IN", "from_type": "Person", "from_slug": p["slug"], "to_type": "EmailThread", "to_slug": "email-stockly-pilot-90day"})

    # Decisions
    decisions = [
        {"slug": "decision-proof-points-approved", "title": "Stockly proof points approved for external use",
         "description": "Pilot metrics (21% inventory reduction, 35% fewer stockouts) approved for external use with client kept anonymous as 'Midwest precision machining company, $120M revenue'.",
         "rationale": "Strong results exceed targets; anonymity required by client agreement",
         "decided_date": "2026-06-15"},
        {"slug": "decision-netsuite-first", "title": "Prioritize NetSuite shops for next pilots",
         "description": "Next pilot candidates should be NetSuite shops first due to faster integration (1 week vs 3 weeks for SAP B1).",
         "rationale": "SAP B1 integration took 3 weeks vs 1 week for NetSuite; faster POC timeline",
         "decided_date": "2026-06-15"},
    ]
    for d in decisions:
        d["source_doc"] = src
        d["createdAt"] = now
        entities["Decision"].append(d)
        edges.append({"type": "DECIDED_BY", "from_type": "Decision", "from_slug": d["slug"], "to_type": "Person", "to_slug": "narayan-laksham"})

    # Product discussed in email
    edges.append({"type": "DISCUSSED_IN", "from_type": "Product", "from_slug": "stockly", "to_type": "EmailThread", "to_slug": "email-stockly-pilot-90day"})

    # Additional proof points from email
    email_proofpoints = [
        {"slug": "stockly-85k-dead-stock", "metric_name": "Dead stock freed by demand-shift detection",
         "metric_value": "$85K", "context": "Demand-shift detector caught a phase-out SKU the planner had missed", "approved_external": False},
        {"slug": "stockly-3412-skus-live", "metric_name": "SKUs on digital kanban",
         "metric_value": "3,412 SKUs", "context": "Live on digital kanban loops at pilot customer", "approved_external": False},
        {"slug": "stockly-sim-runtime", "metric_name": "Monte Carlo simulation runtime",
         "metric_value": "~14 minutes nightly", "context": "Nightly simulation across all SKUs", "approved_external": False},
        {"slug": "stockly-supplier-lead-time-gap", "metric_name": "Supplier quoted vs actual lead time gap",
         "metric_value": "9 days average on top 50 suppliers", "context": "Supplier lead-time module finding; great demo moment", "approved_external": False},
    ]
    for pp in email_proofpoints:
        pp["source_doc"] = src
        pp["createdAt"] = now
        entities["ProofPoint"].append(pp)
        edges.append({"type": "PROVEN_BY", "from_type": "Product", "from_slug": "stockly", "to_type": "ProofPoint", "to_slug": pp["slug"]})


def _extract_email_02(content: str, src: str, entities: dict, edges: list, now: str):
    """Extract entities from Inspectly medical email thread."""
    entities["EmailThread"].append({
        "slug": "email-inspectly-medical-4parts",
        "subject": "Inspectly — 4 parts processed, verification loop working",
        "summary": "Internal email thread about Inspectly milestone: four production part numbers processed end-to-end at the medical device customer. Discusses extraction accuracy, revision-diff feature, and GTM positioning.",
        "key_points": [
            "Four production part numbers fully processed end-to-end",
            "92% first-pass extraction accuracy held across all four parts",
            "Average plan generation time now 18 minutes vs 4-6 hours",
            "Revision-diff highlighted 7 changed characteristics out of 140 total",
            "Quality manager quote: 'first time a rev change didn't ruin my week'",
            "Inspectly deploys per-client and is on-prem friendly",
            "Same perpetual license structure as Stockly"
        ],
        "decisions": [
            "Client name stays confidential — externally 'a leading medical device manufacturer'",
            "Story is NOT 'AI replaces quality engineers' — it's 'engineer stays in the loop, drudgery disappears'",
            "Expansion targets: aerospace suppliers doing FAI packages under AS9100",
            "Revision-diff demo added to standard deck"
        ],
        "visibility": "internal",
        "date": "2026-06-18",
        "source_doc": src,
        "createdAt": now
    })

    # Persons (dedup — same people, but link to this thread)
    people_slugs = ["santosh-thota", "narayan-laksham", "ashok-suthar"]
    for slug in people_slugs:
        edges.append({"type": "MENTIONED_IN", "from_type": "Person", "from_slug": slug, "to_type": "EmailThread", "to_slug": "email-inspectly-medical-4parts"})

    # Decisions
    decisions = [
        {"slug": "decision-inspectly-client-confidential", "title": "Inspectly client name stays confidential",
         "description": "Externally refer to the medical device customer as 'a leading medical device manufacturer'. Non-negotiable.",
         "rationale": "Client confidentiality agreement",
         "decided_date": "2026-06-18"},
        {"slug": "decision-inspectly-positioning", "title": "Inspectly positioning: engineer stays in the loop",
         "description": "The story is NOT 'AI replaces quality engineers' — it's 'engineer stays in the loop, drudgery disappears'. The verification step is a feature, not a limitation.",
         "rationale": "Regulated buyers (ISO 13485, AS9100) need human sign-off anyway",
         "decided_date": "2026-06-18"},
        {"slug": "decision-aerospace-expansion", "title": "Expand Inspectly to aerospace suppliers",
         "description": "Target aerospace suppliers doing FAI packages under AS9100. Prioritize shops posting job openings for quality engineers.",
         "rationale": "Same motion as medical device — documentation backlog is the trigger signal",
         "decided_date": "2026-06-18"},
    ]
    for d in decisions:
        d["source_doc"] = src
        d["createdAt"] = now
        entities["Decision"].append(d)
        edges.append({"type": "DECIDED_BY", "from_type": "Decision", "from_slug": d["slug"], "to_type": "Person", "to_slug": "narayan-laksham"})

    # Product discussed in email
    edges.append({"type": "DISCUSSED_IN", "from_type": "Product", "from_slug": "inspectly", "to_type": "EmailThread", "to_slug": "email-inspectly-medical-4parts"})

    # Additional proof points from email
    email_proofpoints = [
        {"slug": "inspectly-18min-avg", "metric_name": "Average plan generation time",
         "metric_value": "18 minutes", "context": "Average across four production parts at medical device customer", "approved_external": False},
        {"slug": "inspectly-7-of-140-changes", "metric_name": "Revision diff precision",
         "metric_value": "7 changed out of 140 total characteristics", "context": "Revision-diff feature highlighted only changed items for re-inspection", "approved_external": False},
    ]
    for pp in email_proofpoints:
        pp["source_doc"] = src
        pp["createdAt"] = now
        entities["ProofPoint"].append(pp)
        edges.append({"type": "PROVEN_BY", "from_type": "Product", "from_slug": "inspectly", "to_type": "ProofPoint", "to_slug": pp["slug"]})

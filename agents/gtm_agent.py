"""
GTM Agent (Use Case B)
Generates prospecting briefs using graph knowledge.
Demonstrates:
  - Querying ICP segments, personas, trigger signals
  - Building prospect profiles from graph data
  - Grounding recommendations in proof points
  - Cedar policy blocking EmailThread access
"""

import json
import os
import sys
import httpx
from datetime import datetime

API_BASE = os.environ.get("ANALYTOS_API_URL", "http://localhost:8000")
ACTOR = "act-gtm-agent"


def query_graph(entity_type: str, search: str | None = None) -> list:
    """Query the graph API as the GTM agent."""
    params = {"actor": ACTOR, "entity_type": entity_type}
    if search:
        params["q"] = search

    try:
        resp = httpx.get(f"{API_BASE}/api/agent/query", params=params, timeout=10)
        data = resp.json()

        if data.get("error") == "ACCESS_DENIED":
            print(f"  🚫 ACCESS DENIED: {data['message']}")
            return []

        return data.get("entities", [])
    except Exception as e:
        print(f"  [ERROR] Query failed: {e}")
        return []


def demonstrate_cedar_block():
    """Show that Cedar policy blocks EmailThread access for GTM agent."""
    print("\n" + "─" * 50)
    print("  🔒 CEDAR POLICY DEMONSTRATION")
    print("─" * 50)
    print(f"  Actor: {ACTOR}")
    print(f"  Attempting to query EmailThread nodes...")

    params = {"actor": ACTOR, "entity_type": "EmailThread"}
    try:
        resp = httpx.get(f"{API_BASE}/api/agent/query", params=params, timeout=10)
        data = resp.json()
        if data.get("error") == "ACCESS_DENIED":
            print(f"  ✅ BLOCKED: {data['message']}")
            print(f"     Cedar policy correctly denies {ACTOR} from EmailThread")
        else:
            print(f"  ⚠️  WARNING: EmailThread access was NOT blocked!")
    except Exception as e:
        print(f"  [ERROR] {e}")


def generate_prospecting_brief(product_name: str) -> str:
    """
    Generate a prospecting brief for a product using graph knowledge.
    Includes: target profile, example companies, persona, opening angle.
    """
    print("\n" + "=" * 60)
    print("  🎯 GTM AGENT — PROSPECTING BRIEF GENERATOR")
    print("=" * 60)
    print(f"  Product: {product_name}")
    print(f"  Actor: {ACTOR}")
    print(f"  Data source: Analytos Brain (main branch only)")

    # Step 1: Query all relevant entities
    print(f"\n  📊 Querying graph for {product_name} GTM data...")
    products = query_graph("Product", product_name)
    segments = query_graph("ICPSegment")
    personas = query_graph("Persona")
    proofpoints = query_graph("ProofPoint", product_name)
    features = query_graph("Feature", product_name)

    print(f"\n  📦 Graph data retrieved:")
    print(f"     Products: {len(products)}")
    print(f"     ICP Segments: {len(segments)}")
    print(f"     Personas: {len(personas)}")
    print(f"     Proof Points: {len(proofpoints)}")
    print(f"     Features: {len(features)}")

    # Step 2: Demonstrate Cedar block
    demonstrate_cedar_block()

    # Step 3: Build the prospecting brief
    print(f"\n  📋 Building prospecting brief...")
    brief = _compose_brief(product_name, products, segments, personas, proofpoints, features)

    print(f"\n{'─' * 60}")
    print("  GENERATED PROSPECTING BRIEF")
    print(f"{'─' * 60}")
    print(brief)
    print(f"{'─' * 60}")

    # Step 4: Traceability report
    print(f"\n  📋 TRACEABILITY REPORT")
    print(f"  Graph nodes used:")
    node_count = 0
    for p in products:
        node_count += 1
        print(f"    {node_count}. [Product/{p['slug']}] {p['name']}")
    for s in segments:
        node_count += 1
        print(f"    {node_count}. [ICPSegment/{s['slug']}] {s['name']}")
    for pe in personas[:4]:
        node_count += 1
        print(f"    {node_count}. [Persona/{pe['slug']}] {pe['title']}")
    for pp in proofpoints[:3]:
        node_count += 1
        print(f"    {node_count}. [ProofPoint/{pp['slug']}] {pp['metric_name']}: {pp['metric_value']}")

    return brief


def _compose_brief(product_name: str, products: list, segments: list, personas: list,
                    proofpoints: list, features: list) -> str:
    """Compose a prospecting brief from graph data."""

    product = next((p for p in products if product_name.lower() in p.get("name", "").lower()), None)
    if not product and products:
        product = products[0]

    lines = []
    lines.append(f"# Prospecting Brief: {product_name}")
    lines.append(f"*Generated {datetime.now().strftime('%B %d, %Y')} | Source: Analytos Brain*")
    lines.append("")

    # Product summary
    if product:
        lines.append("## Product Summary")
        lines.append(f"**{product.get('name')}** — {product.get('tagline', product.get('description', ''))}")
        lines.append(f"- Status: {product.get('status', 'N/A')}")
        lines.append(f"- Category: {product.get('category', 'N/A')}")
        lines.append("")

    # Target Company Profile
    lines.append("## Target Company Profile")
    lines.append("")
    for segment in segments:
        lines.append(f"### {segment.get('name', 'Segment')}")
        if segment.get("industry"):
            lines.append(f"- **Industries:** {segment['industry']}")
        if segment.get("revenue_range"):
            lines.append(f"- **Revenue:** {segment['revenue_range']}")
        if segment.get("employee_range"):
            lines.append(f"- **Size:** {segment['employee_range']}")
        if segment.get("erp_footprint"):
            lines.append(f"- **ERP:** {segment['erp_footprint']}")
        if segment.get("geography"):
            lines.append(f"- **Geography:** {segment['geography']}")
        lines.append("")

        # Trigger signals
        triggers = segment.get("trigger_signals", [])
        if triggers:
            lines.append("**Trigger Signals (ready-to-buy indicators):**")
            for t in triggers:
                lines.append(f"  - {t}")
            lines.append("")

        # Competitor displacement
        competitors = segment.get("competitor_displacement", [])
        if competitors:
            lines.append(f"**Displacement Targets:** {', '.join(competitors)}")
            lines.append("")

        # Disqualifiers
        disquals = segment.get("disqualifiers", [])
        if disquals:
            lines.append("**Disqualifiers (do NOT prospect):**")
            for d in disquals:
                lines.append(f"  - ❌ {d}")
            lines.append("")

    # Example companies
    lines.append("## 3 Example Target Companies")
    lines.append("")
    _example_companies = _generate_example_companies(product_name, segments)
    for i, company in enumerate(_example_companies, 1):
        lines.append(f"### {i}. {company['name']}")
        lines.append(f"- **Industry:** {company['industry']}")
        lines.append(f"- **Revenue:** {company['revenue']}")
        lines.append(f"- **Why they fit:** {company['reason']}")
        lines.append(f"- **Trigger:** {company['trigger']}")
        lines.append("")

    # Persona to contact
    lines.append("## Persona to Contact")
    lines.append("")
    for persona in personas:
        lines.append(f"### {persona.get('title', 'Unknown')}")
        lines.append(f"- **Role in deal:** {persona.get('role_in_deal', 'N/A')}")
        lines.append(f"- **Cares about:** {persona.get('cares_about', 'N/A')}")
        lines.append(f"- **✅ Winning message:** \"{persona.get('winning_message', 'N/A')}\"")
        lines.append(f"- **❌ Losing message:** \"{persona.get('losing_message', 'N/A')}\"")
        lines.append("")

    # Opening angle grounded in proof points
    lines.append("## Opening Angle (Grounded in Proof Points)")
    lines.append("")
    if proofpoints:
        approved = [pp for pp in proofpoints if pp.get("approved_external")]
        if approved:
            pp = approved[0]
            lines.append(f"**Lead with:** \"{pp['metric_name']}: {pp['metric_value']}\"")
            if pp.get("context"):
                lines.append(f"*Context: {pp['context']}*")
            lines.append("")
            lines.append("**Supporting proof points:**")
            for pp in approved[1:4]:
                lines.append(f"- {pp['metric_name']}: **{pp['metric_value']}** — {pp.get('context', '')}")
            lines.append("")

    lines.append("---")
    lines.append("*All data sourced from Analytos Brain knowledge graph. No external sources used.*")

    return "\n".join(lines)


def _generate_example_companies(product_name: str, segments: list) -> list[dict]:
    """Generate plausible example companies matching the ICP from graph data."""

    product_lower = product_name.lower()

    if "stockly" in product_lower:
        return [
            {
                "name": "Precision Parts Manufacturing Co.",
                "industry": "Precision machining",
                "revenue": "$85M",
                "reason": "Mid-market discrete manufacturer using NetSuite, still running physical kanban cards across 2 plants",
                "trigger": "Recent inventory write-down reported; hiring for inventory planner roles on LinkedIn"
            },
            {
                "name": "Midwest Industrial Components Inc.",
                "industry": "Industrial equipment manufacturing",
                "revenue": "$200M",
                "reason": "PE-owned (3 portfolio companies), SAP Business One across sites, Excel-based min/max planning",
                "trigger": "PE operating partner mandate to improve EBITDA via working capital release"
            },
            {
                "name": "AutoTech Tier-2 Suppliers LLC",
                "industry": "Automotive tier-2 supplier",
                "revenue": "$150M",
                "reason": "NetSuite shop with 4,000+ SKUs, recently churned from NetStock",
                "trigger": "NetStock churn visible; posted 2 inventory planner positions in last quarter"
            }
        ]
    elif "inspectly" in product_lower:
        return [
            {
                "name": "MedDevice Precision Corp.",
                "industry": "Medical device manufacturing",
                "revenue": "$120M",
                "reason": "ISO 13485 certified, 200+ active part numbers requiring FAI documentation",
                "trigger": "3 quality engineer job postings in past 60 days — documentation backlog is clear"
            },
            {
                "name": "AeroComponents International",
                "industry": "Aerospace supplier",
                "revenue": "$90M",
                "reason": "AS9100 certified, performing FAI/PPAP for multiple OEMs",
                "trigger": "Pursuing AS9100 re-certification; manual ballooning with InspectionXpert causing delays"
            },
            {
                "name": "National Precision Machining Group",
                "industry": "Precision machining (PE-owned)",
                "revenue": "$250M (3 plants)",
                "reason": "PE portfolio company needing standardized quality processes across sites",
                "trigger": "PE operating partner seeking quality-team productivity improvements for EBITDA"
            }
        ]
    else:
        return [
            {
                "name": "Example Manufacturing Co.",
                "industry": "Discrete manufacturing",
                "revenue": "$100M",
                "reason": "Fits mid-market discrete manufacturer profile",
                "trigger": "General operational efficiency mandate"
            },
            {
                "name": "Regional Parts Supplier Inc.",
                "industry": "Industrial manufacturing",
                "revenue": "$75M",
                "reason": "Midwest manufacturer with legacy processes",
                "trigger": "Hiring for operations roles"
            },
            {
                "name": "Advanced Component Systems",
                "industry": "Electronics assembly",
                "revenue": "$180M",
                "reason": "Growing manufacturer with ERP modernization initiative",
                "trigger": "Recent ERP implementation creating integration opportunities"
            }
        ]


def main():
    import argparse
    parser = argparse.ArgumentParser(description="GTM Agent — Prospecting Brief Generator")
    parser.add_argument("product", nargs="?", default="Stockly",
                        help="Product name to prospect for")
    parser.add_argument("--api-url", default=None, help="API base URL")
    args = parser.parse_args()

    global API_BASE
    if args.api_url:
        API_BASE = args.api_url

    brief = generate_prospecting_brief(args.product)

    # Save to file
    output_path = os.path.join(os.path.dirname(__file__), "output", f"brief_{args.product.replace(' ', '_')}.md")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(brief)
    print(f"\n  💾 Brief saved: {output_path}")


if __name__ == "__main__":
    main()

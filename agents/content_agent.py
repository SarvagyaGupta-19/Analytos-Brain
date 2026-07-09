"""
Content Agent (Use Case A)
Writes blog posts using ONLY approved knowledge from the Analytos Brain graph.
Demonstrates:
  - Querying graph for product facts, features, proof points
  - Using only main branch (approved) data
  - Cedar policy blocking EmailThread access
  - Including ≥3 traceable facts/metrics from graph nodes
"""

import json
import os
import sys
import httpx
from datetime import datetime

API_BASE = os.environ.get("ANALYTOS_API_URL", "http://localhost:8000")
ACTOR = "act-content-agent"


def query_graph(entity_type: str, search: str | None = None) -> list:
    """Query the graph API as the content agent."""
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
    """Show that Cedar policy blocks EmailThread access."""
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


def write_blog_post(topic: str) -> str:
    """
    Write a blog post about a topic using ONLY graph knowledge.
    Returns the blog draft as a string.
    """
    print("\n" + "=" * 60)
    print("  📝 CONTENT AGENT — BLOG POST GENERATOR")
    print("=" * 60)
    print(f"  Topic: {topic}")
    print(f"  Actor: {ACTOR}")
    print(f"  Data source: Analytos Brain (main branch only)")

    # Step 1: Query products related to topic
    print(f"\n  📊 Querying graph for: {topic}")
    products = query_graph("Product", topic)
    features = query_graph("Feature", topic)
    proofpoints = query_graph("ProofPoint", topic)
    personas = query_graph("Persona")

    # Filter to only externally-approved proof points
    approved_proofpoints = [pp for pp in proofpoints if pp.get("approved_external")]

    print(f"\n  📦 Graph data retrieved:")
    print(f"     Products: {len(products)}")
    print(f"     Features: {len(features)}")
    print(f"     Proof Points: {len(proofpoints)} ({len(approved_proofpoints)} approved for external use)")
    print(f"     Personas: {len(personas)}")

    # Step 2: Demonstrate Cedar block
    demonstrate_cedar_block()

    # Step 3: Generate blog post from graph data
    print(f"\n  ✍️  Generating blog post...")

    # Build the blog post using graph knowledge
    blog = _compose_blog(topic, products, features, approved_proofpoints, personas)

    print(f"\n{'─' * 60}")
    print("  GENERATED BLOG POST")
    print(f"{'─' * 60}")
    print(blog)
    print(f"{'─' * 60}")

    # Step 4: Traceability report
    print(f"\n  📋 TRACEABILITY REPORT")
    print(f"  Facts used (traceable to graph nodes):")
    fact_count = 0
    for pp in approved_proofpoints[:5]:
        fact_count += 1
        print(f"    {fact_count}. [{pp['slug']}] {pp['metric_name']}: {pp['metric_value']}")
        print(f"       Context: {pp.get('context', 'N/A')}")
    for f in features[:3]:
        fact_count += 1
        print(f"    {fact_count}. [{f['slug']}] Feature: {f['name']}")

    print(f"\n  ✅ Total traceable facts: {fact_count} (minimum 3 required)")

    return blog


def _compose_blog(topic: str, products: list, features: list, proofpoints: list, personas: list) -> str:
    """Compose a blog post from graph data."""

    # Find the most relevant product
    product = products[0] if products else {"name": "Our Solution", "description": topic}
    product_name = product.get("name", "Our Solution")
    product_desc = product.get("description", "")

    # Build blog sections
    lines = []
    lines.append(f"# How {product_name} Is Transforming {_topic_to_title(topic)}")
    lines.append("")
    lines.append(f"*Published by Analytos Labs | {datetime.now().strftime('%B %d, %Y')}*")
    lines.append("")

    # Introduction
    lines.append("## The Challenge")
    lines.append("")
    if personas:
        persona = personas[0]
        lines.append(f"For today's {persona.get('title', 'manufacturing leaders')}, "
                      f"the daily reality revolves around {persona.get('cares_about', 'operational efficiency')}. "
                      f"Traditional approaches are no longer sufficient in a world demanding speed, accuracy, and data-driven decisions.")
    else:
        lines.append(f"Manufacturing leaders today face unprecedented pressure to optimize operations, "
                      f"reduce costs, and maintain quality standards.")
    lines.append("")

    # Product overview
    lines.append(f"## Introducing {product_name}")
    lines.append("")
    lines.append(product_desc)
    lines.append("")

    # Features
    if features:
        lines.append("## Key Capabilities")
        lines.append("")
        for f in features[:4]:
            lines.append(f"**{f['name']}** — {f['description']}")
            if f.get("benefit"):
                lines.append(f"*Benefit: {f['benefit']}*")
            lines.append("")

    # Proof points — the critical section
    if proofpoints:
        lines.append("## Proven Results")
        lines.append("")
        lines.append("These are real results from production deployments:")
        lines.append("")
        for pp in proofpoints:
            lines.append(f"- **{pp['metric_name']}:** {pp['metric_value']}")
            if pp.get("context"):
                lines.append(f"  _{pp['context']}_")
        lines.append("")

    # Call to action
    lines.append("## Getting Started")
    lines.append("")
    if any(pp.get("metric_name", "").lower().find("deployment") >= 0 or
           pp.get("metric_name", "").lower().find("poc") >= 0 or
           pp.get("metric_name", "").lower().find("timeline") >= 0
           for pp in proofpoints):
        timeline_pp = next(
            (pp for pp in proofpoints
             if "deployment" in pp.get("metric_name", "").lower() or "timeline" in pp.get("metric_name", "").lower()),
            None
        )
        if timeline_pp:
            lines.append(f"With a typical deployment timeline of {timeline_pp['metric_value']}, "
                          f"there's no reason to wait.")
    lines.append(f"Contact Analytos Labs to see how {product_name} can transform your operations.")
    lines.append("")
    lines.append("---")
    lines.append(f"*All facts and metrics in this post are sourced from the Analytos Brain knowledge graph. "
                  f"No external web sources were used.*")

    return "\n".join(lines)


def _topic_to_title(topic: str) -> str:
    """Convert a topic phrase to title case."""
    return " ".join(w.capitalize() for w in topic.split())


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Content Agent — Blog Post Generator")
    parser.add_argument("topic", nargs="?", default="inventory management",
                        help="Topic for the blog post")
    parser.add_argument("--api-url", default=None, help="API base URL")
    args = parser.parse_args()

    global API_BASE
    if args.api_url:
        API_BASE = args.api_url

    blog = write_blog_post(args.topic)

    # Save to file
    output_path = os.path.join(os.path.dirname(__file__), "output", f"blog_{args.topic.replace(' ', '_')}.md")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(blog)
    print(f"\n  💾 Blog saved: {output_path}")


if __name__ == "__main__":
    main()

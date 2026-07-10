"""
Main ingestion pipeline orchestrator.
Reads seed documents, extracts entities via LLM, writes to Omnigraph branches.

Usage:
    python ingest.py [--seed-dir ../seed-data] [--graph-path ../graphs/knowledge.omni]
    python ingest.py --single path/to/document.md
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from extractor import extract_with_llm, extract_fallback
from graph_writer import GraphWriter, generate_run_id


# State file to track ingested documents for idempotency
STATE_FILE = "ingest_state.json"


def load_state(state_path: str) -> dict:
    """Load ingestion state for idempotency tracking."""
    if os.path.exists(state_path):
        with open(state_path, "r") as f:
            return json.load(f)
    return {"ingested_files": {}, "runs": []}


def save_state(state: dict, state_path: str):
    """Save ingestion state."""
    with open(state_path, "w") as f:
        json.dump(state, f, indent=2)


def hash_file(filepath: str) -> str:
    """Get content hash of a file for change detection."""
    import hashlib
    with open(filepath, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def run_pipeline(
    seed_dir: str,
    graph_path: str,
    cluster_dir: str | None = None,
    api_key: str | None = None,
    auto_merge: bool = False,
    single_file: str | None = None,
):
    """
    Run the full ingestion pipeline:
    1. Read seed documents
    2. Extract entities via LLM (with fallback)
    3. Write to JSONL
    4. Create Omnigraph branch
    5. Load data to branch
    6. Optionally auto-merge (for demo) or leave for HITL review
    """
    print("=" * 60)
    print("  ANALYTOS BRAIN — INGESTION PIPELINE")
    print("=" * 60)

    # Determine state file location
    pipeline_dir = os.path.dirname(os.path.abspath(__file__))
    state_path = os.path.join(pipeline_dir, STATE_FILE)
    state = load_state(state_path)

    # Generate run ID
    run_id = generate_run_id()
    branch_name = f"ingest/{run_id}"
    print(f"\n📋 Run ID: {run_id}")
    print(f"🌿 Branch: {branch_name}")

    # Collect files to process
    if single_file:
        files_to_process = [single_file]
    else:
        seed_path = Path(seed_dir)
        if not seed_path.exists():
            print(f"\n❌ Seed directory not found: {seed_dir}")
            sys.exit(1)
        files_to_process = sorted(str(f) for f in seed_path.glob("*.md"))

    if not files_to_process:
        print("\n⚠️  No .md files found to process")
        sys.exit(0)

    print(f"\n📁 Files to process: {len(files_to_process)}")

    # Check for idempotency — skip unchanged files
    files_changed = []
    for filepath in files_to_process:
        file_hash = hash_file(filepath)
        filename = os.path.basename(filepath)
        prev_hash = state["ingested_files"].get(filename, {}).get("hash")

        if prev_hash == file_hash:
            print(f"  ⏭️  {filename} — unchanged, skipping")
        else:
            files_changed.append(filepath)
            print(f"  📄 {filename} — {'new' if prev_hash is None else 'changed'}")

    if not files_changed:
        print("\n✅ All files already ingested and unchanged. Nothing to do.")
        return {"status": "no_changes", "run_id": run_id}

    # Initialize graph writer
    writer = GraphWriter(graph_path, cluster_dir)

    # Create output directory for this run
    output_dir = os.path.join(pipeline_dir, "output", run_id)
    os.makedirs(output_dir, exist_ok=True)

    # Phase 1: Extract entities from all changed files
    print(f"\n{'─' * 40}")
    print("  PHASE 1: ENTITY EXTRACTION")
    print(f"{'─' * 40}")

    all_extractions = []
    for filepath in files_changed:
        filename = os.path.basename(filepath)
        print(f"\n  📄 Processing: {filename}")

        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        extraction = extract_with_llm(content, filename, api_key)
        all_extractions.append((filename, filepath, extraction))

        # Count entities
        entity_counts = {k: len(v) for k, v in extraction.get("entities", {}).items() if v}
        edge_count = len(extraction.get("edges", []))
        print(f"    Extracted: {entity_counts}")
        print(f"    Edges: {edge_count}")

    # Phase 2: Write to JSONL
    print(f"\n{'─' * 40}")
    print("  PHASE 2: JSONL GENERATION")
    print(f"{'─' * 40}")

    all_files: dict[str, str] = {}
    for filename, filepath, extraction in all_extractions:
        print(f"\n  📝 Writing: {filename}")
        files = writer.entities_to_jsonl(extraction, output_dir)
        all_files.update(files)

    # Save combined extraction for review UI
    combined_output = os.path.join(output_dir, "extraction_combined.json")
    combined = {
        "run_id": run_id,
        "branch": branch_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "files_processed": [os.path.basename(f) for f in files_changed],
        "extractions": []
    }
    for filename, filepath, extraction in all_extractions:
        combined["extractions"].append({
            "source_file": filename,
            "entities": extraction.get("entities", {}),
            "edges": extraction.get("edges", [])
        })
    with open(combined_output, "w", encoding="utf-8") as f:
        json.dump(combined, f, indent=2)
    print(f"\n  💾 Combined extraction saved: {combined_output}")

    # Phase 3: Omnigraph branch operations
    print(f"\n{'─' * 40}")
    print("  PHASE 3: OMNIGRAPH BRANCH OPERATIONS")
    print(f"{'─' * 40}")

    # Create branch
    print(f"\n  🌿 Creating branch: {branch_name}")
    writer.create_branch(branch_name)

    # Load data
    print(f"\n  📦 Loading data to branch...")
    writer.load_to_branch(branch_name, all_files)

    # Show diff
    print(f"\n  📊 Branch diff:")
    diff = writer.diff_branch(branch_name)
    print(f"  {diff}")

    # Update state
    for filename, filepath, extraction in all_extractions:
        state["ingested_files"][os.path.basename(filepath)] = {
            "hash": hash_file(filepath),
            "run_id": run_id,
            "branch": branch_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "entity_counts": {k: len(v) for k, v in extraction.get("entities", {}).items() if v}
        }

    run_record = {
        "run_id": run_id,
        "branch": branch_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "files_processed": [os.path.basename(f) for f in files_changed],
        "status": "pending_review",
        "auto_merged": auto_merge
    }

    # Auto-merge or leave for review
    if auto_merge:
        print(f"\n  🔄 Auto-merging branch to main...")
        merged = writer.merge_branch(branch_name, actor="pipeline-auto")
        run_record["status"] = "merged" if merged else "merge_failed"
    else:
        print(f"\n  ⏳ Branch ready for HITL review: {branch_name}")
        print(f"     Use dashboard or API to approve/reject")

    state["runs"].append(run_record)
    save_state(state, state_path)

    # Summary
    total_entities = sum(
        sum(len(v) for v in ext.get("entities", {}).values())
        for _, _, ext in all_extractions
    )
    total_edges = sum(len(ext.get("edges", [])) for _, _, ext in all_extractions)

    print(f"\n{'=' * 60}")
    print(f"  ✅ PIPELINE COMPLETE")
    print(f"  Run ID:      {run_id}")
    print(f"  Branch:      {branch_name}")
    print(f"  Files:       {len(files_changed)} processed")
    print(f"  Entities:    {total_entities} extracted")
    print(f"  Edges:       {total_edges} relationships")
    print(f"  Status:      {run_record['status']}")
    print(f"  Output:      {output_dir}")
    print(f"{'=' * 60}")

    return {
        "status": run_record["status"],
        "run_id": run_id,
        "branch": branch_name,
        "files_processed": len(files_changed),
        "total_entities": total_entities,
        "total_edges": total_edges,
        "output_dir": output_dir
    }


def main():
    parser = argparse.ArgumentParser(description="Analytos Brain Ingestion Pipeline")
    script_dir = os.path.dirname(os.path.abspath(__file__))
    parser.add_argument("--seed-dir", default=os.path.join(script_dir, "../seed-data"),
                        help="Directory containing seed .md documents")
    parser.add_argument("--graph-path", default="../graphs/knowledge.omni",
                        help="Path to the Omnigraph graph")
    parser.add_argument("--cluster-dir", default="..",
                        help="Path to the cluster config directory")
    parser.add_argument("--api-key", default=None,
                        help="Gemini API key (or set GEMINI_API_KEY env var)")
    parser.add_argument("--auto-merge", action="store_true",
                        help="Auto-merge to main (skip HITL review)")
    parser.add_argument("--single", default=None,
                        help="Process a single file instead of the seed directory")

    args = parser.parse_args()

    result = run_pipeline(
        seed_dir=args.seed_dir,
        graph_path=args.graph_path,
        cluster_dir=args.cluster_dir,
        api_key=args.api_key,
        auto_merge=args.auto_merge,
        single_file=args.single,
    )

    print(f"\nResult: {json.dumps(result, indent=2)}")


if __name__ == "__main__":
    main()

"""
Analytos Brain — FastAPI Backend Server
Provides REST API for:
  - HITL Review flow (branches, diff, approve, reject)
  - Dashboard data (entities, search, recent changes)
  - Ingestion triggers
"""

import json
import os
import sys
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

# Add pipeline to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))

app = FastAPI(
    title="Analytos Brain API",
    description="Context layer API for Analytos knowledge graph on Omnigraph",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Configuration ────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
PIPELINE_DIR = BASE_DIR / "pipeline"
SEED_DIR = BASE_DIR / "seed-data"
GRAPH_PATH = str(BASE_DIR / "graphs" / "knowledge.omni")
CLUSTER_DIR = str(BASE_DIR)
PIPELINE_STATE = PIPELINE_DIR / "ingest_state.json"
PIPELINE_OUTPUT = PIPELINE_DIR / "output"


# ─── Models ───────────────────────────────────────────────
class ReviewAction(BaseModel):
    actor: str = "admin"

class IngestRequest(BaseModel):
    file_path: Optional[str] = None
    auto_merge: bool = False

class SearchRequest(BaseModel):
    query: str
    entity_types: Optional[list[str]] = None


# ─── Helpers ──────────────────────────────────────────────
def load_pipeline_state() -> dict:
    if PIPELINE_STATE.exists():
        with open(PIPELINE_STATE) as f:
            return json.load(f)
    return {"ingested_files": {}, "runs": []}


def load_extraction_data(run_id: str) -> dict | None:
    """Load the combined extraction data for a run."""
    output_path = PIPELINE_OUTPUT / run_id / "extraction_combined.json"
    if output_path.exists():
        with open(output_path) as f:
            return json.load(f)
    return None


def get_all_entities() -> dict:
    """Aggregate all entities from all completed runs."""
    state = load_pipeline_state()
    all_entities: dict[str, list] = {
        "Product": [], "Feature": [], "ProofPoint": [], "Persona": [],
        "ICPSegment": [], "Person": [], "EmailThread": [], "Decision": []
    }
    all_edges: list = []
    seen_slugs: dict[str, set] = {k: set() for k in all_entities}

    for run in state.get("runs", []):
        if run.get("status") not in ("merged", "pending_review"):
            continue
        run_id = run["run_id"]
        data = load_extraction_data(run_id)
        if not data:
            continue

        for extraction in data.get("extractions", []):
            for etype, records in extraction.get("entities", {}).items():
                if etype not in all_entities:
                    continue
                for record in records:
                    slug = record.get("slug", "")
                    if slug and slug not in seen_slugs[etype]:
                        seen_slugs[etype].add(slug)
                        all_entities[etype].append(record)
            all_edges.extend(extraction.get("edges", []))

    return {"entities": all_entities, "edges": all_edges}


# ─── Review Routes ────────────────────────────────────────
@app.get("/api/review/branches")
async def list_branches():
    """List all ingestion branches with their status."""
    state = load_pipeline_state()
    branches = []
    for run in state.get("runs", []):
        branches.append({
            "run_id": run["run_id"],
            "branch": run["branch"],
            "timestamp": run["timestamp"],
            "files_processed": run.get("files_processed", []),
            "status": run["status"],
        })
    return {"branches": sorted(branches, key=lambda b: b["timestamp"], reverse=True)}


@app.get("/api/review/diff/{run_id}")
async def get_diff(run_id: str):
    """Get the diff (entities/edges added) for a specific ingestion run."""
    data = load_extraction_data(run_id)
    if not data:
        raise HTTPException(404, f"Run {run_id} not found")

    # Build summary of changes
    changes = {"nodes_added": {}, "edges_added": [], "files_processed": data.get("files_processed", [])}
    for extraction in data.get("extractions", []):
        for etype, records in extraction.get("entities", {}).items():
            if records:
                if etype not in changes["nodes_added"]:
                    changes["nodes_added"][etype] = []
                changes["nodes_added"][etype].extend(records)
        changes["edges_added"].extend(extraction.get("edges", []))

    summary = {
        "total_nodes": sum(len(v) for v in changes["nodes_added"].values()),
        "total_edges": len(changes["edges_added"]),
        "node_types": {k: len(v) for k, v in changes["nodes_added"].items()},
    }

    return {
        "run_id": run_id,
        "branch": data.get("branch"),
        "timestamp": data.get("timestamp"),
        "summary": summary,
        "changes": changes
    }


@app.post("/api/review/approve/{run_id}")
async def approve_branch(run_id: str, action: ReviewAction):
    """Approve and merge a branch into main."""
    state = load_pipeline_state()
    run = next((r for r in state["runs"] if r["run_id"] == run_id), None)
    if not run:
        raise HTTPException(404, f"Run {run_id} not found")
    if run["status"] != "pending_review":
        raise HTTPException(400, f"Run {run_id} is already {run['status']}")

    # Attempt Omnigraph merge
    try:
        result = subprocess.run(
            ["omnigraph", "branch", "merge", run["branch"],
             "--as", action.actor, GRAPH_PATH],
            capture_output=True, text=True, timeout=30
        )
        merged = result.returncode == 0
    except FileNotFoundError:
        # CLI not available — simulate merge
        merged = True

    if merged:
        run["status"] = "merged"
        run["merged_by"] = action.actor
        run["merged_at"] = datetime.now(timezone.utc).isoformat()
        with open(PIPELINE_STATE, "w") as f:
            json.dump(state, f, indent=2)
        return {
            "status": "merged",
            "run_id": run_id,
            "merged_by": action.actor,
            "merged_at": run["merged_at"]
        }
    else:
        raise HTTPException(500, "Merge failed")


@app.post("/api/review/reject/{run_id}")
async def reject_branch(run_id: str, action: ReviewAction):
    """Reject and discard a branch."""
    state = load_pipeline_state()
    run = next((r for r in state["runs"] if r["run_id"] == run_id), None)
    if not run:
        raise HTTPException(404, f"Run {run_id} not found")
    if run["status"] != "pending_review":
        raise HTTPException(400, f"Run {run_id} is already {run['status']}")

    run["status"] = "rejected"
    run["rejected_by"] = action.actor
    run["rejected_at"] = datetime.now(timezone.utc).isoformat()
    with open(PIPELINE_STATE, "w") as f:
        json.dump(state, f, indent=2)

    return {
        "status": "rejected",
        "run_id": run_id,
        "rejected_by": action.actor,
    }


# ─── Dashboard Routes ────────────────────────────────────
@app.get("/api/entities")
async def list_entities(entity_type: Optional[str] = None):
    """List all entities, optionally filtered by type."""
    data = get_all_entities()
    if entity_type:
        entities = data["entities"].get(entity_type, [])
        return {"entity_type": entity_type, "count": len(entities), "entities": entities}
    else:
        summary = {k: len(v) for k, v in data["entities"].items() if v}
        return {"summary": summary, "entities": data["entities"]}


@app.get("/api/entities/{entity_type}/{slug}")
async def get_entity(entity_type: str, slug: str):
    """Get a specific entity by type and slug."""
    data = get_all_entities()
    entities = data["entities"].get(entity_type, [])
    entity = next((e for e in entities if e.get("slug") == slug), None)
    if not entity:
        raise HTTPException(404, f"{entity_type}/{slug} not found")

    # Find connected edges
    connected = []
    for edge in data["edges"]:
        if edge.get("from_slug") == slug or edge.get("to_slug") == slug:
            connected.append(edge)

    return {"entity": entity, "edges": connected}


@app.get("/api/edges")
async def list_edges(edge_type: Optional[str] = None):
    """List all edges, optionally filtered by type."""
    data = get_all_entities()
    edges = data["edges"]
    if edge_type:
        edges = [e for e in edges if e.get("type") == edge_type]
    return {"count": len(edges), "edges": edges}


@app.get("/api/search")
async def search(q: str = Query(..., min_length=1)):
    """Search across all entities."""
    data = get_all_entities()
    results = []
    q_lower = q.lower()

    for etype, records in data["entities"].items():
        for record in records:
            # Search across all string fields
            score = 0
            matched_fields = []
            for key, value in record.items():
                if isinstance(value, str) and q_lower in value.lower():
                    score += 2 if key in ("name", "title", "metric_name", "subject") else 1
                    matched_fields.append(key)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, str) and q_lower in item.lower():
                            score += 1
                            matched_fields.append(key)
                            break

            if score > 0:
                results.append({
                    "entity_type": etype,
                    "slug": record.get("slug"),
                    "name": record.get("name") or record.get("title") or record.get("metric_name") or record.get("subject"),
                    "description": record.get("description") or record.get("context") or record.get("summary"),
                    "score": score,
                    "matched_fields": matched_fields,
                    "entity": record
                })

    results.sort(key=lambda r: r["score"], reverse=True)
    return {"query": q, "count": len(results), "results": results}


@app.get("/api/changes")
async def recent_changes():
    """Get recent changes (commit log from ingestion runs)."""
    state = load_pipeline_state()
    changes = []
    for run in sorted(state.get("runs", []), key=lambda r: r.get("timestamp", ""), reverse=True):
        change = {
            "run_id": run["run_id"],
            "branch": run["branch"],
            "timestamp": run.get("timestamp"),
            "status": run["status"],
            "files_processed": run.get("files_processed", []),
        }
        if run["status"] == "merged":
            change["merged_by"] = run.get("merged_by", "unknown")
            change["merged_at"] = run.get("merged_at")
        elif run["status"] == "rejected":
            change["rejected_by"] = run.get("rejected_by", "unknown")
            change["rejected_at"] = run.get("rejected_at")
        changes.append(change)
    return {"changes": changes}


@app.get("/api/stats")
async def dashboard_stats():
    """Get dashboard summary statistics."""
    data = get_all_entities()
    state = load_pipeline_state()

    entity_counts = {k: len(v) for k, v in data["entities"].items() if v}
    total_entities = sum(entity_counts.values())
    total_edges = len(data["edges"])
    total_runs = len(state.get("runs", []))
    pending = sum(1 for r in state.get("runs", []) if r["status"] == "pending_review")
    merged = sum(1 for r in state.get("runs", []) if r["status"] == "merged")

    return {
        "total_entities": total_entities,
        "total_edges": total_edges,
        "entity_counts": entity_counts,
        "total_runs": total_runs,
        "pending_reviews": pending,
        "merged_runs": merged,
        "ingested_files": len(state.get("ingested_files", {}))
    }


# ─── Ingest Route ─────────────────────────────────────────
@app.post("/api/ingest")
async def trigger_ingest(req: IngestRequest):
    """Trigger the ingestion pipeline."""
    from ingest import run_pipeline

    try:
        result = run_pipeline(
            seed_dir=str(SEED_DIR),
            graph_path=GRAPH_PATH,
            cluster_dir=CLUSTER_DIR,
            auto_merge=req.auto_merge,
            single_file=req.file_path,
        )
        return result
    except Exception as e:
        raise HTTPException(500, f"Ingestion failed: {str(e)}")


# ─── Agent Routes (Cedar-gated simulation) ────────────────
@app.get("/api/agent/query")
async def agent_query(
    actor: str = Query(..., description="Agent actor ID (e.g., act-content-agent, act-gtm-agent)"),
    entity_type: str = Query(...),
    q: Optional[str] = None
):
    """
    Query the graph as an agent, with Cedar policy enforcement.
    Demonstrates access control: agents cannot access EmailThread.
    """
    # Cedar policy enforcement simulation
    BLOCKED_TYPES = {
        "act-content-agent": ["EmailThread"],
        "act-gtm-agent": ["EmailThread"],
    }

    blocked = BLOCKED_TYPES.get(actor, [])
    if entity_type in blocked:
        return {
            "error": "ACCESS_DENIED",
            "message": f"Cedar policy forbids actor '{actor}' from accessing {entity_type} nodes",
            "actor": actor,
            "requested_type": entity_type
        }

    data = get_all_entities()
    entities = data["entities"].get(entity_type, [])

    if q:
        q_lower = q.lower()
        entities = [
            e for e in entities
            if any(
                q_lower in str(v).lower()
                for v in e.values()
                if isinstance(v, (str, list))
            )
        ]

    return {
        "actor": actor,
        "entity_type": entity_type,
        "count": len(entities),
        "entities": entities
    }


# ─── Serve Dashboard ──────────────────────────────────────
DASHBOARD_DIR = BASE_DIR / "dashboard" / "dist"
if DASHBOARD_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(DASHBOARD_DIR / "assets")), name="static")

    @app.get("/{full_path:path}")
    async def serve_dashboard(full_path: str):
        """Serve the React dashboard."""
        file_path = DASHBOARD_DIR / full_path
        if file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(DASHBOARD_DIR / "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

"""
Converts extracted entities into JSONL format for Omnigraph loading.
Handles deduplication via slug-based keys and orchestrates branch operations.
"""

import json
import os
import subprocess
import uuid
from pathlib import Path
from typing import Any


class GraphWriter:
    """Writes extracted entities to JSONL files and manages Omnigraph branches."""

    def __init__(self, graph_path: str, cluster_dir: str | None = None):
        self.graph_path = graph_path
        self.cluster_dir = cluster_dir
        self._seen_slugs: dict[str, set] = {}

    def entities_to_jsonl(self, extraction_result: dict, output_dir: str) -> dict[str, str]:
        """
        Convert extraction result to JSONL files, one per node/edge type.
        Returns dict of {type_name: filepath}.
        """
        os.makedirs(output_dir, exist_ok=True)
        files: dict[str, str] = {}
        entities = extraction_result.get("entities", {})

        for entity_type, records in entities.items():
            if not records:
                continue

            filepath = os.path.join(output_dir, f"{entity_type}.jsonl")
            type_key = entity_type

            # Track seen slugs for deduplication
            if type_key not in self._seen_slugs:
                self._seen_slugs[type_key] = set()

            # Write records, deduplicating by slug
            written = 0
            with open(filepath, "a", encoding="utf-8") as f:
                for record in records:
                    slug = record.get("slug", "")
                    if slug and slug in self._seen_slugs[type_key]:
                        continue
                    if slug:
                        self._seen_slugs[type_key].add(slug)

                    # Clean None values
                    clean_record = {k: v for k, v in record.items() if v is not None}
                    f.write(json.dumps(clean_record) + "\n")
                    written += 1

            if written > 0:
                files[entity_type] = filepath
                print(f"    → {entity_type}: {written} records → {filepath}")

        # Write edges
        edge_records = extraction_result.get("edges", [])
        if edge_records:
            # Group edges by type
            edges_by_type: dict[str, list] = {}
            for edge in edge_records:
                etype = edge["type"]
                if etype not in edges_by_type:
                    edges_by_type[etype] = []
                edges_by_type[etype].append(edge)

            for etype, records in edges_by_type.items():
                filepath = os.path.join(output_dir, f"edge_{etype}.jsonl")
                with open(filepath, "a", encoding="utf-8") as f:
                    for record in records:
                        edge_data = {
                            "from": record["from_slug"],
                            "to": record["to_slug"]
                        }
                        f.write(json.dumps(edge_data) + "\n")
                files[f"edge_{etype}"] = filepath
                print(f"    → Edge {etype}: {len(records)} edges → {filepath}")

        return files

    def create_branch(self, branch_name: str) -> bool:
        """Create an Omnigraph branch for ingestion."""
        try:
            result = subprocess.run(
                ["omnigraph", "branch", "create", branch_name, self.graph_path],
                capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                print(f"  ✓ Branch created: {branch_name}")
                return True
            else:
                print(f"  ✗ Branch create failed: {result.stderr}")
                return False
        except FileNotFoundError:
            print("  [WARN] omnigraph CLI not found — simulating branch create")
            return True
        except Exception as e:
            print(f"  [ERROR] Branch create: {e}")
            return False

    def load_to_branch(self, branch_name: str, jsonl_files: dict[str, str]) -> bool:
        """Load JSONL data to an Omnigraph branch."""
        success = True
        for type_name, filepath in jsonl_files.items():
            if type_name.startswith("edge_"):
                # Edge loading might need different handling
                continue
            try:
                result = subprocess.run(
                    ["omnigraph", "load",
                     "--data", filepath,
                     "--mode", "merge",
                     "--branch", branch_name,
                     self.graph_path],
                    capture_output=True, text=True, timeout=60
                )
                if result.returncode != 0:
                    print(f"    ✗ Load {type_name} failed: {result.stderr}")
                    success = False
                else:
                    print(f"    ✓ Loaded {type_name}")
            except FileNotFoundError:
                print(f"    [SIM] Would load {type_name} from {filepath}")
            except Exception as e:
                print(f"    [ERROR] Load {type_name}: {e}")
                success = False
        return success

    def diff_branch(self, branch_name: str) -> str:
        """Get the diff for a branch against main."""
        try:
            result = subprocess.run(
                ["omnigraph", "diff", branch_name, self.graph_path],
                capture_output=True, text=True, timeout=30
            )
            return result.stdout if result.returncode == 0 else f"Diff failed: {result.stderr}"
        except FileNotFoundError:
            return "[SIMULATED] Branch diff would show added nodes and edges"
        except Exception as e:
            return f"Diff error: {e}"

    def merge_branch(self, branch_name: str, actor: str = "admin") -> bool:
        """Merge a branch into main with actor attribution."""
        try:
            result = subprocess.run(
                ["omnigraph", "branch", "merge", branch_name,
                 "--as", actor, self.graph_path],
                capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                print(f"  ✓ Branch {branch_name} merged to main by {actor}")
                return True
            else:
                print(f"  ✗ Merge failed: {result.stderr}")
                return False
        except FileNotFoundError:
            print(f"  [SIM] Would merge {branch_name} to main as {actor}")
            return True
        except Exception as e:
            print(f"  [ERROR] Merge: {e}")
            return False

    def delete_branch(self, branch_name: str) -> bool:
        """Delete (reject) a branch."""
        try:
            result = subprocess.run(
                ["omnigraph", "branch", "delete", branch_name, self.graph_path],
                capture_output=True, text=True, timeout=30
            )
            return result.returncode == 0
        except FileNotFoundError:
            return True
        except Exception as e:
            print(f"  [ERROR] Delete branch: {e}")
            return False


def generate_run_id() -> str:
    """Generate a unique run ID for an ingestion run."""
    return uuid.uuid4().hex[:12]

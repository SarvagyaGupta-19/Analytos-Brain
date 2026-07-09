# Analytos Brain — Context Layer on Omnigraph

**A governed, single-source-of-truth context layer for Analytos built on [Omnigraph](https://github.com/ModernRelay/omnigraph) (MIT).**

Any team member or AI agent can read up-to-date, approved company knowledge from one place — through a dashboard (humans) and through MCP (agents).

## Architecture

```
seed-data/ (5 md files)
        │
        ▼
 Ingestion Pipeline (Python)
   parse → LLM extract → typed JSONL mutations
        │  omnigraph branch create ingest/<run-id>
        ▼
 Omnigraph branch  ──diff──▶  HITL Review UI ──approve──▶ merge → main
                                                            │
                              ┌─────────────────────────────┤
                              ▼                             ▼
                        Dashboard (React)             MCP Server (Cedar-gated)
                        - Entity Browser                    │
                        - Hybrid Search              ┌──────┴──────┐
                        - Recent Changes             ▼             ▼
                                              Content Agent   GTM Agent
```

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+
- [Omnigraph CLI](https://github.com/ModernRelay/omnigraph) (Linux/macOS, or WSL2 on Windows)
- (Optional) Gemini API key for LLM-powered extraction

### 1. Install Omnigraph

```bash
curl -fsSL https://raw.githubusercontent.com/ModernRelay/omnigraph/main/scripts/install.sh | bash
```

### 2. Set up the cluster

```bash
cd analytos-brain

# Validate and apply the cluster
omnigraph cluster validate --config .
omnigraph cluster import   --config .
omnigraph cluster apply    --config .

# Start the Omnigraph server
OMNIGRAPH_SERVER_BEARER_TOKENS_JSON='{"act-admin":"admin-secret","act-content-agent":"content-secret","act-gtm-agent":"gtm-secret"}' \
  omnigraph-server --cluster . --bind 0.0.0.0:8080
```

### 3. Run the ingestion pipeline

```bash
cd pipeline
pip install -r requirements.txt

# With Gemini (recommended)
GEMINI_API_KEY=your-key python ingest.py --seed-dir ../seed-data

# Without LLM (uses rule-based fallback)
python ingest.py --seed-dir ../seed-data
```

### 4. Start the dashboard backend

```bash
cd server
pip install -r requirements.txt
python main.py
# API runs on http://localhost:8000
```

### 5. Build and serve the dashboard

```bash
cd dashboard
npm install
npm run dev
# Dashboard runs on http://localhost:5173
```

### 6. Run the agents

```bash
cd agents

# Content Agent — write a blog post
python content_agent.py "inventory management"

# GTM Agent — generate a prospecting brief
python gtm_agent.py "Stockly"
```

## Project Structure

```
analytos-brain/
├── cluster.yaml               # Omnigraph cluster config
├── schema.pg                  # Graph schema (.pg)
├── queries/                   # Stored queries (.gq)
│   ├── products.gq
│   ├── segments.gq
│   └── browse.gq
├── policies/
│   └── base.policy.yaml       # Cedar access control
├── seed-data/                 # 5 source documents
├── pipeline/                  # Python ingestion pipeline
│   ├── ingest.py              # Main orchestrator
│   ├── extractor.py           # LLM entity extraction
│   └── graph_writer.py        # Omnigraph mutation writer
├── server/                    # FastAPI backend
│   └── main.py                # API server (HITL + dashboard)
├── dashboard/                 # React frontend (Vite)
│   └── src/
│       ├── App.jsx            # Dashboard components
│       └── App.css            # Premium dark theme
├── agents/                    # Agent scripts
│   ├── content_agent.py       # Use Case A: Blog writer
│   └── gtm_agent.py           # Use Case B: GTM prospecting
└── mcp-config.json            # MCP server configuration
```

## Graph Schema

| Entity | Key Fields | Description |
|--------|-----------|-------------|
| **Product** | name, description, category | Software products (Stockly, Inspectly) |
| **Feature** | name, description, benefit | Product capabilities |
| **ProofPoint** | metric_name, metric_value | Measurable outcomes & metrics |
| **Persona** | title, role_in_deal | Buyer/user personas |
| **ICPSegment** | name, trigger_signals | Ideal customer segments |
| **Person** | name, role, organization | Team members & contacts |
| **EmailThread** | subject, summary, visibility | Internal discussions |
| **Decision** | title, description | Business decisions made |

## Cedar Access Control

| Actor | Can Read | Blocked From |
|-------|----------|--------------|
| `act-admin` | Everything | Nothing |
| `act-content-agent` | Product, Feature, ProofPoint, Persona, ICPSegment | **EmailThread** |
| `act-gtm-agent` | Product, Feature, ProofPoint, Persona, ICPSegment | **EmailThread** |

## Demo Use Cases

### Use Case A — Content Agent

```bash
python agents/content_agent.py "inventory management"
```

- Queries graph for product facts, features, proof points
- Uses **only approved (main) data**
- Includes ≥3 traceable facts from graph nodes
- **Cedar blocks** EmailThread access (demonstrated)

### Use Case B — GTM Agent

```bash
python agents/gtm_agent.py "Stockly"
```

- Queries ICP segments, personas, firmographics, trigger signals
- Outputs prospect profile, 3 example companies, contact persona, opening angle
- All data **grounded in proof points** from graph

## Evaluation Criteria Coverage

| Weight | Criterion | How We Cover It |
|--------|-----------|----------------|
| 25% | Governance correctness | Branch-per-ingest, HITL review, actor attribution, idempotent pipeline |
| 20% | Extraction quality | Structured entities with typed fields, metrics as ProofPoints, slug-based dedup |
| 20% | Agent output quality | Facts traceable to graph nodes, Cedar enforcement demonstrated |
| 15% | Access control | Cedar policy with 3 roles, EmailThread blocked for agents |
| 10% | Dashboard usability | Entity browser, search, changes timeline, one-click review |
| 10% | Engineering hygiene | Clean repo, typed schema, stored queries, comprehensive README |

## License

MIT — Built on [Omnigraph](https://github.com/ModernRelay/omnigraph) by Modern Relay.

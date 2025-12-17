# Topical Map Generator - Implementation Plan

## Overview
Build a Python application using Claude Agent SDK that generates SEO topical maps from seed keywords, with both CLI and Streamlit web UI.

## Tech Stack
- **Language**: Python 3.12+
- **Framework**: Claude Agent SDK
- **Package Manager**: uv (with venv)
- **CLI**: Typer
- **Web UI**: Streamlit
- **Data Validation**: Pydantic

## Environment Setup
```bash
# Create and activate virtual environment
cd /Users/valerazatler/Developer/topical-autority
uv venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows

# Install dependencies
uv pip install -e .
```

## Data Sources (Priority Order)
1. **Ahrefs MCP Server** (primary) - 150K monthly calls
2. **DataForSEO API** (fallback) - when Ahrefs quota exhausted
3. **JinaAI Reader** - for competitor content extraction
4. **Claude WebSearch** - for SERP analysis
5. **Claude's Knowledge** - for topic ideation

## Project Structure
```
topical-autority/
├── pyproject.toml
├── .env.example
├── .python-version               # Python 3.12
├── src/topical_authority/
│   ├── __init__.py
│   ├── cli.py                    # Typer CLI entry point
│   ├── app.py                    # Streamlit web UI
│   ├── config.py                 # Pydantic Settings
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── orchestrator.py       # Main coordinator
│   │   ├── research.py           # Topic discovery
│   │   ├── serp_analyzer.py      # SERP analysis
│   │   ├── content_structurer.py # Map organization
│   │   └── metrics.py            # SEO metrics fetcher
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── jina_reader.py        # JinaAI MCP tool
│   │   ├── dataforseo.py         # DataForSEO MCP tool (fallback)
│   │   └── cache.py              # API response caching
│   ├── models/
│   │   ├── __init__.py
│   │   ├── topical_map.py        # TopicalMap, Pillar, Cluster
│   │   ├── keyword.py            # Keyword with metrics
│   │   └── article.py            # ArticleIdea schema
│   ├── output/
│   │   ├── __init__.py
│   │   ├── json_formatter.py
│   │   └── markdown_formatter.py
│   └── utils/
│       ├── __init__.py
│       ├── prompts.py            # Agent system prompts
│       └── rate_limiter.py
└── tests/
```

## Agent Architecture
```
User Input (seed keyword)
         │
         ▼
┌─────────────────────────────────┐
│     ORCHESTRATOR AGENT          │
│  - Coordinates workflow         │
│  - Aggregates results           │
│  - Handles errors               │
└─────────────────────────────────┘
         │
    ┌────┼────┬────────┐
    ▼    ▼    ▼        ▼
┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐
│RESEARCH│ │SERP  │ │METRICS│ │CONTENT│
│AGENT  │ │AGENT │ │AGENT │ │STRUCT │
└──────┘ └──────┘ └──────┘ └──────┘
    │        │        │        │
    ▼        ▼        ▼        ▼
┌─────────────────────────────────┐
│         MCP TOOLS LAYER         │
│ Ahrefs | DataForSEO | JinaAI    │
│ WebSearch | Cache               │
└─────────────────────────────────┘
         │
         ▼
   JSON + Markdown Output
```

## Implementation Steps

### Phase 1: Project Setup
1. Create virtual environment with `uv venv` and activate it
2. Initialize project with `uv init --package`
3. Create `pyproject.toml` with dependencies:
   - claude-agent-sdk
   - pydantic, pydantic-settings
   - httpx, typer, rich, anyio
   - streamlit (for web UI)
4. Create `.env.example` with API keys template
5. Create `.python-version` with `3.12`
6. Create basic package structure

### Phase 2: Data Models
7. Create `models/keyword.py` - Keyword schema with metrics
8. Create `models/article.py` - ArticleIdea schema
9. Create `models/topical_map.py` - TopicalMap, PillarPage, ClusterPage

### Phase 3: Configuration & Utilities
10. Create `config.py` - Pydantic Settings for env vars
11. Create `utils/prompts.py` - System prompts for each agent
12. Create `tools/cache.py` - SQLite-based API caching
13. Create `utils/rate_limiter.py` - Token bucket rate limiter

### Phase 4: MCP Tools
14. Create `tools/jina_reader.py` - JinaAI Reader MCP tool
15. Create `tools/dataforseo.py` - DataForSEO MCP tool (fallback)
16. Configure Ahrefs MCP server integration

### Phase 5: Agents
17. Create `agents/research.py` - Topic discovery using WebSearch + Claude
18. Create `agents/serp_analyzer.py` - SERP analysis with JinaAI
19. Create `agents/metrics.py` - Keyword metrics (Ahrefs primary, DataForSEO fallback)
20. Create `agents/content_structurer.py` - Organize into hierarchical map
21. Create `agents/orchestrator.py` - Main coordinator

### Phase 6: Output Formatters
22. Create `output/json_formatter.py` - Structured JSON output
23. Create `output/markdown_formatter.py` - Human-readable report

### Phase 7: CLI Interface
24. Create `cli.py` - Typer CLI with generate command

### Phase 8: Streamlit Web UI
25. Create `app.py` - Streamlit application with:
    - Keyword input form
    - Configuration options (clusters, depth, API selection)
    - Progress indicator during generation
    - Interactive topical map visualization
    - Download buttons for JSON/Markdown outputs
    - History of generated maps

### Phase 9: Testing & Polish
26. Integration testing with sample keywords
27. Test both CLI and Streamlit interfaces

## Key Features
- **Dual API Support**: Ahrefs (primary) + DataForSEO (fallback)
- **Caching**: SQLite-based cache to avoid duplicate API calls
- **Rate Limiting**: Respect API limits for all services
- **Parallel Execution**: Subagents run concurrently where possible
- **Dual Output**: JSON (programmatic) + Markdown (human-readable)

## Output Schema (JSON)
```json
{
  "seed_keyword": "project management",
  "pillar": {
    "topic": "Complete Guide to Project Management",
    "primary_keyword": {"keyword": "...", "volume": 165000, "kd": 72},
    "clusters": [
      {
        "topic": "Project Management Methodologies",
        "primary_keyword": {...},
        "articles": [
          {
            "title": "Agile vs Waterfall",
            "target_keywords": [...],
            "suggested_outline": [...],
            "word_count": 2500
          }
        ]
      }
    ]
  },
  "total_articles": 45,
  "internal_linking_strategy": "..."
}
```

## Usage

### CLI
```bash
# Activate venv first
source .venv/bin/activate

# Generate topical map
uv run topical-authority generate "project management"

# With options
uv run topical-authority generate "seo tools" --clusters 15 --output ./maps

# Clear cache
uv run topical-authority clear-cache
```

### Streamlit Web UI
```bash
# Activate venv first
source .venv/bin/activate

# Run Streamlit app
streamlit run src/topical_authority/app.py

# Opens browser at http://localhost:8501
```

### Streamlit UI Features
- **Input**: Keyword text field with submit button
- **Options**: Sidebar with cluster count, API selection, output format
- **Progress**: Real-time progress bar and status updates
- **Visualization**: Interactive tree/graph view of topical map
- **Export**: Download buttons for JSON and Markdown
- **History**: Session-based history of generated maps

## Environment Variables
```bash
ANTHROPIC_API_KEY=sk-ant-...
JINA_API_KEY=jina_...
DATAFORSEO_LOGIN=...
DATAFORSEO_PASSWORD=...
# Ahrefs configured via MCP server
```

## Critical Files
- `src/topical_authority/agents/orchestrator.py` - Core coordination logic
- `src/topical_authority/agents/metrics.py` - Ahrefs/DataForSEO integration
- `src/topical_authority/models/topical_map.py` - Data structure definitions
- `src/topical_authority/cli.py` - CLI interface
- `src/topical_authority/app.py` - Streamlit web UI
- `pyproject.toml` - Dependencies and entry points

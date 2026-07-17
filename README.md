# Obsidian AI Harness (Thin Harness v3)

An agentic workspace collaboration kernel that connects local knowledge bases (Obsidian Vaults) with autonomous AI coders and task managers (Todoist) via light, secure protocols.

---

## 📖 Introduction

**Obsidian AI Harness** (codenamed *Thin Harness v3*) is a production-grade personal agent workspace orchestration protocol. Rather than treating AI agents as linear pipelines, this framework implements a **"co-working desk"** pattern. It provides AI agents with clear, context-efficient workspace interfaces, structured workflows, and a strictly bounded CLI for task synchronization.

This system is developed to be the interface of an agentic workflow that manages files, runs experiments, and synchronizes actionable items into daily tasks.

---

## 🛠️ Architecture Design

```mermaid
flowchart TD
    subgraph Hosts [Workspace Hosts]
        C[Local Workspace Agent]
        X[Codex / IDE Code Agent]
        G[General Agent / Copilot]
    end
    A[Core Constitution: AGENTS.md]
    C --> A
    X --> A
    G --> A

    subgraph State [State Plane]
        D[Dashboard.md<br/>Project Level]
        DY[Daily Stream<br/>Context & Log]
        T[Todoist API<br/>Bounded Write CLI]
    end
    A --> State
    
    S[Settle Ceremony] --> D
    S --> DY
    S --> T
```

### Core Principles

1. **Desk, Not Pipeline (P1)**: Instructions describe the agent's work environment and constraints, not rigid procedures. AI agents are empowered with local tools and native judgment, operating on top of shared context files.
2. **Strict Bounded Execution (P2)**: Write operations are externalized to dedicated CLI adapters with deterministic schemas, dry-runs, and post-commit validation. Agents are prevented from issuing arbitrary API calls.
3. **Settle Ceremony (P3)**: A unified "settlement" routine aggregates session changes, updates project status maps, logs thought streams, and pushes dates to Todoist.

---

## 🔌 Toolchain: Todoist Agent CLI

The repository includes a decoupled Python CLI wrapper for interacting safely with Todoist:

*   `todoist_agent_cli.py`: The core wrapper around Todoist REST API. Features include schema validation, parent-subtask preservation, dry-run support, post-commit verify loops, and an action logger.
*   `todoist_read_cli.py`: Bounded read interface. Restricts AI to querying only tasks tagged with agent-specific labels (e.g., `AI_Generated`), ensuring privacy.
*   `todoist_write_cli.py`: Write interface. Supports dry-run verification for bulk creation, updates, and task resolution.

### Security Features

*   **Zero Hardcoded Secrets**: Authenticates solely via `TODOIST_API_TOKEN` environment variable or local untracked text files.
*   **Dry Run Simulation**: Allows agents to run simulations of bulk mutations (`dry_run`, `dry_run_update`, `dry_run_close`) and output expected outcomes for user verification before final API execution.
*   **Verification Loop**: Employs a post-commit sanity checker that pulls back resources immediately after updates to check if the state matches what the agent requested. If any discrepancy (e.g., due dates, descriptions, labels) is found, a verification warning is triggered.

---

## 🚀 Getting Started

### Prerequisites

*   Python 3.10+
*   A Todoist API Token (found in Todoist Settings > Integrations)

### Installation & Run

1. Clone the repository:
   ```bash
   git clone https://github.com/0hickenduck/obsidian-ai-harness.git
   cd obsidian-ai-harness
   ```

2. Export your API Token:
   ```bash
   export TODOIST_API_TOKEN="your_todoist_api_token_here"
   ```

3. Perform a Dry Run on task creation:
   ```bash
   python todoist_write_cli.py dry_run sample_tasks.json
   ```

4. Run a Smoke Test to verify API connection:
   ```bash
   python todoist_write_cli.py smoke_test
   ```

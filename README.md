# arch-wiki 🏛️

> **Framework-agnostic architecture documentation skill** — Automatically sync your API modules, endpoints, Docker topology, SQL queries, permissions, and Swagger spec into a beautiful interactive HTML dashboard.

[![Version](https://img.shields.io/badge/version-2.3.1-blue.svg)](https://github.com/ahmedemad3/arch-wiki/releases)
[![Works with Antigravity](https://img.shields.io/badge/Antigravity-✓-blue)](#setup-in-antigravity)
[![Works with Claude Code](https://img.shields.io/badge/Claude_Code-✓-orange)](#setup-in-claude-code--cursor)
[![Works with Cursor](https://img.shields.io/badge/Cursor-✓-purple)](#setup-in-claude-code--cursor)
[![Works with Codex](https://img.shields.io/badge/Codex-✓-green)](#setup-in-openai-codex)
[![Works with OpenCode](https://img.shields.io/badge/OpenCode-✓-teal)](#setup-in-opencode)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9+-yellow)](https://python.org)

---

## What is arch-wiki?

Turn any backend codebase into an interactive architecture wiki that both developers and AI coding assistants can use.

`arch-wiki` is an AI skill (agent instruction set) that keeps your **living architecture documentation** in perfect sync with your codebase. Every time you add a module, endpoint, permission, SQL query, or Docker service — you invoke the skill, and it:

1. **Reads** your `architecture.json` manifest
2. **Scans** the changed source files
3. **Updates** the JSON manifest with new entries
4. **Regenerates** a fully interactive HTML dashboard

The output is a **single self-contained HTML file** with:
- 📊 Overview stats dashboard
- 📋 System Prerequisites & Setup Pipeline
- 📦 API Modules catalog with all endpoints & 1-click AI Analysis Prompts
- 🤖 Interactive Senior Developer Analysis Prompts modal for every API endpoint
- 🏗️ System Architecture diagram with pan/zoom & hand cursor (Mermaid)
- 🐋 Docker Topology diagram with pan/zoom & hand cursor (Mermaid)
- 📨 Async Messaging & Event Topology (Kafka, RabbitMQ, JMS, SQS)
- 📄 One-click PDF Export (exports all 11 sections into a single formatted PDF document)
- ⚡ Interactive Swagger UI (try-it-out enabled with polished dark mode theme)
- 🔐 Permissions & RBAC mapping (including SpEL object-level security)
- 🗃️ SQL & JPQL Queries catalog with syntax highlighting
- 🖥️ Infrastructure services catalog with environment-inferred edges
- 🛡️ Core Layer & Request Pipeline docs

---

## 🤖 AI Token & Context Optimization

Beyond serving as an interactive dashboard, `architecture.json` acts as a **machine-readable context index** specifically designed for AI coding assistants (Antigravity, Claude Code, Cursor, Codex, OpenCode, etc.):

- ⚡ **Fast Code Reading:** AI tools can read `docs/architecture/architecture.json` in a **single file view** to immediately understand all API modules, endpoints, database queries, RBAC permissions, and container topologies.
- 🪙 **Massive Token Savings:** Eliminates the need for AI agents to make dozens of `grep` or file-reading calls across hundreds of source files, saving thousands of prompt tokens and drastically lowering API context consumption.
- 🎯 **Pinpoint Navigation:** Every endpoint and SQL query in `architecture.json` links directly to its underlying file path (`controller.ts`, `router.py`, `repository.ts`), allowing AI agents to navigate straight to relevant files without scanning the entire repo.
- 🧠 **Living System Blueprint:** Gives AI models a structured, top-down mental model of your architecture that persists across chat sessions.

---

## Supported Languages & Frameworks (12 Frameworks across 7 Languages)

`arch-wiki`'s zero-dependency codebase scanner (`templates/build_html.py`) automatically detects and scans:

| Language | Frameworks | Route, Auth & Metadata Coverage |
| :--- | :--- | :--- |
| **JavaScript / TypeScript** | **Express.js**, **NestJS**, **Fastify** | CommonJS & ESM nested routers, `router.route()` chains, inline `require()`, `@swagger`/`@openapi` JSDoc summaries, NestJS `@Controller`/`@UseGuards`/`@Roles`/`@Public`/`@ApiOperation`, Fastify `.register(..., { prefix })`, JS vs TS & `yarn`/`pnpm`/`npm` detection, DB-aware `dataFlow` (MongoDB/Mongoose vs SQL ORMs) |
| **Python** | **FastAPI**, **Django / DRF**, **Flask** | FastAPI `APIRouter`/`include_router`, per-route `Depends`/`Security` auth & `summary=`, `#` comment stripping; Django `urls.py` (`path`, `re_path`, DRF `router.register`); Flask `Blueprint(url_prefix=...)` & `@bp.route`/`@bp.get\|post\|...` |
| **Java / Kotlin** | **Spring Boot** (Maven, Gradle Groovy & Kotlin DSL) | Multi-module monorepos, cross-file static constants, SpEL `@PreAuthorize` object-level permissions, real `@Query`/`@NativeQuery`/CTE SQL extraction, Kafka/RabbitMQ/JMS/SQS messaging, Springdoc 3.1.0 & Actuator |
| **Go** | **Gin / Echo / Fiber** | `go.mod` detection, nested `r.Group(...)` router prefixes, HTTP handlers & auth middleware |
| **C# (.NET)** | **ASP.NET Core** | `*.csproj`/`*.sln` detection, `[ApiController]`/`[Route]`/`[Http*]`/`[Authorize(Roles=...)]`/`[AllowAnonymous]` & Minimal APIs (`MapGet`/`MapPost`/...) |
| **PHP** | **Laravel** | `composer.json` detection, `routes/api.php` & `routes/web.php`, `Route::prefix()->middleware()->group()`, `Route::apiResource()`, `auth:sanctum` & `can:`/`role:` permissions |
| **Ruby** | **Ruby on Rails** | `Gemfile` detection, `config/routes.rb`, nested `namespace`/`scope`, `resources` (including `only:`), and explicit HTTP verbs |
| **Rust** | **Axum / Actix-web** | `Cargo.toml` detection, Axum `.route(..., get().post())` chains & Actix-web `#[get]`/`#[post]` attributes + `web::scope(...)` |
| **Frontend (Full-Stack & Standalone)** | **Angular**, **React / Next.js**, **Vue / Nuxt** | UI routes & auth guards (`*.routes.ts`, Next.js `app/**/page.tsx`, React Router, Vue Router, Nuxt `pages/`), State (`NgRx`, `Zustand`, `Redux`, `Pinia`, `TanStack Query`), UI Kits (`Tailwind`, `Angular Material`, `PrimeNG`, `MUI`, `shadcn/ui`, `Vuetify`), **Screen-to-API Auto-Linking**, & **Broken API Call Detection** in `--check` |

> **Built-in Production Capabilities (v2.3.1):**
> - **Frontend ↔ Backend Contract Hub (`sec-frontend` Page Cards):** Traces **Page → Service/Store/SDK → Backend API** (up to 2 import hops + `@hey-api/openapi-ts` SDK symbol matching + Vue `config/routes.ts` screens). Renders **Page Cards** with live search & filter pills (`Synced` / `Mismatch` / `Broken` / `External API` / `Protected Only`), showing **FE URL → `[METHOD]` BE URL**, **Jump-to-Module button**, **Path / Query / Body / Response Schemas (FE vs BE)**, **Success & Error HTTP Status Codes**, **Mismatch warnings**, and a collapsible **Shared / Unassigned Service Calls** section. Works for both **monorepos** and **separate repos** via `--backend-spec` / `--backend-root`.
> - **Full-Stack Frontend & Screen-to-API Auto-Linking:** Scans **Angular**, **React / Next.js** (incl. TanStack Router & `@hey-api/openapi-ts` SDKs), and **Vue / Nuxt** apps (standalone or inside a monorepo), maps UI screens directly to the Backend API endpoints they call (`ep.pages` & `permissions.adminPages`), and catches **Broken Frontend → Backend API Calls** during `--check`.
> - **Non-Destructive Smart `--sync` Merge:** Re-scans your codebase and merges new/removed endpoints, Docker services, schemas, and queries while **preserving AI/human enrichments** (custom descriptions, `adminPages`, linked SQL endpoints, and custom schemas). Use `--init` / `--rescan` for a full clean rebuild.
> - **Real Data Schema Extraction (`swaggerSchemas.schemas` → Live Swagger UI):** Automatically extracts request/response models + typed `properties` from **OpenAPI/Swagger YAML & JSON** (`openapi.yaml`, `doc/API.yaml`, `swagger.json`), **Prisma** (`schema.prisma`), **Pydantic `BaseModel` / `SQLModel`**, **Protobuf `.proto`**, **Eloquent Models / `FormRequest`**, and **TypeScript DTOs** (`*.dto.ts`, `*.schema.ts`).
> - **Realtime & RPC Protocol Discovery (`realtimeAndRpc` + UI Tab):** Extracts and visualizes **WebSockets** (FastAPI `@*.websocket`, NestJS `@SubscribeMessage`, Socket.IO), **GraphQL** (`*.graphql`/`*.gql` SDL + `@Query`/`@Mutation`/`@Subscription`), and **gRPC / gRPC-Gateway** (`*.proto` brace-balanced `service { rpc ... }` + `google.api.http` REST mappings).
> - **Real SQL & ORM Extraction & Multi-Language Async Messaging:** Extracts Java (`@Query`/JPQL/Native/CTE), Node.js (**Prisma**, **Mongoose**, **TypeORM** + injected `*Repository`/`*Model`, raw `pool.query`), Python (**SQLAlchemy**, **Django ORM**), **PHP/Eloquent**, and **Go SQL**, plus Kafka, RabbitMQ, JMS, SQS, BullMQ, KafkaJS, Celery, and FastStream.
> - **CI Drift Gate (`--check`), Multi-Harness Installer & Cross-Platform CI:** Read-only `--check` (`exit 1` on endpoint/infra/permission/broken-frontend-call drift); installs cleanly into Antigravity (`~/.gemini/config/skills` + legacy), Claude Code, Cursor, Codex, and OpenCode; verified by **122 automated `pytest` tests** across Linux & Windows (Python 3.11 & 3.12).

---

## Project Structure

```
arch-wiki/
├── SKILL.md              ← AI skill definition
├── README.md             ← This file
└── templates/
    └── build_html.py       ← HTML dashboard generator + architecture.json initialiser (~83 KB)
```

> `architecture.json` is automatically generated on first run by `build_html.py --init`
> via a **zero-dependency codebase scanner**. It automatically scans your `docker-compose.yml`,
> route files (`*.routes.ts`, `routers/*.py`), and `package.json` to populate endpoints,
> services, workspaces, permissions, prerequisites, and SQL queries without manual setup!
> Built-in deduplication automatically filters out build directories (`dist/`, `build/`, `node_modules/`)
> to prevent duplicate route definitions.

**In your target project**, the architecture setup is simple:

```
your-project/
└── docs/
    └── architecture/
        ├── architecture.json   ← Generated on first run (AI keeps updated)
        ├── build_html.py       ← Generator (copied from arch-wiki/templates/)
        └── architecture.html   ← Generated output (never edit manually)
```

---

## Quick Start (Installation & Setup)

### Option A: Install via `npx`

#### 1. From Git Repository (Hosted on GitHub/GitLab)
```bash
npx github:your-username/arch-wiki
```

#### 2. From Local Directory (Local Development without publishing)
```bash
# Point npx to your local folder:
npx ./path/to/arch-wiki

# OR run the installer directly with node:
node ./path/to/arch-wiki/bin/install.js

# OR use npm link for a global 'arch-wiki' command:
cd path/to/arch-wiki && npm link
```

#### 3. From NPM Registry (Once published)
```bash
npx arch-wiki
```

This automatically registers the `arch-wiki` skill into your AI assistant environment (`Antigravity`, `Claude Code`, `Cursor`, etc.).

---

### Option B: Manual File Copy

Copy `SKILL.md` into your AI tool's skills folder:

```bash
# Antigravity AI Agent
mkdir -p ~/.gemini/antigravity/skills/arch-wiki
cp SKILL.md ~/.gemini/antigravity/skills/arch-wiki/SKILL.md

# Claude Code
mkdir -p ~/.claude/skills/arch-wiki
cp SKILL.md ~/.claude/skills/arch-wiki/SKILL.md
```

---

## How to Use

Once installed, **you never need to run python scripts manually**. Simply open your AI coding assistant and ask:

> 💬 *"Run the `arch-wiki` skill on this project"*

The AI Assistant will autonomously:
1. Copy the codebase scanner engine into `docs/architecture/build_html.py`.
2. Scan Docker services (`docker-compose.yml`), API endpoints, WebSockets/GraphQL/gRPC, permissions, prerequisites, messaging, schemas, and SQL/ORM queries.
3. Create/Sync `docs/architecture/architecture.json`.
4. Generate the interactive dashboard at `docs/architecture/architecture.html`.

---

## 💻 CLI Commands & Flags Reference

You can also run `build_html.py` directly from your terminal or CI/CD pipeline (zero third-party dependencies required):

| Command | Mode | What It Does | When to Use |
| :--- | :--- | :--- | :--- |
| `python docs/architecture/build_html.py --init` | **Fresh Init** | Scans the entire codebase from scratch, creates `docs/architecture/architecture.json`, and builds `architecture.html`. | First-time setup in a repository. |
| `python docs/architecture/build_html.py --sync` | **Smart Sync (Non-Destructive)** | Re-scans the codebase and merges new/removed endpoints, Docker services, schemas, and queries while **preserving manual/AI enrichments** (custom descriptions, `adminPages`, linked `sqlQueries.endpoints`, custom schemas). | Every time you add/edit routes, services, or queries. |
| `python docs/architecture/build_html.py --rescan` | **Force Rebuild** | Re-scans and overwrites `architecture.json` completely (discards manual edits outside `arch_overrides.py`). | When you want a clean slate reset. |
| `python docs/architecture/build_html.py --check` | **CI Drift Gate (Read-Only)** | Runs an in-memory scan without modifying any file. Compares endpoints, Docker services, permissions, and messaging against `architecture.json`. Exits `0` if synced, or **`1` with a drift diff** if stale. | Pull Request checks in GitHub Actions / GitLab CI. |
| `python docs/architecture/build_html.py` | **Render HTML Only** | Skips codebase scanning and re-renders `architecture.html` directly from the existing `architecture.json`. | After editing `architecture.json` manually. |
| `python templates/build_html.py /path/to/repo --init` | **Target Path** | Scans a specific repository path instead of the current working directory. | Running `arch-wiki` from outside the target project. |

### Optional Modifier Flags
Can be combined with `--init`, `--sync`, `--rescan`, or `--check`:
- **`--backend-spec <path/to/architecture.json>`** — Link a standalone Frontend repo against a Backend repo's generated `docs/architecture/architecture.json` (cross-repo Contract Hub + broken API call detection).
- **`--backend-root <path/to/backend-repo>`** — Scan a separate Backend repo live in-memory (no files written into the Backend repo) and link it directly to the Frontend repo.
- **`--skip-overrides`** — Ignores `docs/architecture/arch_overrides.py` to inspect raw scanner output.
- **`--placeholder-sql`** — Forces legacy per-endpoint placeholder SQL instead of real SQL/ORM extraction.

### Separate Backend & Frontend Repos (Cross-Repo Linking)
If your **Backend** and **Frontend** live in **two separate repositories**:

1. **Standalone Frontend only (no backend needed):**
   ```bash
   python docs/architecture/build_html.py --init
   ```
   Page Cards still show every outgoing API call marked as **`External API`** (`brokenApiCalls` stays empty so `--check` remains green).

2. **Cross-repo live scan via `--backend-root` (recommended locally):**
   ```bash
   # Run inside the Frontend repo — scans the sibling Backend repo in-memory without modifying it
   python docs/architecture/build_html.py --init --backend-root ../my-backend
   ```

3. **Cross-repo link via `--backend-spec` (ideal for CI / artifacts):**
   ```bash
   # Step 1: In Backend repo
   python docs/architecture/build_html.py --init

   # Step 2: In Frontend repo — links to Backend's architecture.json
   python docs/architecture/build_html.py --init --backend-spec ../my-backend/docs/architecture/architecture.json

   # Step 3: PR drift & broken-call check across both repos
   python docs/architecture/build_html.py --check --backend-spec ../my-backend/docs/architecture/architecture.json
   ```
   This unlocks the **full Frontend ↔ Backend Contract Hub** (`FE URL → BE URL`, `path`/`query`/`body`/`response` contracts, `2xx`/`4xx` status codes, **Mismatch warnings**, and **Broken API Call detection**) across separate repositories.

### Example: GitHub Actions PR Drift Gate (`--check`)
```yaml
name: Architecture Drift Check
on: [pull_request]
jobs:
  arch-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Verify architecture.json is in sync
        run: python docs/architecture/build_html.py --check
```

---

## Setup Guides

### Setup in Antigravity

Run `node bin/install.js` (recommended) or copy `SKILL.md` into your Antigravity skills directory:

```bash
# Recommended: auto-install to Antigravity, Claude Code, Cursor, Codex & OpenCode
node bin/install.js

# Or manually copy to Antigravity Config Skills (primary)
mkdir -p ~/.gemini/config/skills/arch-wiki
cp arch-wiki/SKILL.md ~/.gemini/config/skills/arch-wiki/SKILL.md
```

Then invoke it by referencing the skill in your prompt:

```
Use the arch-wiki skill. I just added a new [module/endpoint/service].
```

---

### Setup in Claude Code / Cursor

Add `SKILL.md` to your project as a context file. You can either:

**Option A: Add to `.claude/` directory (Claude Code)**
```bash
mkdir -p your-project/.claude
cp arch-wiki/SKILL.md your-project/.claude/arch-wiki.md
```

**Option B: Add to `.cursor/rules/` (Cursor)**
```bash
mkdir -p your-project/.cursor/rules
cp arch-wiki/SKILL.md your-project/.cursor/rules/arch-wiki.md
```

Then prompt your AI:

```
Follow the instructions in .claude/arch-wiki.md / .cursor/rules/arch-wiki.md.
I just added a new module called [X].
```

---

### Setup in OpenAI Codex

Add the skill as a system instruction or paste it into the Codex context window:

```bash
# Print the skill content to paste into Codex
cat arch-wiki/SKILL.md
```

Or reference it as a file in your project and tell Codex:

```
Read and follow the instructions in arch-wiki/SKILL.md to update
my architecture documentation.
```

---

### Setup in OpenCode

Add `SKILL.md` to your OpenCode project context:

```bash
cp arch-wiki/SKILL.md your-project/arch-wiki.md
```

Then in your OpenCode session:

```
Read arch-wiki.md and follow its instructions to update docs/architecture/
after my recent changes to [module/service/endpoint].
```

---

### Setup for Any Other AI Tool

The skill is a plain Markdown file. Any AI assistant that can:
- Read files (`view_file` / `read_file`)
- Edit JSON files
- Execute shell commands (`python docs/architecture/build_html.py`)

...can use this skill. Simply provide the contents of `SKILL.md` as the system/context instruction.

---

## Simple Usage Examples

Because `arch-wiki` has a zero-dependency codebase scanner, you don't need to write long prompts or manually list your endpoints. Just tell your AI:

### Initial Setup
> 💬 *"Run `@arch-wiki` to generate architecture documentation for this project."*

### After Codebase Changes
> 💬 *"Run `@arch-wiki` to sync my architecture documentation with recent changes."*

The AI assistant will automatically run the codebase scanner, detect any new or updated endpoints, permissions, SQL queries, or Docker containers, and re-render `architecture.html`.

### 🤖 Interactive Senior Developer Endpoint Analysis Prompts

Clicking on **any API endpoint** in the **API Modules** view (or using its **📋 Prompt** button) opens an interactive modal with a tailor-made **Senior Developer Analysis Prompt**.

The prompt is dynamically formatted for the selected endpoint (e.g. `POST /api/v1/orders`), instructing an AI coding assistant to:
1. Act as a senior developer joining the project.
2. Analyze the endpoint using `architecture.json`, `arch-wiki` documentation, and project source code.
3. Discover the actual implementation flow and generate accurate **Mermaid sequence** and **flowchart** diagrams.
4. Adhere to strict boundaries (only include components and interactions that actually exist in code, do not infer missing components, do not modify code).

Includes a 1-click **📋 Copy to Clipboard** button directly on every endpoint card and inside the modal for instant integration with AI assistants.

---

## architecture.json Schema Reference

| Section | Purpose |
|---|---|
| `meta` | Project name, version, generated date, tech stack |
| `prerequisites` | Required runtime engines, infrastructure tools, databases, and setup steps |
| `workspaces` | Monorepo apps/packages (backend, frontend, packages) |
| `infrastructure` | Docker services (database, cache, queue, proxy, etc.) |
| `dockerDiagram` | Container topology nodes & edges for Mermaid diagram |
| `systemArchitectureDiagram` | Software component diagram nodes & edges |
| `swaggerSchemas` | OpenAPI spec metadata, servers, security scheme, schemas |
| `modules` | API modules with endpoints, permissions, file lists |
| `systemEndpoints` | Health/telemetry endpoints outside module structure |
| `coreLayer` | Middleware, core services, guards |
| `dataFlow` | Request pipeline steps (for the Request Pipeline view) |
| `permissions` | RBAC catalog (slugs list + detailed endpoint/page mappings) |
| `sqlQueries` | Real SQL/ORM query catalog (Java JPQL/Native/CTE, Prisma, Mongoose, TypeORM, SQLAlchemy, Django ORM) |
| `messaging` | Async event topology: listeners & producers (Kafka, RabbitMQ, JMS, SQS, BullMQ, KafkaJS, Celery, FastStream) |
| `realtimeAndRpc` | Non-REST protocols: WebSockets (FastAPI/NestJS/Socket.IO), GraphQL (SDL/decorators), and gRPC (`.proto`) |
| `frontend` | Frontend apps (`Angular`, `React/Next.js`, `Vue/Nuxt`): UI routes & guards, state/UI stack, API calls, and broken Backend API calls |

---

## Framework Compatibility

The skill is designed to work with **any backend framework**. The built-in scanner automatically inspects routes, schemas, messaging, and queries across all 12 supported frameworks:

| Framework | Route / Entrypoint Files | Query / Schema / Messaging Files |
|---|---|---|
| **Express / NestJS / Fastify** | `src/routes/**`, `*.routes.ts/js`, `*.controller.ts` | Prisma (`schema.prisma`), Mongoose, TypeORM, `*.dto.ts`, BullMQ, KafkaJS, `amqplib` |
| **FastAPI** | `app/routers/*.py`, `main.py` | SQLAlchemy, Pydantic `BaseModel`, Celery, FastStream, `@*.websocket` |
| **Django / DRF** | `<app>/urls.py`, `views.py` | `<app>/models.py` (`Model.objects.*`), Celery |
| **Flask** | `app.py`, `blueprints/*.py` | SQLAlchemy, raw SQL, Celery |
| **Spring Boot (Java/Kotlin)** | `src/.../controller/*.java` | `@Query`/JPQL/Native SQL repositories, Kafka/RabbitMQ/JMS/SQS |
| **Go (Gin / Echo / Fiber)** | `cmd/`, `internal/handler/*.go`, `main.go` | `go.mod`, router groups (`r.Group`) |
| **C# (ASP.NET Core)** | `Controllers/*Controller.cs`, `Program.cs` | `*.csproj`, `[Authorize]`, Minimal APIs |
| **PHP (Laravel)** | `routes/api.php`, `routes/web.php` | `composer.json`, `Route::apiResource`, `auth:sanctum` / `can:` |
| **Ruby on Rails** | `config/routes.rb` | `Gemfile`, `namespace`, `resources` |
| **Rust (Axum / Actix-web)** | `src/**/*.rs` | `Cargo.toml`, `.route()`, `#[get]`/`#[post]`, `web::scope` |

---

## Dashboard Sections

The generated `architecture.html` includes **13 interactive sections** (plus 1-click PDF Export):

| Section | Description |
|---|---|
| 📌 **Overview** | Stats cards, monorepo workspace list, & system/Actuator endpoints |
| 📋 **Prerequisites** | Framework-specific runtimes, database/cache tools, & step-by-step setup commands (`npm`/`yarn`/`pnpm`, Gradle/Maven, etc.) |
| 📦 **API Modules** | Searchable module cards with all REST endpoints, auth badges, & 1-click Senior Developer AI analysis prompt modals |
| 🏗️ **System Architecture** | Mermaid component diagram with pan/zoom toolbar & hand cursor |
| 🐋 **Docker Topology** | Multi-file Mermaid container dependency graph (solid `depends_on` + env-inferred edges + dashed optional profiles) |
| 📨 **Async Messaging** | Event-driven topology showing listeners & producers (Kafka, RabbitMQ, JMS, SQS, BullMQ, KafkaJS, Celery, FastStream) |
| 🖥️ **Frontend & UI** | Full-Stack UI routes, auth guards (`canActivate`/`requiresAuth`), state/UI stack, Screen-to-API links, & broken API call alerts *(auto-shown when frontend detected)* |
| ⚡ **Realtime & RPC** | WebSocket events/paths, GraphQL queries/mutations, & gRPC service RPCs *(auto-shown when detected)* |
| ⚡ **Swagger & OpenAPI** | Live Swagger UI (Dark Theme), API catalog with cURL snippets, OpenAPI 3.0/3.1 JSON spec, & extracted DTO/Prisma/Pydantic schemas |
| 🔐 **Permissions & Scopes** | RBAC catalog, SpEL object-level security indicators, system scope fallbacks (`authenticated`/`public`), & scope-to-endpoint mapping |
| 🗃️ **SQL & ORM Queries** | Real extracted SQL/JPQL/ORM query catalog (Java, Prisma, Mongoose, TypeORM, SQLAlchemy, Django ORM) with syntax highlighting |
| 🖥️ **Infrastructure** | Docker service cards with ports, images, & profile tags |
| 🛡️ **Core Layer** | Security packages, middleware/guards, & core service documentation |
| 🔄 **Request Pipeline** | Framework- & DB-aware step-by-step request and error pipeline visualization |
| 📄 **PDF Export** | 1-click PDF generator that forces pre-rendering of diagrams, Swagger views, and scope mappings |


---

## Benchmark

The benchmark compares the same software understanding tasks using two approaches:

1. Direct AI exploration of the repository.
2. AI using `arch-wiki` and `architecture.json`.

The goal is not to measure token consumption only. The main goal is to evaluate whether `arch-wiki` can reduce repository exploration while producing a more accurate and useful architecture understanding.

### 1. Benchmark Prompts

| # | Task | Prompt |
|---|---|---|
| 1 | General Architecture | `Understand this project and explain: 1. Main architecture 2. Main modules 3. How an Order request flows through the system 4. Database interaction 5. External services. Do not modify anything.` |
| 2 | General Architecture with arch-wiki | Same prompt, with: `Use arch-wiki and architecture.json. Do not modify anything.` |
| 3 | Authentication Understanding | `You are joining this project as a new senior developer. You need to understand how authentication works. Explain: 1. Login flow 2. JWT generation 3. Refresh token flow 4. Database interaction 5. Redis interaction 6. Relevant files.` |
| 4 | Authentication with arch-wiki | Same prompt, with: `Use arch-wiki and architecture.json.` |
| 5 | Change Impact Analysis | `You need to add a new authentication feature. Find where this functionality should be implemented and explain which files would need to change and why. Do not modify anything.` |
| 6 | Change Impact Analysis with arch-wiki | Same prompt, with: `Use arch-wiki and architecture.json. Do not modify anything.` |

### 2. Results

| # | Approach | Exploration | Time | Result |
|---|---|---:|---:|---|
| 1 | Direct repository exploration | 17 files / 14 folders | ~2 min | Detailed architecture analysis with strong source-level details, but some conclusions were inaccurate or inferred. |
| 2 | `arch-wiki` + `architecture.json` | 1 file / 3 folders | ~1 min | Much faster and significantly less exploration. Produced a comprehensive architecture overview, but some details were inferred incorrectly. |
| 3 | Direct repository exploration | 7 files / 10 folders | ~1 min | Strong authentication analysis with detailed login, JWT, refresh token, DB and Redis flows. |
| 4 | `arch-wiki` + `architecture.json` | 7 files / 7 folders | ~1 min | Similar quality to direct exploration while using the architecture documentation to guide the investigation. |
| 5 | Direct repository exploration | 11 files / 20 folders | ~1 min | Good change impact analysis, but explored a relatively large part of the repository for an authentication-related task. |
| 6 | `arch-wiki` + `architecture.json` | 1 file / 6 folders | ~1 min | Much more focused exploration and produced a useful change-impact map based on the existing architecture. |

### 3. Opinion

| # | Task | Opinion |
|---|---|---|
| 1 vs 2 | General Architecture | **Major improvement.** `arch-wiki` reduced exploration from 17 files / 14 folders to 1 file / 3 folders while still producing a comprehensive architecture overview. The main weakness is that the AI may trust documented information too much and infer details that are not actually present in the source code. |
| 3 vs 4 | Authentication | **Very similar quality.** The direct approach explored 7 files / 10 folders, while the `arch-wiki` approach explored 7 files / 7 folders. This shows that the generated architecture information can guide the AI without sacrificing much accuracy. |
| 5 vs 6 | Change Impact | **Strong improvement.** The direct approach explored 11 files / 20 folders, while the `arch-wiki` approach explored only 1 file / 6 folders. The architecture manifest helped the AI identify the relevant architectural boundaries and affected files much faster. |

### 4. Initial Benchmark Conclusion

The most interesting result is not simply that `arch-wiki` makes the AI faster.

The important observation is:

> **The AI can use a pre-generated architecture representation as a map of the system instead of rediscovering the architecture from scratch for every question.**

In the tested scenarios, `arch-wiki` significantly reduced repository exploration, especially for high-level architecture and change-impact questions.

The benchmark also exposed an important limitation:

> **Architecture documentation must be accurate. If `architecture.json` contains incorrect or inferred information, the AI can propagate those mistakes instead of discovering the truth directly from the source code.**

Therefore, the next step is to measure **accuracy**, not just exploration reduction.


---

## 🚀 What's New in v2.0.0 & v2.1.0

- **12 Frameworks Across 7 Languages:** Added dedicated scanners for **NestJS**, **Fastify**, **Django / DRF**, **Flask**, **Go (Gin/Echo/Fiber)**, **C# (ASP.NET Core & Minimal APIs)**, **PHP (Laravel)**, **Ruby on Rails**, and **Rust (Axum & Actix-web)** alongside Express.js, FastAPI, and Spring Boot.
- **Non-Destructive Smart `--sync` Merge:** `--sync` now preserves custom AI/human enrichments in `architecture.json` (descriptions, `adminPages`, linked `sqlQueries.endpoints`, custom schemas) while merging new/removed code changes.
- **Real SQL/ORM & Async Messaging Beyond Java:** Extracts Prisma, Mongoose, TypeORM, SQLAlchemy, Django ORM, and raw SQL queries, plus BullMQ, KafkaJS, RabbitMQ (`amqplib`), Celery, and FastStream listeners/producers.
- **Real Data Schemas & Realtime/RPC Discovery:** Populates `swaggerSchemas.schemas` from OpenAPI/Swagger YAML/JSON, Prisma, Pydantic, and TypeScript DTOs, and discovers WebSockets, GraphQL, and gRPC (`.proto`) under `realtimeAndRpc`.
- **CI Drift Gate (`--check`):** Read-only drift detection exiting `1` when code drifts from `architecture.json`.
- **Multi-Harness Installer & Cross-Platform CI:** Updated `bin/install.js` for Antigravity (`~/.gemini/config/skills`), Claude Code, Cursor, Codex, and OpenCode, with **107 automated `pytest` tests** running on Linux & Windows (Python 3.11 & 3.12).

---

## 🚀 What's New in v1.1.0

Release **v1.1.0** represents a major architectural hardening release, bringing full enterprise **Spring Boot & Gradle Kotlin DSL (KTS)** support, AST-accurate lexer parsing, and robust real-world codebase discovery:

### ☕ Enterprise Spring Boot & Gradle Kotlin DSL Support
- **Full Kotlin DSL (`build.gradle.kts`, `settings.gradle.kts`) & Version Catalogs:** Extracts modules, dependencies, and Java toolchain versions from `libs.versions.toml` and Gradle scripts.
- **Maven Multi-Module & Java 21+:** Deep inspection of root and child `pom.xml` files with compiler release tracking and parent pom inheritance.
- **Actuator Endpoint Detection:** Auto-discovers enabled Spring Actuator endpoints (`/actuator/health`, `/actuator/info`, `/actuator/prometheus`).

### 🔍 Lexer-Based Annotation & Route Parsing
- Replaces fragile regular expressions with a state-machine Java lexer.
- Supports class-level × method-level Cartesian product route expansion (`@RequestMapping`, `@GetMapping`, `@PostMapping`, `@PutMapping`, `@DeleteMapping`).
- Handles Java comments, raw strings, multiline blocks, and mixed path arrays (`value = {"/api", "/v1"}`).

### 🔗 Cross-File Constant Resolution
- Automatically indexes repository `public static final String` constants.
- Resolves constant references across classes and packages for Kafka/messaging topic names and REST route path segments (e.g. `AppConstants.ORDERS_TOPIC` -> `"orders"`).

### 🗃️ Real SQL & JPQL Query Extraction
- Extracts explicit SQL and JPQL from `@Query` annotations, text blocks, and `JdbcTemplate` calls.
- **Chained CTE Isolation:** Correctly isolates and excludes chained Common Table Expressions (`WITH a AS (...), b AS (...)`), ensuring CTE aliases never leak into the database table catalog.
- **JPQL `JOIN FETCH` Protection:** Explicitly filters out `FETCH` keywords from JPQL association joins.

### 🐋 Docker Compose Multi-Folder Discovery & Edge Inference
- **Subfolder Search:** Automatically discovers `docker-compose*.yml` / `compose*.yml` up to 2 directories deep (`deployment/`, `docker/`, `infra/`, etc.).
- **Multi-File Merging:** Intelligently merges base compose files with environment overrides.
- **Runtime Edge Inference:** Infers runtime dependencies between services based on environment variables (`*_HOST`, `*_URL`, `KAFKA_BOOTSTRAP_SERVERS`, etc.).

### 🔐 SpEL Security Normalization & Object-Level RBAC
- Parses Spring Security `@PreAuthorize` SpEL expressions (`hasRole(...)`, `hasAuthority(...)`, `isAuthenticated()`, `permitAll()`).
- Identifies object-level security flags (`#id`, `@bean.method()`, `hasPermission(...)`).

### 🛠️ CLI Flags, Extensibility & CI/CD
- **`--skip-overrides` Flag:** Allows running raw codebase scans without triggering custom `arch_overrides.py` hooks.
- **`--placeholder-sql` Flag:** Backwards compatibility mode to preserve synthetic placeholder SQL counts for older workflows.
- **GitHub Actions CI:** Added automated CI test matrix in `.github/workflows/test.yml` running across Python 3.9 and Python 3.12.


## Requirements

- **Python 3.9+** (standard library — `json`, `re`, `os`, `sys`, `datetime` — no mandatory external dependencies; optional `pyyaml` for advanced Docker compose parsing)
- **Any AI assistant** that can read/write files and run shell commands
- **Docker is optional** — if `dockerDiagram.nodes` is empty, the Docker tab shows a friendly placeholder

---

## License

MIT — Use freely in any project.

---

## Contributing

To extend or adapt this skill:

1. Edit `SKILL.md` to add new sections or update instructions
2. Edit `templates/build_html.py` to add new scanners or dashboard sections
3. Run the full test suite (`pytest -v` — 107 tests)
4. Update this `README.md`

---

*Built with ❤️ for developers who want their architecture docs to stay alive.*

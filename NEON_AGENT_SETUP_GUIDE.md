# Neon Agent Setup & Reference Guide

> **Source**: Official Neon Agent Setup instructions from [`https://neon.com/prompts/agent-setup.md`](https://neon.com/prompts/agent-setup.md)

This guide documents how to set up the Neon CLI, authenticate, and configure AI coding agents (skills + MCP) to work with Neon Serverless Postgres and Neon Object Storage for `rbi-india-explained`.

---

## 1. Prerequisites

- **Node.js `22.20` or newer** (required for installing Neon skills; CLI itself requires `20.19+`).
  ```bash
  node --version
  ```

---

## 2. Install the Neon CLI

Check for an existing installation:
```bash
neon --version
```

If not found, or to upgrade to the latest version:
```bash
npm install -g neon@latest
```

---

## 3. Sign In to Neon

Run the login command (this opens a browser window for OAuth sign-in):
```bash
neon login
```
*(Alias: `neon auth`)*

Complete the sign-in or sign-up flow in the browser before proceeding.

---

## 4. Install Neon Skills & Configure MCP

If your AI agent supports the Neon plugin, install both skills and MCP in one step:
```bash
neon plugins --agent <agent> -y
```

Otherwise, install skills and MCP server directly:
```bash
neon skills -y --global --agent <agent>
neon mcp -y --agent <agent>
```

Replace `<agent>` with your agent identifier (e.g., `claude-code`, `cursor`, `codex`, `antigravity`).  
Restart or reload your agent afterward so the MCP server and skills load.

---

## 5. Neon Skill Reference URLs

When building features on Neon, individual skills can be fetched from:
```text
https://neon.com/.well-known/agent-skills/<skill>/SKILL.md
```
Available skill identifiers include:
- `postgres`
- `object-storage`
- `auth`
- `functions`
- `ai-gateway`
- `realtime`

---

## 6. Project Configuration Notes (`rbi-india-explained`)

### Pooled vs. Direct Connection Strings
Neon provides two connection strings per branch:

1. **Pooled Connection (`-pooler` in hostname)** — Set as `DATABASE_URL` in `.env`:
   - Routes through **PgBouncer in Transaction Mode**.
   - Used by the FastAPI runtime (`app/config/database.py`).
   - Requires `prepare_threshold=None` in `psycopg3` (`connect_args`) and `sslmode=require` to prevent prepared statement mismatches across pooled transactions.
   ```env
   DATABASE_URL="postgresql+psycopg://[user]:[password]@ep-[endpoint-id]-pooler.[region].aws.neon.tech/neondb?sslmode=require"
   ```

2. **Direct Connection (no `-pooler` in hostname)** — Set as `DATABASE_DIRECT_URL` in `.env`:
   - Connects directly to the Postgres compute instance.
   - Used by Alembic (`alembic/env.py`) for DDL schema migrations (`alembic upgrade head`).
   ```env
   DATABASE_DIRECT_URL="postgresql+psycopg://[user]:[password]@ep-[endpoint-id].[region].aws.neon.tech/neondb?sslmode=require"
   ```

### Useful Neon CLI Commands
```bash
# List projects
neon projects list

# Show connection strings for a project
neon connection-string --project-id <project-id>
neon connection-string --project-id <project-id> --pooled

# List or create branches
neon branches list --project-id <project-id>
```

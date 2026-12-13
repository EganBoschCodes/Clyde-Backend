# Clyde Documentation

MCP server and HTTP API frontend for a local Home Assistant instance.

## Sections

- [Overview](#overview)
- [Project Intent](#project-intent)
- [Getting Started](#getting-started)
- [Architecture](#architecture)
- [Chat Runner](#chat-runner)
- [Additional Docs](#additional-docs)

---

## Overview

Clyde exposes a Home Assistant deployment to two consumers from a single
codebase: an **MCP server** for LLM tool use (lights, media players,
scenes, schedules) and an **HTTP API** for a custom home-frontend. It
talks to HA through the sibling `home_assistant_lib` wrapper — never
directly to Zigbee or hardware.

---

## Project Intent

This repo is **not** packaged to work out-of-the-box for arbitrary
deployments. It's my personal smart-home stack, built in the open. Two
audiences in mind:

- **Anyone watching the build** — the commit history and code are the
  documentation of what I'm trying and why.
- **Anyone forking** — take this as a starting point for your own
  smart-home project. Expect to rewrite `config.json`, the auth
  allowlist, and likely a chunk of the routines/events to match your
  hardware and preferences.

This is personal software and thus entirely made with Claude Code, so don't
look to this as my standard of quality code.

There is no support promise, no stable API, and no compatibility
guarantee across commits.

---

## Getting Started

```bash
uv sync
uv run uvicorn clyde.server:app --host 0.0.0.0 --port 8765
```

Required env vars (see `clyde/auth/config.py`):

| Variable | Purpose |
|----------|---------|
| `GOOGLE_CLIENT_ID` | OAuth client ID for the bearer-token flow |
| `GOOGLE_CLIENT_SECRET` | OAuth client secret |
| `ALLOWED_EMAILS` | Comma-separated allowlist of Google account emails |

A `config.json` at the repo root defines `lights`, `rooms`, and
`media_players` — see `clyde/utils/config.py` for the schema.

---

## Architecture

| Package | Role |
|---------|------|
| `clyde/api/` | HTTP route handlers (one file per route) |
| `clyde/tools/` | MCP tool entrypoints (one file per tool) |
| `clyde/auth/` | Google OAuth bearer-token middleware + `/authorize`, `/token` proxies |
| `clyde/managers/` | `Engine` singleton + per-room dispatch for routines and events |
| `clyde/routines/` | Long-running per-room light behaviors (`LightRoutine` subclasses) |
| `clyde/events/` | Transient per-room behaviors that preempt routines (`Event` subclasses) |
| `clyde/scheduler/` | Cron-like schedules, persisted via the state store |
| `clyde/state/` | `state.json` persistence: schedules, active routine per room, dim factor and pinned lights per room, custom (Studio) routines |
| `clyde/utils/` | Config loading, HTTP client helpers, `Result` type |
| `clyde_chat/` | Separate chat-runner service: runs headless Claude Code sessions that edit, ship and restart this stack (see [Chat Runner](#chat-runner)) |

`clyde/server.py` mounts the FastMCP app at `/mcp`, wraps it with
`AuthMiddleware`, and starts the scheduler + engine in its lifespan.

---

## Chat Runner

`clyde_chat/` backs the website's Chat tab. Each message starts a headless
`claude -p` session on the server. The session edits this repo and/or the
frontend, commits, pushes to `main`, and restarts what changed: frontend first,
backend last. It runs as its own systemd unit (`clyde-chat`) so a session can
restart `clyde-backend` without killing itself. It never imports `clyde`, so a
broken backend can't take the runner down with it.

```bash
./run-chat   # uvicorn clyde_chat.app:app, loopback only
```

The website proxies `/api/chat/*` to it. Access control lives in that proxy;
the runner itself has no auth and must never be bound to a public interface.

**HTTP API**

| Route | Purpose |
|-------|---------|
| `GET /chat/health` | `{ok, logged_in, busy}` |
| `GET /chat/sessions` | Sessions, newest first: `{id, title, status, created_at, updated_at}` |
| `POST /chat/sessions` `{message}` | Start a conversation → `201 {id}` (`409` busy, `503` not logged in) |
| `POST /chat/sessions/{id}/messages` `{message}` | Continue via `--resume` → `202` (same `409`/`503`) |
| `POST /chat/sessions/{id}/cancel` | Kill the running process group |
| `GET /chat/sessions/{id}/events?after=<seq>` | SSE: replay stored events, then live. `: ping` every 15s |

Event types: `user_message`, `auth`, `assistant_text`, `tool_use`,
`tool_result`, `status`, `result`, `error`. Every event is appended to
`~/.local/share/clyde-chat/<id>.jsonl` alongside a `sessions.json` index.
Sessions left `running` by a runner restart are marked `interrupted`. One
session runs at a time, and each run is capped at 45 minutes.

**Subscription billing only.** The runner fails closed at several layers:

1. Refuses to start without `CLAUDE_CODE_OAUTH_TOKEN` (from
   `claude setup-token`, supplied via the unit's `EnvironmentFile`).
2. Builds the child env from an allowlist, so `ANTHROPIC_*`,
   `CLAUDE_CODE_USE_*` and similar never reach `claude`.
3. Scans every settings file the child could load for `apiKeyHelper` or
   API-key `env` entries.
4. Requires `claude auth status` to report `oauth_token` / `firstParty`.
5. Kills the session if the stream-json `init` event's `apiKeySource` is
   anything but `none`. It emits an `auth` event either way.

**Session setup.** The working directory is the folder holding both repos, with
`--setting-sources user`. The runner generates a `--settings` file that merges
both repos' `.claude/settings.json` (`enabledPlugins` and hooks), and pins each
hook's `CLAUDE_PROJECT_DIR` to its own repo. That way the write-python /
write-typescript gates and the pyright / tsc checks behave as they do in each
repo. Permissions are an explicit allowlist (`clyde_chat/cli/permissions.py`)
under `--permission-mode dontAsk`, so anything not allowed is denied instead of
prompting. MCP servers are disabled (`--strict-mcp-config`).

Example unit (adjust paths and user):

```ini
[Service]
User=<deploy-user>
WorkingDirectory=<smart-home>/Clyde
EnvironmentFile=-/etc/clyde-chat.env
Environment=PATH=<home>/.local/bin:<home>/.bun/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=<smart-home>/Clyde/run-chat
Restart=on-failure
```

---

## Additional Docs

| Document | Description |
|----------|-------------|
| [routines.md](./routines.md) | Authoring long-running per-room light behaviors, plus per-light pinning and its HTTP/realtime API |
| [events.md](./events.md) | Authoring transient, preempting light behaviors |
| [media_players.md](./media_players.md) | Fire TV (ADB) integration + keepalive timer |
| [changelogs/](./changelogs/) | Version history and release notes |

---

*Last updated: v0.1.0*

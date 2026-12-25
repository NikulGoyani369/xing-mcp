# XING MCP Server

A personal **Model Context Protocol (MCP)** server for XING built with **Python FastMCP** and **Playwright**.

Because XING deprecated its public REST APIs for personal profiles, feeds, and messaging, this server uses a **persistent Playwright Chromium profile** so you can log in once manually (including 2FA) and reuse your authenticated session across MCP calls.

## Features & Tools

| Tool | Description |
| --- | --- |
| `xing_check_session` | Checks whether your persistent browser profile is currently logged into XING. |
| `xing_login` | Opens a **visible** Chromium window to `login.xing.com` so you can sign in manually (supports 2FA/CAPTCHAs). |
| `xing_get_profile` | Reads your own XING profile or a specified profile URL. |
| `xing_list_connections` | Lists your XING contacts/connections. |
| `xing_list_messages` | Lists recent conversation threads in XING Messenger. |
| `xing_read_thread` | Reads messages inside a specific conversation thread (by index or contact name). |
| `xing_reply_message` | Replies to a thread. Defaults to `confirm=False` (returns a preview); pass `confirm=True` to send. |
| `xing_create_post` | Publishes a post to your XING feed. Defaults to `confirm=False` (returns a preview); pass `confirm=True` to publish. |
| `xing_search_people` | Searches XING members by keyword. |
| `xing_search_jobs` | Searches XING job listings by keyword and optional location. |
| `xing_list_birthdays` | Lists recent or upcoming birthday notifications on XING. |
| `xing_list_notifications` | Lists recent XING notifications (role changes, work anniversaries, birthdays, job alerts). |

## Safety & Confirmation

Write actions (`xing_reply_message` and `xing_create_post`) default to `confirm=False`, returning a preview first so you or your agent can review the exact text and recipient before sending.

## Setup

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install package dependencies
pip install -e .

# 3. Install Chromium for Playwright
playwright install chromium
```

## MCP Client Configuration

Add this server to your MCP client config (e.g. Antigravity `mcp_config.json`, Claude Desktop, or Cursor):

```json
{
  "mcpServers": {
    "xing": {
      "command": "C:\\path\\to\\xing-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "xing_mcp.server"],
      "env": {
        "PYTHONPATH": "C:\\path\\to\\xing-mcp\\src",
        "XING_MCP_LOCALE": "en-US",
        "XING_MCP_HEADLESS": "false"
      }
    }
  }
}
```

### Optional Environment Variables

- `XING_MCP_PROFILE_DIR`: Custom directory for the persistent Chromium session (defaults to `~/.xing-mcp/browser-profile`).
- `XING_MCP_LOCALE`: Browser locale (defaults to `en-US`, e.g., set to `de-DE` for German XING UI).
- `XING_MCP_HEADLESS`: Set to `false` (recommended) to keep the browser visible and prevent XING from dropping the session across tool calls (defaults to `true`).

## First-Time Login

1. Connect the `xing` MCP server in your client.
2. Ask your assistant to run `xing_login`.
3. Sign in inside the Chromium window that opens. Once logged in, the window closes automatically and your session is saved for future tool calls.

## Agents

The `agents/` directory includes ready-to-use agent definitions for Antigravity plugins/custom agents:

- `agents/xing-orchestrator.md`: Main coordinator ("hero") agent that orchestrates the full XING workflow.
- `agents/xing-login.md`: Checks session state and runs `xing_login` when needed.
- `agents/xing-messages.md`: Summarizes XING Messenger threads and highlights replies needed.
- `agents/xing-birthdays.md`: Checks birthday notifications and drafts birthday wishes (approval required).
- `agents/xing-congratulations.md`: Checks role changes/anniversaries and drafts congratulations (approval required).
- `agents/xing-jobs.md`: Searches XING jobs matched to your profile and preferences.
- `agents/xing-poster.md`: Drafts XING posts (`confirm=False` preview) and publishes only after approval.

## Maintaining Selectors

Because this server automates XING's web UI, DOM selectors in `src/xing_mcp/selectors.py` and `src/xing_mcp/server.py` may need occasional updates if XING redesigns a page.

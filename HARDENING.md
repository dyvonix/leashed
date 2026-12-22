# Leashed — hardening changes

**Leashed** is a hardened fork of ULTRON (by FatihMakes). It keeps ULTRON's features and tightens the places where a model, a web
page, a plugin or someone on your network could make it do more than you intended.
It is a security review's worth of fixes, not a guarantee. Read
[Limits](#limits-read-this) before running it.

## Install and run

Requires **Python 3.11–3.13**.

```bash
git clone https://github.com/dyvonix/leashed.git
cd leashed
python setup.py        # installs dependencies and the Playwright browsers
python main.py         # first run opens the setup screen (add your Gemini key there)
```

Safest way to try it: a separate OS user account or a virtual machine, and a
throwaway API key. ULTRON can control your mouse, keyboard, files and shell-adjacent
tools by design.

**Never commit `config/api_keys.json` with a key in it.** The file is tracked (as an
empty template) in the upstream repository, so `.gitignore` does not protect it. If
you fork this, run `git update-index --skip-worktree config/api_keys.json` first.

## What changed

| Area | Change |
|---|---|
| **Phone dashboard** (`dashboard/`) | Listens on `127.0.0.1` unless you set `"dashboard_lan": true`; HTTPS is on by default (`"dashboard_https": false` to turn off). No auth tokens in URLs: WebSockets use one-time 30-second tickets, downloads use the bearer header. Paired phones expire after 30 days; per-device revoke (`/api/devices`, `/api/revoke-device`). |
| **Project builder** (`actions/dev_agent.py`) | Model-chosen run commands are limited to a script inside the project (`python`, `node`, `npm start/test/run`); no shell. `pip install` takes only plain package names, auto-installs only a built-in safe list (others need `"dev_agent_auto_install": true`), wheels only. No `shell=True`. |
| **Cloud server** (`core/cloud.py`) | Scheduling and briefing changes are refused after a turn has read web/file content (closes a persistent prompt-injection gap). Pre-auth connection caps (handshake timeout, per-address and global limits, handshake failures count as strikes). Firewall keeps the real SSH port open. Remote command arguments quoted; dependency versions bounded. |
| **Plugins** (`core/plugin_loader.py`) | A plugin loads only if its SHA-256 (plus `plugins/__init__.py` and `_helper.py` files) is approved in `config/plugin_trust.json`. Disabled plugins are not imported. Approve with `python -m core.plugin_loader trust NAME.py` **after reading the file**; also `list`, `untrust`. |
| **Background tasks** (`core/tasks/`, `actions/background_tasks.py`) | `fetch_page` follows only addresses the model was given (task text, your notes, search results, pages already read), which blocks "fetch evil.example/?d=<secret>" exfiltration. Task attachments limited to Desktop/Documents/Downloads/Pictures/Videos/Music/`uploads` and never credential-looking files. Private-address check uses "not public" (covers `100.64.0.0/10`, Tailscale, IPv6-wrapped IPv4); connect is pinned to the checked address (DNS rebinding); 45-second fetch deadline. |
| **Removed** | `ULTRON LOCAL/` — an older copy of the code with an `exec()` "sandbox" for model-written Python. |

## What you will notice

- Phone control stops working until `"dashboard_lan": true` is set, and phones must trust the self-signed certificate once.
- Existing plugins stay unloaded until you approve them.
- Background agents cannot open a URL they made up; they search first.
- Anything beyond the safe package list is not auto-installed.

## Limits (read this)

- **Not a full audit.** Reviewed: dev_agent, dashboard, `core/cloud.py`, `core/plugin_loader.py`, `core/tasks/`. **Not reviewed:** `plugins/cloud_agent.py` and `plugins/telegram_remote.py` (not in the repository), `providers/`, `gui/`, most of `actions/`, voice/audio code.
- **Lightly tested.** Validators, the connect guard (against a stand-in for urllib3), the plugin loader, URL provenance and the link server were exercised with local tests. The full app, the dashboard with a real phone, a real VPS deploy, and `fetch_document` against live sites were **not** run.
- Prompt injection can still talk a model into things its tools allow. These changes shrink what the tools allow; they do not make the model trustworthy.
- If you can edit `config/`, you can approve your own plugin. The trust list stops dropped or tampered files, not a compromised account.
- Non-commercial use only (CC BY-NC 4.0).

Found a hole? Open an issue.

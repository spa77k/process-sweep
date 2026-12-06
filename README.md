# process-sweep

**English** | [日本語](README.ja.md)

An agent skill that finds leftover processes on macOS and stops only what is safe to stop.

Long coding sessions leave behind forgotten dev servers, headless browsers from finished runs, stuck app updaters, and idle Docker VMs eating memory and CPU. `process-sweep` runs a read-only scan over your processes, checks each candidate by kind, reports a table with reasons, and stops only what you approve — without touching macOS system processes, resident apps, or active work in other sessions.

Works with Claude Code, Codex, Antigravity (`agy`) and any agent that supports the [Agent Skills](https://agentskills.io) `SKILL.md` format.

## Why use it

- **No more squinting at Activity Monitor or `ps`.** A read-only script groups your processes by kind with age, memory, CPU, and listening ports, hiding system noise and resident apps by default.
- **Context before killing.** Instead of guessing from a PID, the agent checks working directories, parent processes, scratchpad activity, and `docker ps` before marking anything as a candidate.
- **Nothing stops behind your back.** It reports candidates in a table and stops only what you approve (unless you asked it to stop them in your initial request), sending `SIGTERM` first and asking before `kill -9`.
- **Safe alongside other agent sessions.** It leaves the agent itself and active work in other sessions alone, and skips `launchd`-managed services that would restart anyway.

## What it finds

- **Dev servers left running (`dev-server`).** Forgotten `vite`, `astro`, `next`, `wrangler`, `webpack`, `http.server`, `live-server`, `serve`, `nodemon`, `tsx watch`, `jekyll`, `hugo`, or `docusaurus` servers started hours ago with no session using them.
- **Leftover headless browsers (`headless`).** Playwright, Puppeteer, `--headless`, or `chrome-headless-shell` processes whose owning session has ended.
- **Stuck updaters (`updater`).** Background updaters such as Squirrel `ShipIt`, app updaters, or `softwareupdate` lingering for hours.
- **Idle Docker / OrbStack VMs (`vm`).** OrbStack, Docker Desktop, `qemu-system`, `colima`, or `lima` running with zero containers. Notes that disk space may still be reclaiming right after a large deletion.
- **Test servers (`server`).** Local Java servers (Paper, Spigot, Purpur, Velocity, Forge, Fabric, `*server*.jar`) left running after testing. Confirms it is not production and nobody is connected; if people are connected, it follows the `headcount` skill.
- **Old orphans and stale agent work (`orphan`, `agent-work`, `other`).** Processes reparented to PID 1 running over 6 hours with under 1% CPU, or agent scratchpad jobs with no updates for 30+ minutes and near-zero CPU — flagged only once identified as unneeded.

## What it never touches

- **macOS system processes** (`system`)
- **The AI agent itself** (`agent`: Claude Code, Codex, OpenCode, Antigravity, T3 Code, native hosts)
- **Resident apps** (`app`: apps under `/Applications/` or `.app/Contents/` and their helpers)
- **Active work in other sessions** (ongoing `agent-work`)
- **`launchd`-managed services** (entries in `launchctl list`, which macOS restarts if stopped)

## What it does

1. **Scan.** Runs the read-only `scripts/scan.py` over the current user's processes (`--all` also shows hidden system, app, and active-session processes).
2. **Check by kind.** Inspects each candidate: `lsof` working directory and port for dev servers, parent process and scratchpad activity for headless browsers and agent work, `docker ps` for VMs, and production/connection status for servers. Excludes `launchd`-managed services.
3. **Report.** Presents candidates in a table (PID, process, age, memory, why it is safe to stop) and summarizes what was left running in one short note per kind.
4. **Stop and verify.** Stops only what you approve (if your initial request already asked to stop them, it does not ask again): sends `kill <PID>` (`SIGTERM`), waits a few seconds, verifies exit with `ps -p <PID>` and confirms listening ports stopped accepting connections. If a process does not exit, it reports why and asks before using `kill -9`. Docker VMs are stopped with their own command (such as `orbctl stop`).

## Sample output

Running `python3 skills/process-sweep/scripts/scan.py` directly prints candidates without stopping anything:

```text
KIND           PID   PPID     AGE     MB  CPU%  PORTS   NOTE / COMMAND
dev-server   41820      1   14.2h    184   0.0  5173    candidate
           node ./node_modules/.bin/vite --port 5173
headless     42105      1    5.4h    312   0.1  9222    candidate
           chrome-headless-shell --headless --remote-debugging-port=9222
updater      18432      1   18.0h     28   0.0  -       candidate: lingering
           /Applications/Example.app/Contents/Frameworks/Squirrel.framework/Versions/A/Resources/ShipIt
vm            7452      1    3.5d    216   0.2  32222   check the container count
           /Applications/OrbStack.app/Contents/Frameworks/OrbStack Helper.app/Contents/MacOS/OrbStack Helper vmgr

Hidden (show with --all): system 310, app 42, agent-work 12, agent 8

Running Docker containers: 0
```

## Requirements

- macOS
- Python 3 (standard library only; no extra packages)
- Claude Code, Codex, Antigravity (`agy`), or any agent supporting the [Agent Skills](https://agentskills.io) `SKILL.md` format

## Install

### All agents at once

```bash
npx skills add spa77k/process-sweep -g
```

Uses the [skills CLI](https://github.com/vercel-labs/skills). It asks which agents to install into.

### Manually

```bash
git clone https://github.com/spa77k/process-sweep.git
```

Then copy or symlink `skills/process-sweep` into your agent's skill folder:

| Agent | Global | Per project |
|---|---|---|
| Claude Code | `~/.claude/skills/process-sweep` | `.claude/skills/process-sweep` |
| Codex | `~/.agents/skills/process-sweep` | `.agents/skills/process-sweep` |
| Antigravity CLI (`agy`) | `~/.gemini/antigravity-cli/skills/process-sweep` | `.agents/skills/process-sweep` |
| Antigravity IDE | `~/.gemini/config/skills/process-sweep` | `.agents/skills/process-sweep` |

## Usage

The skill triggers on requests like these:

```
Any wasted processes running?
My Mac is slow — check what's left running.
Free up some memory.
```

Or call it directly: `/process-sweep`.

## License

MIT

---
name: process-sweep
description: "Find leftover processes running on macOS (forgotten dev servers, lingering headless browsers, stuck updaters, Docker VMs with no containers) and stop only what is safe to stop — use when asked 'any wasted processes?', 'my Mac is slow', or 'free up memory'. Macで動きっぱなしの無駄なプロセス（閉じ忘れの開発サーバー、残ったヘッドレスブラウザ、終わらない更新プログラム、コンテナの無いDocker VMなど）を洗い出し、止めてよいものだけを止める。「無駄なプロセスない？」「Macが重い」「メモリを空けたい」と頼まれたときに使う。"
---

# process-sweep

## 1. List processes

```sh
python3 <skill-dir>/scripts/scan.py        # candidates only
python3 <skill-dir>/scripts/scan.py --all  # also show system, resident apps, and active sessions
```

Read-only script. Classifies the current user's processes by kind and prints age, memory, CPU, and listening ports.

## 2. Check by kind

| Kind | What to check | Condition to mark as a candidate |
|---|---|---|
| dev-server | Working directory (`lsof -a -p <PID> -d cwd`) and port | Started hours ago and no session is using it |
| headless | Parent process and any scratchpad path in the command | The owning session has ended |
| agent-work | Recently modified files in the scratchpad directory (`find <dir> -mmin -30`) | No updates for 30+ minutes and CPU is near 0 |
| updater | Whether the main app is running and whether update cache remains | Lingering for hours |
| vm | Container count from `docker ps` | 0 containers. Exclude VMs when the count is `unknown`. Note that after a large deletion, it may still be reclaiming disk space |
| server | Production or test; whether anyone is connected | A finished test server. If anyone is connected, follow the `headcount` skill |
| orphan / other | Identify it from the command | Only when identified and clearly unneeded |

Do not stop: `system`, the AI agent itself, resident apps, or active work from other sessions. Exclude anything managed by `launchd` (listed in `launchctl list`), because it will restart if stopped.

## 3. Report

Present candidates in a table (PID, what it is, age, memory, why it is safe to stop). Summarize what was left running in one short note per kind.

## 4. Stop

Stop only what the user approves. If the original request already asked to stop them, do not ask again.

1. Immediately before sending `kill <PID>` (TERM), verify the PID and command with `ps -p <PID> -o pid,command`.
2. Wait a few seconds and confirm it exited with `ps -p <PID>`. If it was listening on a port, also confirm it no longer accepts connections.
3. If it does not stop, report why and ask before using `kill -9`.
4. Stop Docker VMs with their own command (such as `orbctl stop`).

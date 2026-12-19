#!/usr/bin/env python3
"""List your own processes on macOS, classified by whether they are worth stopping. Read-only.

Usage: python3 scan.py [--all]
  --all  also show system processes, resident apps and active agent work
"""
import os
import re
import subprocess
import sys
import time
from datetime import datetime

SYSTEM = re.compile(r"^(/System/|/usr/libexec/|/usr/sbin/|/sbin/|/Library/Apple/|/usr/bin/(ssh-agent|login)|"
                    r"/Library/Developer/PrivateFrameworks/CoreSimulator|/Library/Input Methods/|"
                    r"[a-z]+d$|autofsd|automountd)")
AGENT = re.compile(r"(^|/)(claude|codex|opencode|agy)( |$)|T3 Code|codex app-server|codex-code-mode-host|--chrome-native-host")
SCRATCH = re.compile(r"/private/tmp/claude-\d+/|/tmp/claude-\d+/")
DEV_SERVER = re.compile(r"astro(\.mjs)? (dev|preview)|vite( |$)|next (dev|start)|wrangler dev|webpack.*serve|"
                        r"http\.server|live-server|serve -|nodemon|tsx watch|jekyll serve|hugo server|docusaurus (start|serve)")
UPDATER = re.compile(r"ShipIt|updater|Updater|softwareupdate")
HEADLESS = re.compile(r"--headless|playwright|puppeteer|chrome-headless-shell")
VM = re.compile(r"OrbStack Helper.*vmgr|com\.docker\.(backend|virtualization)|qemu-system|colima|lima")
JAVA_SERVER = re.compile(r"java .*-jar .*(paper|spigot|purpur|velocity|forge|fabric|server)[^ ]*\.jar", re.I)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def docker_container_count():
    try:
        result = subprocess.run(["docker", "ps", "-q"], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if result.returncode != 0:
        return "unknown"
    return str(sum(1 for line in result.stdout.splitlines() if line.strip()))


def listening_ports():
    ports = {}
    for line in run(["lsof", "-a", "-nP", "-iTCP", "-sTCP:LISTEN", "-u", str(os.getuid())]).splitlines()[1:]:
        f = line.split()
        if len(f) >= 9:
            ports.setdefault(int(f[1]), set()).add(f[8].rsplit(":", 1)[-1])
    return ports


def classify_own(cmd, ppid, age_h, cpu):
    if SYSTEM.search(cmd):
        return "system", "leave"
    if AGENT.search(cmd):
        return "agent", "agent itself; leave"
    if VM.search(cmd):
        return "vm", "check the container count"
    if UPDATER.search(cmd):
        return "updater", "candidate: lingering" if age_h > 6 else "may be updating"
    if DEV_SERVER.search(cmd):
        return "dev-server", "candidate" if age_h > 2 else "may be in use"
    if HEADLESS.search(cmd):
        return "headless", "candidate" if age_h > 1 else "may be in use"
    if JAVA_SERVER.search(cmd):
        return "server", "candidate if a test server; confirm it is not production"
    if "/Applications/" in cmd or ".app/Contents/" in cmd:
        return "app", "resident app; leave"
    if ppid == 1 and age_h > 6 and cpu < 1:
        return "orphan", "old orphan; identify it first"
    return "other", ""


def agent_work(age_h, cpu):
    if age_h > 2 and cpu < 1:
        return "agent-work", "possible leftover; check the owning session"
    return "agent-work", "active agent work; leave"


def main():
    show_all = "--all" in sys.argv
    uid = os.getuid()
    out = run(["ps", "-axo", "pid=,ppid=,uid=,rss=,%cpu=,lstart=,command="])
    procs = {}
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+(\w{3} \w{3}\s+\d+ [\d:]+ \d{4})\s+(.*)", line)
        if not m or int(m.group(3)) != uid:
            continue
        pid, ppid = int(m.group(1)), int(m.group(2))
        start = datetime.strptime(m.group(6), "%a %b %d %H:%M:%S %Y")
        procs[pid] = dict(pid=pid, ppid=ppid, rss=int(m.group(4)) // 1024, cpu=float(m.group(5)),
                          start=start, cmd=m.group(7))
    now = datetime.now()
    me, skip = os.getpid(), set()
    while me in procs and me not in skip:
        skip.add(me)
        me = procs[me]["ppid"]
    memo = {}

    def kind_of(pid):
        if pid in memo:
            return memo[pid]
        v = procs[pid]
        memo[pid] = ("other", "")  # guard against cycles
        age_h = (now - v["start"]).total_seconds() / 3600
        own = classify_own(v["cmd"], v["ppid"], age_h, v["cpu"])
        parent = kind_of(v["ppid"])[0] if v["ppid"] in procs else None
        if own[0] in ("system", "agent"):
            res = own
        elif parent in ("agent", "agent-work") or SCRATCH.search(v["cmd"]):
            res = agent_work(age_h, v["cpu"])
        elif parent == "app" and own[0] in ("app", "other"):
            res = ("app", "resident app; leave")
        else:
            res = own
        memo[pid] = res
        return res

    ports = listening_ports()
    rows = []
    hidden = {}
    for pid, v in procs.items():
        if pid in skip:
            continue
        age_h = (now - v["start"]).total_seconds() / 3600
        kind, note = kind_of(pid)
        if not show_all and (kind in ("system", "agent", "app")
                             or (kind == "agent-work" and note.startswith("active"))):
            hidden[kind] = hidden.get(kind, 0) + 1
            continue
        rows.append((kind, v, age_h, note))
    order = ["dev-server", "headless", "updater", "orphan", "vm", "server", "agent-work", "other", "app", "agent", "system"]
    rows.sort(key=lambda r: (order.index(r[0]), -r[2]))
    print(f"{'KIND':<11}{'PID':>7}{'PPID':>7}{'AGE':>8}{'MB':>7}{'CPU%':>6}  {'PORTS':<6}  NOTE / COMMAND")
    for kind, v, age_h, note in rows:
        age = f"{age_h / 24:.1f}d" if age_h >= 24 else f"{age_h:.1f}h"
        port = ",".join(sorted(ports.get(v["pid"], []))) or "-"
        print(f"{kind:<11}{v['pid']:>7}{v['ppid']:>7}{age:>8}{v['rss']:>7}{v['cpu']:>6.1f}  {port:<6}  {note}")
        print(f"{'':>11}{v['cmd'][:200]}")
    docker = docker_container_count()
    if hidden:
        print("\nHidden (show with --all): " + ", ".join(f"{k} {n}" for k, n in hidden.items()))
    print(f"\nRunning Docker containers: {docker}")


if __name__ == "__main__":
    main()

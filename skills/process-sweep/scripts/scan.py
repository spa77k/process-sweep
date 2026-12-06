#!/usr/bin/env python3
"""自分のユーザーのプロセスを、止める候補かどうかの分類つきで一覧にする（読み取りだけ）。

使い方: python3 scan.py [--all]
  --all  システム・常駐アプリも含めて全部出す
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


def listening_ports():
    ports = {}
    for line in run(["lsof", "-a", "-nP", "-iTCP", "-sTCP:LISTEN", "-u", str(os.getuid())]).splitlines()[1:]:
        f = line.split()
        if len(f) >= 9:
            ports.setdefault(int(f[1]), set()).add(f[8].rsplit(":", 1)[-1])
    return ports


def classify_own(cmd, ppid, age_h, cpu):
    if SYSTEM.search(cmd):
        return "system", "触らない"
    if AGENT.search(cmd):
        return "agent", "AIエージェント本体。触らない"
    if VM.search(cmd):
        return "vm", "コンテナ数を確かめて判断"
    if UPDATER.search(cmd):
        return "updater", "長く残っていれば候補" if age_h > 6 else "更新中の可能性"
    if DEV_SERVER.search(cmd):
        return "dev-server", "候補" if age_h > 2 else "使用中の可能性"
    if HEADLESS.search(cmd):
        return "headless", "候補" if age_h > 1 else "使用中の可能性"
    if JAVA_SERVER.search(cmd):
        return "server", "テスト用なら候補。本番かどうか確かめる"
    if "/Applications/" in cmd or ".app/Contents/" in cmd:
        return "app", "常駐アプリ。触らない"
    if ppid == 1 and age_h > 6 and cpu < 1:
        return "orphan", "親がいない古いプロセス。中身を確かめる"
    return "other", ""


def agent_work(age_h, cpu):
    if age_h > 2 and cpu < 1:
        return "agent-work", "作業の残りの可能性。持ち主のセッションを確かめる"
    return "agent-work", "ほかのセッションが作業中。触らない"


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
        memo[pid] = ("other", "")  # 循環よけ
        age_h = (now - v["start"]).total_seconds() / 3600
        own = classify_own(v["cmd"], v["ppid"], age_h, v["cpu"])
        parent = kind_of(v["ppid"])[0] if v["ppid"] in procs else None
        if own[0] in ("system", "agent"):
            res = own
        elif parent in ("agent", "agent-work") or SCRATCH.search(v["cmd"]):
            res = agent_work(age_h, v["cpu"])
        elif parent == "app" and own[0] in ("app", "other"):
            res = ("app", "常駐アプリ。触らない")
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
                             or (kind == "agent-work" and note.startswith("ほかの"))):
            hidden[kind] = hidden.get(kind, 0) + 1
            continue
        rows.append((kind, v, age_h, note))
    order = ["dev-server", "headless", "updater", "orphan", "vm", "server", "agent-work", "other", "app", "agent", "system"]
    rows.sort(key=lambda r: (order.index(r[0]), -r[2]))
    print(f"{'種類':<11}{'PID':>7}{'親':>7}{'経過':>8}{'MB':>7}{'CPU%':>6}  ポート  メモ / コマンド")
    for kind, v, age_h, note in rows:
        age = f"{age_h / 24:.1f}日" if age_h >= 24 else f"{age_h:.1f}時間"
        port = ",".join(sorted(ports.get(v["pid"], []))) or "-"
        print(f"{kind:<11}{v['pid']:>7}{v['ppid']:>7}{age:>8}{v['rss']:>7}{v['cpu']:>6.1f}  {port:<6}  {note}")
        print(f"{'':>11}{v['cmd'][:200]}")
    docker = run(["sh", "-c", "docker ps -q 2>/dev/null | wc -l"]).strip()
    if hidden:
        print("\n省いたもの（--all で表示）: " + "、".join(f"{k} {n}件" for k, n in hidden.items()))
    print(f"\n動いているDockerコンテナ: {docker or '確認できない'}")


if __name__ == "__main__":
    main()

# process-sweep

[English](README.md) | **日本語**

Macで動きっぱなしの無駄なプロセスを洗い出し、止めてよいものだけを止めるエージェント用スキルです。

作業を続けていると、閉じ忘れた開発サーバー、役目を終えたヘッドレスブラウザ、終わらない更新プログラム、コンテナが空のままのDocker VMが裏に残り、メモリやCPUを使い続けます。`process-sweep` を入れると、エージェントが読み取り専用のスクリプトで自分のプロセスを分類し、種類ごとに実態を確かめたうえで候補を表にまとめ、承認したものだけを止めます。macOSのシステムや常駐アプリ、別セッションの作業中プロセスには触れません。

Claude Code、Codex、Antigravity（`agy`）など、[Agent Skills](https://agentskills.io) の `SKILL.md` 形式に対応したエージェントで使えます。

## 入れるとどうなるか

- **アクティビティモニタや `ps` を目視で追わずに済みます。** 読み取り専用のスクリプトがプロセスを種類ごとに分け、経過時間・メモリ・CPU・待ち受けポートを一覧にします。システムや常駐アプリは既定で隠れます。
- **PIDだけで当てずっぽうに止めません。** 候補にする前に、作業フォルダ・親プロセス・スクラッチパッドの更新状況・`docker ps` などを種類ごとに確かめます。
- **勝手に止めません。** 候補を表で報告し、承認したものだけを `SIGTERM` で止めます（最初の依頼で「止めて」と言われていた場合を除く）。止まらなければ理由を報告し、`kill -9` は聞いてから使います。
- **ほかのセッションの作業を邪魔しません。** エージェント本体や別セッションで動いている作業は残し、止めても起動し直される `launchd` 管理のサービスも候補から外します。

## 見つけるもの

- **閉じ忘れた開発サーバー（`dev-server`）。** 何時間も前から動きっぱなしで、どのセッションも使っていない `vite`・`astro`・`next`・`wrangler`・`webpack`・`http.server`・`live-server`・`serve`・`nodemon`・`tsx watch`・`jekyll`・`hugo`・`docusaurus` など。
- **残ったヘッドレスブラウザ（`headless`）。** 持ち主のセッションが終わったあとも居残っている Playwright・Puppeteer・`--headless`・`chrome-headless-shell`。
- **終わらない更新プログラム（`updater`）。** Squirrel の `ShipIt`、アプリのアップデータ、`softwareupdate` など、何時間も残っているもの。
- **コンテナが0個のDocker・OrbStack VM（`vm`）。** 起動中のコンテナが無い OrbStack・Docker Desktop・`qemu-system`・`colima`・`lima`。直前に大量削除した後は、空き容量の回収中の場合があることも添えます。
- **使い終わったテストサーバー（`server`）。** テスト用に動かしたままの Java サーバー（Paper・Spigot・Purpur・Velocity・Forge・Fabric・`*server*.jar`）。本番でないことと接続者がいないことを確かめ、接続者がいれば `headcount` スキルに従います。
- **古い孤児プロセスと放置された作業（`orphan`・`agent-work`・`other`）。** 親が PID 1 のまま6時間以上たって CPU が1%未満のプロセスや、30分以上更新が止まり CPU もほぼ0のスクラッチパッド作業。正体が分かり不要と言えるものだけ候補にします。

## 触らないもの

- **macOSのシステムプロセス**（`system`）
- **AIエージェント本体**（`agent`: Claude Code・Codex・OpenCode・Antigravity・T3 Code など）
- **常駐アプリ**（`app`: `/Applications/` や `.app/Contents/` 配下のアプリ本体とその補助プロセス）
- **別セッションで動いている作業**（稼働中の `agent-work`）
- **`launchd` 管理のサービス**（`launchctl list` に出るもの。止めても起動し直されるため候補にしません）

## やること

1. **一覧を出す。** 読み取り専用の `scripts/scan.py` で自分のユーザーのプロセスを分類します（`--all` を付けるとシステム・常駐アプリ・作業中のセッションも表示します）。
2. **種類ごとに確かめる。** 開発サーバーは `lsof` で作業フォルダとポート、ヘッドレスブラウザや作業プロセスは親プロセスとスクラッチパッドの更新、VM は `docker ps`、サーバーは本番かテストかと接続者の有無を調べます。`launchd` 管理のものは外します。
3. **報告する。** 候補を表（PID・何のプロセスか・経過時間・メモリ・止めてよい理由）にし、止めなかったものは種類ごとに一言でまとめます。
4. **止めて確かめる。** ユーザーが止めると言ったものだけ（最初の依頼で「止めて」と言われていればそのまま）`kill <PID>`（`SIGTERM`）で止め、数秒後に `ps -p <PID>` とポートの疎通で終了を確かめます。止まらなければ理由を報告し、`kill -9` は聞いてから使います。Docker VM は `orbctl stop` など各ソフトの止め方で止めます。

## 出力の例

`python3 skills/process-sweep/scripts/scan.py` を単体で実行すると、プロセスを止めずに候補だけを一覧で出します。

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

## 動作環境

- macOS
- Python 3（標準ライブラリのみ。追加パッケージは要りません）
- Claude Code、Codex、Antigravity（`agy`）など、[Agent Skills](https://agentskills.io) の `SKILL.md` 形式に対応したエージェント

## 入れ方

### 全エージェントにまとめて

```bash
npx skills add spa77k/process-sweep -g
```

[skills CLI](https://github.com/vercel-labs/skills) を使います。どのエージェントに入れるかを聞かれます。

### 手で入れる

```bash
git clone https://github.com/spa77k/process-sweep.git
```

`skills/process-sweep` を、各エージェントのスキルフォルダにコピーするか、シンボリックリンクを張ります。

| エージェント | 全プロジェクト共通 | プロジェクトごと |
|---|---|---|
| Claude Code | `~/.claude/skills/process-sweep` | `.claude/skills/process-sweep` |
| Codex | `~/.agents/skills/process-sweep` | `.agents/skills/process-sweep` |
| Antigravity CLI（`agy`） | `~/.gemini/antigravity-cli/skills/process-sweep` | `.agents/skills/process-sweep` |
| Antigravity IDE | `~/.gemini/config/skills/process-sweep` | `.agents/skills/process-sweep` |

## 使い方

次のように頼むと動きます。

```
無駄なプロセスない？
Macが重いから裏で残っているものを見て
メモリを空けたい
```

直接呼ぶこともできます: `/process-sweep`

## ライセンス

MIT

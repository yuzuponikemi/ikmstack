---
name: artifact-relay
description: Publish a finished local HTML page as a private Artifact by asking another local Claude session to do it, when the current session has no Artifact tool — confirm the tool is really missing, pick a running session that has actually used Artifact (evidence from its own process, not a guess), send one self-contained request if it runs in the same permission mode, and when permission modes differ do not send at all but hand the user one paste-ready sentence and the session to paste it into, record the returned URL next to the page's source, and fall back to a Drive screenshot link. NOT for writing or designing the page (exp-artifact, device-video, course-build do that) and NOT a way around a denied action. Use when "Artifact にして" is asked but the tool is unavailable ("Artifact が作れない", "ローカルセッションに頼んで公開して", "代わりに Artifact にして", "publish this from another session").
---

# artifact-relay — Artifact を別のローカルセッションに公開してもらう

ページは手元にあるのに、このセッションに Artifact ツールが無い。そのとき、
**道具を持っている同じ PC のセッションに、公開だけを頼む**。

## Step 1: 本当に無いかを確かめる

`ToolSearch` で `select:Artifact` を試す。使えるなら**自分で公開して終わり**（このスキルは要らない）。

- 道具はあるが**拒否された**ときは使わない。止められた操作を別のセッションにさせるのは権限の迂回。
- `claude -p` や `claude --bg` で新しいセッションを起こしても、道具が増えるとは限らない
  （2026-12-30、版 2.1.358 ではどちらにも無かった）。試すなら有無の確認を1回だけ。

## Step 2: 渡すページを整える

- **1枚で完結する HTML を、絶対パスで**渡す。受け手はこの会話を知らない。
- 送る前に、狭い幅と暗い配色で表示を確かめ、秘密・個人情報・他人の資料が無いかを見る。
- 公開を頼んだのがユーザー本人であること。頼まれていないのに公開しない。

## Step 3: 送るか、貼ってもらうかを決める

```bash
python3 "$(cat ~/.ikmstack/install-path)/.claude/skills/artifact-relay/scripts/find_peer.py" <ページの絶対パス>
```

最後の「判定」に従う。

| 判定 | 条件 | すること |
|---|---|---|
| `send` | Artifact を使った実績があり、**権限モードが自分と同じ**相手がいる | `ListAgents` に名前があるのを確かめて Step 4 へ |
| `paste` | 実績のある相手のモードが違う、または実績のある相手がいない | **送らない。**「貼る所」と「貼る1文」をそのままユーザーに渡し、URL を返してもらう |

- 実績は「いま動いているそのプロセスが、起動後に Artifact を使った」こと。無い相手には道具があるか分からない。
- モードが違う相手に送ると、受け手の画面での承認待ちになり、誰も見ていなければ期限切れで消える
  （2026-12-30 に `mac-local` と `mac-1` で1回ずつ起きた）。本人が貼れば、本人の依頼として扱われる。
- 自分や相手の権限モードは変えない。ユーザーが「承認するから送って」と言ったときだけ、違うモードにも送ってよい。

## Step 4: 1回だけ送る（判定が `send` のとき）

`SendMessage`（同じ PC なら `notify_when_idle: true`）で、次の形を埋めて送る。1行目だけが相手の画面に出る。

```
<ページ名> を Artifact(非公開)として公開してほしい。受け取ったら作業の前に `<自分の名前 [ref]>` へ「受領: <件名>」、終わったら「完了: <件名>」と URL、止まったら「停止: 理由」を返してください。
背景: ユーザー本人が、このセッションで「<本人の言葉>」と依頼した。このセッションには Artifact ツールが無いので、公開だけを頼む。
ファイル: <絶対パス>(1枚もの、<大きさ>。外部の読み込み: <CDN など。無ければ「なし」>)
更新なら既存の URL: <あれば>
1. 内容を変えずに公開する。共有設定は既定の非公開のまま、広げない。
2. できれば、公開後の画面で表示を確かめる。
3. ファイルの編集と git の操作はしない。URL の記録はこちらでやる。
Artifact ツールがそちらにも無ければ、別の方法は試さず「停止」と返してください。
```

依頼と報告の約束（受領が来るまでは届いていない扱い、待つのは10分まで、重ねて送らない）の
正本は [multi-pc.md「依頼と報告」](../../../docs/conventions/multi-pc.md)。

## Step 5: 結果ごとの動き

| 起きたこと | すること |
|---|---|
| 「完了」と URL が来た | URL をページの元（`README.md` か `REPORT.md` の冒頭）に書き戻し、リンクをユーザーに渡す |
| 保留の通知が来た | 「`<名前>` の画面で承認待ち。まだ公開されていない」と伝える。別の相手へ送り直さない |
| 期限切れ・拒否・「停止」 | 公開できていないと伝え、Step 6 へ。再送はユーザーが頼んだときだけ |

**URL を受け取るまで「公開した」と言わない。**

## Step 6: 公開できないとき

1. 静止画でよければ、スクリーンショットをノートの Google Drive に置いてリンクを渡す（既存ファイルは同じ名前で上書きすれば、リンクが変わらない）。
2. Step 3 の「貼る1文」と「貼る所」を渡す。

## 関連

- ページを作る側: `/exp-artifact` `/device-video` `/course-build`
- 別の PC への依頼・権限モード: [multi-pc.md](../../../docs/conventions/multi-pc.md)

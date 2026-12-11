---
# タイトル案:
# 1. Claude Codeのブラウザ操作はego liteで｜画面を奪われずログインも引き継ぐ手順（47字・採用）
# 2. Claude Codeでブラウザ操作を任せるego lite｜裏で動くAIブラウザの導入と注意点（48字）
# 3. Claude Codeのブラウザ操作にego liteを使う手順｜Claude in Chromeとの違い（47字）
#
# 読者の悩み1文:
# Claude Code にブラウザ操作を任せたいが、自分の作業中の画面を奪われたり、ログインや人間確認で止まったりして、実務で使えない。
#
# 狙う語:
# 主: claude code ブラウザ操作（月480） / 副: ブラウザ操作 ai（月210）、ai ブラウザ（月2,400）
#
# 画像:
# - /assets/ego-lite-official-top.webp（2026-12-03 に ego-browser で公式日本語トップ https://lite.ego.app/ja を撮影）
# - /assets/ego-lite-download.webp（2026-12-03 に ego-browser で公式日本語ダウンロードページ https://lite.ego.app/ja/download を撮影）
# - /assets/ego-lite-changelog.webp（2026-12-03 に ego-browser で公式日本語変更履歴 https://lite.ego.app/ja/changelog を撮影）
# - /assets/ego-lite-agent-demo.webp（2026-12-05 に ego で AI が ai-navigator.dev を操作する様子を録画。約9秒・1秒4コマ・800×433）
# - /assets/ego-lite-agent-control.webp（2026-12-05 に AI 操作中の重ね表示を撮影。レポートの中身・URL・ブックマークはぼかし、Space 名は置き換え）
# - /assets/ai-browser-tools-spaces.webp（2026-12-11 に友也さんの ego を録画した動く webp。960幅・約3MB。はじめ約4秒が Alt+S の Space 一覧（AI の Space に「Running」。人のほかの Space はぼかし）、続けて左＝人が Wikipedia を操作する Space、右＝同じ時刻に裏で AI が AI Navigator の記事を読み進める Space（後半は1.5倍速））。12-05 撮影の /assets/ego-lite-spaces.webp から差し替え
slug: claude-code-browser-ego-lite
title: Claude Codeのブラウザ操作はego liteで｜画面を奪われずログインも引き継ぐ手順
description: Claude Codeのブラウザ操作で画面を奪われたりログインで止まったりする悩みを、無料のAIブラウザego liteで解決する手順を解説。Claude in Chrome等との違い、Windows導入の罠、実務での手応えと画面録画に向かない弱点をまとめます。
eyebrow: AI実録
answer: Claude Codeにブラウザ操作を任せても作業画面を奪われたくないなら、無料のAIブラウザ「ego lite（ego-browser）」が有力です。AIは専用のSpaceの裏側で動くため画面に出てこず、AIの作業中も人は同じブラウザで別の作業を続けられます。ログインや人間確認はhandOffで人に渡し、逆に人が開いたタブも題名の目印から引き継いで閉じずに返せます。一方、操作中は青い縁や操作バーが重なるため画面録画には向かず、「画面に映さない裏作業」に使うのが適しています。
published: 2026-12-05
checked: 2026-12-11
pr: false
image: /assets/claude-code-browser-ego-lite-ogp.webp
sources:
  - title: ego(lite) 公式トップページ（日本語）
    url: https://lite.ego.app/ja
  - title: Download ego(lite) | ego(lite) 公式ダウンロード・FAQ
    url: https://lite.ego.app/download
  - title: Changelog | ego(lite) 公式変更履歴
    url: https://lite.ego.app/changelog
  - title: How to use ego(lite) with Claude Code | ego(lite) Docs
    url: https://lite.ego.app/document/en/docs/claude-code
  - title: Space | ego(lite) Docs
    url: https://lite.ego.app/document/en/docs/space
  - title: Privacy Policy | ego(lite)（CITRO LABS PTE. LIMITED）
    url: https://lite.ego.app/privacy
  - title: Chrome で Claude Code を使用する | Claude Code 公式ドキュメント
    url: https://code.claude.com/docs/ja/chrome
  - title: デスクトップアプリ（Browser ペイン） | Claude Code 公式ドキュメント
    url: https://code.claude.com/docs/ja/desktop
  - title: MCP サーバーに接続する（Playwright MCP） | Claude Code 公式ドキュメント
    url: https://code.claude.com/docs/ja/mcp-quickstart
  - title: microsoft/playwright-mcp | GitHub
    url: https://github.com/microsoft/playwright-mcp
---

[Claude Code](https://code.claude.com/docs/ja/overview)にブラウザ操作を任せると、作業画面を奪われる点と、ログインや人間確認で止まる点の2つが壁になります。

私は2026年12月1日にWindowsへAI向けブラウザの**[ego lite](https://lite.ego.app/ja)**（CLI名`ego-browser`）を入れ、仕事の管理画面や各種サービスで試しました。2026年12月3日時点の公式情報と`ego-browser skill`（ガイドv2.2.1）で確かめた仕様、実際に使えた作業と事前情報とのズレ、合わない使い方をまとめます。

## ego liteとは？Claude Codeのブラウザ操作で選ばれる理由

ego liteはCITRO LABS PTE. LIMITEDが提供するChromiumベースの**AIブラウザ**です（手元の2026年12月3日時点は`0.6.4.28`、Chromium `158.0.8127.89`、Node `v26.13.0`）。通常のブラウザ機能に加え、AI専用の**Space**と接続CLI**ego-browser**を内蔵しています。

![ego(lite)の公式日本語トップページ。ログインが必要なサイトも含めた自動操作と、Windows（beta）版のダウンロードボタンが表示されている](/assets/ego-lite-official-top.webp)

| 項目 | 公式仕様（2026年12月3日確認） |
|---|---|
| 料金・登録 | 無料。アカウント登録・サインイン不要 |
| 対応OS | macOS（Intel / Apple Silicon）、Windows（ベータ版）。Linuxは時期未定 |
| 対応エージェント | Claude Code・Codex・Cursor・Gemini CLI・OpenCode等（シェル実行できるエージェント全般） |
| データ移行 | Chrome・Edge・Brave・Vivaldi・Firefox・Safari（macOS）等からコピー移行可 |
| 接続方式 | オンボーディング時に`~/.claude/skills/`等へ`ego-browser`スキルを自動配置 |

人の作業とAIの作業をSpace単位に分けるため、ブラウザ操作をAIに任せても作業中のウィンドウが前面に飛び出しません。

![ego liteでAIがこのサイト（ai-navigator.dev）を操作している様子の動画。AIがトップページを下へスクロールして戻り、メニューの「記事」を押して記事の一覧を開く。画面の周りは青い光の縁で囲まれ、下中央に「Agent is in control／Take over／Stop」の操作バー、AIカーソルの横に「記事の一覧を開く」などの吹き出しが出ている（2026年12月5日撮影・約9秒。1秒4コマに間引いています）](/assets/ego-lite-agent-demo.webp)

## Claude in Chrome・内蔵ブラウザ・Playwright MCPとの違い

`claude code ブラウザ操作`で上位に出る公式の3手法と、普段私が併用している**agent-browser**、**ego lite**を公式情報（2026年12月3日確認）と実測で比べます。

| 道具 | ログイン引き継ぎ | 作業画面への割り込み | 主な前提・特徴 |
|---|---|---|---|
| ego lite | Chrome等からコピー可（未移行は初回ログイン後Space間で保持） | 裏のSpaceで動き前面に出ない | 無料・登録不要。他エージェント共用可。Windowsはベータ版 |
| Claude in Chrome | 普段のChrome / Edgeのログインを共有 | 見えるChrome上で実行 | Anthropic直契約有料プラン＋`/login`必須。APIキー・WSL非対応 |
| Desktop内蔵ブラウザ | 引き継がない（空プロファイル。中でサインイン可） | アプリ内ペイン | Desktopアプリ限定。開発確認向きでCLI非対応 |
| Playwright MCP | 既定は保存する専用のプロファイル（隔離モード・拡張機能で既存のブラウザにつなぐ方法も選べる） | `--headless`で非表示可 | Node.js必須。クロスブラウザ向き。MCP定義がコンテキスト消費 |
| agent-browser | 引き継がない（専用プロファイル運用） | 前面に出ない | 無料CLIで高速。ボット確認が厳しいサイトで止まりやすい |

ログイン済みの管理画面を触らせたいのに、Claude in Chromeは普段の画面と競合し、内蔵ブラウザやPlaywright MCPは未ログインから始まります。ego liteはこの間を埋める道具です。

ego lite以外の道具（agent-browser・cua-driver・Claude in Chrome）をどんな作業で使い分けるかは、[AIのブラウザ操作ツール比較｜ログイン・画面・ロボット対策で選ぶ使い分け](https://ai-navigator.dev/articles/ai-browser-tools)にまとめました。

### agent-browserとの速度比較（各1回の計測）

2026年12月1日にWindowsで`example.com`を開き、読み取りからリンク移動までを**各1回ずつ**測りました。

| 操作 | ego lite（1回） | agent-browser（1回） |
|---|---|---|
| 起動＋開く | 0.7秒（Space 0.3秒＋goto 0.4秒） | 1.5秒 |
| 読み取り | 0.08秒 | 0.08秒 |
| 押して移動を待つ | 0.7秒 | 0.5秒 |
| 前面に出るか | 出ない | 出ない |

速さはほぼ同等で、違いはログインの扱いと人への受け渡し機能にあります。

## 実務で使って良かった点と、投稿と体験がずれた点

SNSの紹介投稿では「既存のログインを再利用」と語られますが、Windowsで複数サービスを試すと、通った点と事前情報からずれた点の両方がありました。

### AIが裏で操作している間も、自分は同じブラウザで別の作業を続けられる

使ってみて一番良かったのは、**AIが裏のSpaceで操作している間に、自分が同じego liteで別の画面を操作しても、まったく問題が起きなかったこと**です。2026年12月5日、AIに仕事のLooker Studioレポートの手直しを任せている間も、私はブラウザで自分の作業を続けていました。AIの作業は止まらず、私の操作が横取りされることもありませんでした。

これまでのブラウザ操作の道具では、AIが動いている間は画面やマウスを譲って、終わるのを待つことが多くありました。ego liteではAIの作業と人の作業がSpaceで分かれているので、「任せたら待つ」が「任せながら自分も進める」に変わります。

ただし、AIが作業中のSpaceそのものを開いてページを触ると、操作が人に移り、AIは`Control of this task space is with the user`で止まります（2026年12月5日確認）。AIの様子を見たい時は画面を表示するだけにして、自分の作業は別のSpaceやタブで進めます。

### 作業画面に出てこず、Looker Studio・GA4の設定を任せられた

もう1つ助かったのは**操作中に一度も画面の前へ出てこない点**です。Googleアカウントのログイン状態は移行後に引き継がれており、2026年12月2日〜3日に仕事の管理画面を再ログインなしで操作できました。

- **仕事のLooker Studioレポート**: テキスト書き換え、ページ複製・改名、グラフ追加、積み上げ棒から横並びへの切替、折れ線の対数目盛やフィルタ設定まで裏側で実行できた
- **GA4の設定**: ファネルデータ探索や経路データ探索を開き、ステップ条件・パラメータ・時間の制約・期間・内訳ディメンションを設定できた

### 投稿とのズレ：引き継がれないログインは初回に人が通す

一方で、すべてのログインが自動で引き継がれたわけではありません（2026年12月1日〜3日確認）。

| サービス | 移行直後 | 対処と結果 |
|---|---|---|
| Google（Looker Studio・GA4） | 引き継がれていた | 再ログインなしで編集・設定できた |
| claude.ai | 未ログイン（ログイン画面へ転送） | `handOff()`で人がログイン後、`takeOverTaskSpace`で引き取ると人間確認なしで移動できた |
| Microsoft 365 | 未ログイン（サインイン画面へ転送） | 人がログインした後は、新しく作った別Spaceでも状態が残り回答取得まで通った |

「Chrome移行で全部ログイン済みになる」と当てにせず、**初回は人がログインする前提で手順を組む**方が確実です。

ログインや人間確認に当たったら、AIが`task.handOff()`で止まり、人がego liteの窓でそのSpaceを開いて通したあと、`takeOverTaskSpace(spaceId)`で引き取らせます。11月30日にagent-browserで`claude.ai`のCloudflare確認を通せなかった場面も、12月1日にこの型で越えられました（ログイン中に確認が出たかは未確認）。一度入れば**新しいSpaceをまたいでもログイン状態が残ります**。

![ego liteで人とAIが別々のSpaceを同時に使う様子（動画）。はじめにAlt+SでSpace一覧を開くと、AIが操作中のSpaceに「Running」の印が付いている。続いて左は人がWikipediaを操作しているSpace、右は同じ時刻に裏でAIがAI Navigatorの記事を読み進めているSpace（2026年12月11日録画。人のほかのSpaceはぼかし、後半は1.5倍速）](/assets/ai-browser-tools-spaces.webp)

なお、`takeOverTaskSpace`直後に`task.userPage()`が`undefined`を返すことがあるため、その場合は`task.tabs()`から`openedBy: "agent"`のタブを選んで`adopt()`します。

## 人が開いたタブをAIに引き継いで操作させ、閉じずに返す手順

さきほどの`handOff()`とは逆に、「自分がログインして途中まで進めた画面を、そのままAIに引き継いで続きをやらせたい」場面もあります。ただ、人がいま見ているSpaceはAPIでもブラウザの窓の題名でも1つに決まりません（実測でも同じ題名のSpaceが2つ並び、判別できませんでした）。

### 1. ブックマークレットで目印を付けて引き取る

解決策は、人が渡したいタブの題名に一時的な目印を付け、AI側のスクリプトが一覧から探して引き取るやり方です。

1. 人が渡したいタブでブックマークレットを押し、タブの題名に決まった目印を付ける
2. AI側が`listTaskSpaces()`の`recentTabTitles`から目印付きのSpaceを探し、`claimTaskSpace`で引き取る
3. 引き取ったタブの目印を外して続きの操作を進める

この流れは2026年12月3日に`example.com`で通し確認でき、CSPが設定されたSNSのページでも題名に目印を付けられました。

### 2. 引き取りと再開でつまずきやすい2点

1つ目は**引き取り直後のタブ選び**です。`claimTaskSpace`の直後に「activeのタブ」を`adopt()`したところ、人が開いていた別のタブ（パスワード管理のサインイン画面）を掴んで`goto`で上書きしてしまう失敗がありました。引き取った後は`openedBy: "agent"`のタブを選んで操作します。

2つ目は**途中で人が操作を取り戻した時の再開**です。2026年12月5日の確認では、AIの操作中に人が窓側で操作を取ると`Control of this task space is with the user`で止まりました。この後で再開しようとしても、そのSpaceが一覧から消えていて引き取れないことがあり、別の新しいSpaceで続けました。再開用のスクリプトには「対象のSpaceが無ければ新しいSpaceを作る」分岐を持たせます。

### 3. 作業後はタブを閉じずに返す

AIの作業が終わったら、`finish({ keep: [page] })`を呼んで人のタブを閉じずに返します。2026年12月3日には、実際の仕事の表を開いたタブで「引き取り→返却」まで通しで動きました。なお、人が引き取らせたSpaceを後から`finish`しようとした際、すでに人の側へ戻っていて`task has ended`で止まることがあります。この表示で止まった場合は再試行しません。

## Windowsでego liteを入れてClaude Codeから動かす手順

導入は数分ですが、Windowsには**2つの落とし穴**があります。公式の`install-windows.md`とガイドv2.2.1に沿って整理します。

### 1. インストールとデータ移行

[公式ダウンロードページ](https://lite.ego.app/ja/download)からWindows（beta）版を入れます（macOSはDMG）。SmartScreenが出たら「詳細情報」→実行を選びます。

![ego(lite)の公式日本語ダウンロードページ。macOS版とWindows（beta）版のダウンロードボタンが並んでいる](/assets/ego-lite-download.webp)

オンボーディングでChrome等からの移行を選べます。コピー形式のため**元のChromeは変わらず**、移行後の自動同期もされません。完了するとPATH登録と`~/.claude/skills/ego-browser/`への配置が自動で終わります。

### 2. 【落とし穴1】導入直後のシェルでコマンドが見つからない

追加されたPATHは新しいプロセスにしか届きません。ターミナルやClaude Codeを開き直すか、PowerShellで次を実行して読み直します（実体は`%USERPROFILE%\.local\share\ego\active_version_dir\ego-browser.exe`）。

```powershell
$env:Path = [Environment]::GetEnvironmentVariable('Path','User') + ';' + $env:Path
ego-browser --version
```

2026年12月3日の実行では`ego-browser 0.6.4.28`と返りました。`ego-browser skill`の末尾に`[ego-browser:skill] end of guide`が出れば準備完了です。

### 3. Claude Codeから`/ego-browser`を呼ぶ

Claude Code（CLI、またはデスクトップ版の**Code**タブ。Coworkタブには出ません）で、まず中立ページを開く確認から始めます。

```text
/ego-browser https://example.com を開いて、タイトルとリンク先を教えて
```

公式ガイドはBypass permissionsを例示していますが必須ではなく、個別承認や許可ルールでも動かせます。

### 4. 【落とし穴2】PowerShellで`-e`に複数行を渡さない

Windows PowerShell 5.1は引数から`"`を削るため、`-e`へ複数行や二重引用符入りのコードを渡すと壊れます。公式ガイドどおり**UTF-8の`.mjs`を書いて`await import()`で実行**し、続きや終了（`await task.finish({ keep: [] })`）も1回ごとに別ファイルにします。

```javascript
// round-01.mjs
const task = await taskSpace("check example");
const page = task.page("p1");
await page.goto("https://example.com");
console.log(await page.snapshot());
```

```powershell
ego-browser nodejs -e "await import('file:///C:/Users/<名>/ego/round-01.mjs')"
```

2026年12月3日に実行すると、要素参照（`ref=1`、`loc=href:...`）付きのsnapshotが返りました。

## ログイン済みブラウザを任せる前のプライバシーと安全設定

仕事用アカウントを触らせる前に、公式ドキュメント（2026年12月3日確認）から3点を押さえます。

1. **利用状況の送信をオフにする**: `Settings → Profile → Citro Labs services`の「Help improve ego(lite)’s features and performance」がオンだと、閲覧URLに加え**タスク内容・実行記録・関連ページ内容**が送信されます（プライバシーポリシー）。オフにすれば通常操作でCitro Labs側へページ内容は送られません。
2. **ページ内容は接続先AIへ渡る**: パスワードやCookieはローカルに留まり外部AIから直接読めません（0.6.4.22以降はNode CDPのCookie読み取りも既定ブロック）。ただし読み取った文字や画像はClaude Code等のモデルへ送られます。
3. **Spaceは権限の境界ではない**: Spaceはタブの区切りでアカウント分離ではありません（Spaceドキュメント）。操作前に表示中のアカウントを確認し、パスワードや認証コードはチャットへ貼らない運用にします。

## ego liteが合わない使い方：画面録画には向かない

2026年12月1日・3日の検証では、**操作画面の録画には向かない**ことも分かりました。ウィンドウ録画（openscreen）でSpaceを撮ると次が映り込みます。

- 青い光の縁と点々の白い霞がかかり、画面が白っぽくぼける
- 下部中央に「`<Space名>` Agent is in control / Take over / Stop」の操作バーが出て入力欄に重なる
- AIカーソルと操作ラベルの吹き出しが映り、最後のラベルが残る
- ブックマークバー・拡張アイコン・URL欄・パスワード管理拡張の吹き出しも映り、1920×1032で16:9にならない

![ego liteでAIが仕事のLooker Studioレポートを操作している画面。周りに青い光の縁と白い点々の霞がかかり、下中央に「Agent is in control／Take over／Stop」の操作バー、メニューの上にAIカーソルと「open page menu」の吹き出しが出ている（2026年12月5日撮影。レポートの中身・URL・ブックマークはぼかし、Space名は置き換え）](/assets/ego-lite-agent-control.webp)

ブラウザ内部のCDP録画も、`Page.captureScreenshot`連写は4.3fps、`Page.startScreencast`は`Page.screencastFrameAck`の`sessionId`が拒否されて3コマで止まりました。重ね表示を消す設定も`help()`にありません。

![ego(lite)の公式日本語変更履歴（2026年12月2日更新、バージョン0.6.4.28）。Spaceメニューやエージェント操作UIの改善が継続的に入っている](/assets/ego-lite-changelog.webp)

2026年12月3日時点の公式変更履歴（0.6.4.28）でも重ね表示を消す変更はなく、「AIが操作中」を見せる方向に作り込まれています。**画面録画はagent-browser等に任せ、ego liteは画面に映さない裏側の設定・調査に使う**のが現実的です。

## よくある質問

### ego liteは無料ですか？アカウント登録は必要ですか？

2026年12月3日時点の公式ダウンロードFAQによると、無料でアカウント登録・サインインとも不要です（Claude Code側の契約は別途）。プライバシーポリシーには将来有料機能を導入した場合の記載もあります。

### WindowsとMacのどちらに対応していますか？

macOS（Intel / Apple Silicon）とWindows（beta表記）に対応しています。Linux版はロードマップ上で時期未定です。

### Chromeから移行すると元のChromeに影響はありますか？

コピー移行のため元のChromeのデータやログインはそのまま残ります。移行後に増えたログインや拡張機能は自動同期されません。

### 移行したのに未ログインのサイトがある時はどうしますか？

初回だけ`handOff()`で操作を受け取ってログインしてください（私の環境ではGoogleは引き継がれ、claude.aiとMicrosoft 365は未引き継ぎでした）。一度入れば別Spaceでもログイン状態が残ります。

### 自分が途中まで進めたタブをそのままAIに引き継げますか？

タブの題名に目印を付けて`listTaskSpaces()`から探し、`claimTaskSpace`で引き取って操作したあと`finish({ keep: [page] })`で閉じずに返せます。

### AIの操作画面をきれいな動画で録画できますか？

2026年12月3日時点では向きません。操作中は青い縁・白い霞・操作バー・AIカーソルが重なり、消す設定もCDP経由の動画取得手段も確認できませんでした。動画撮影は`agent-browser`等と使い分けます。

## まとめ

- **裏で動く**: 専用Spaceのため作業画面に出てこず、AIの作業中も人は同じブラウザで別の作業を続けられる。無料・登録不要で始められる
- **初回ログイン前提で組む**: Googleは引き継がれたがclaude.ai・Microsoft 365は未引き継ぎ。`handOff()`でログインすればSpaceをまたいで残る
- **開いているタブも引き継げる**: 題名の目印から`claimTaskSpace`で引き取り、`openedBy: "agent"`を選んで操作後に`finish({ keep: [page] })`で閉じずに返す
- **Windowsの2つの罠を避ける**: 導入直後はPATHを読み直し、PowerShellでは`-e`に複数行を渡さず`.mjs`ファイルで実行する
- **画面に映さない操作に絞る**: 青い縁や操作バーが映るため画面録画には使わず、Looker StudioやGA4の設定など裏作業に使う

まずは無料のego liteを入れてプライバシー設定を確認し、Claude Codeから`/ego-browser`で`example.com`を開く小さな確認から試してみてください。Claude CodeやAIブラウザを業務へ取り入れる手順は、今後まとめるAI独学ロードマップの記事でも整理していきます。ひとりで環境構築や実務への組み込みを進めるのが不安な方は、AIスクールの無料相談なども活用しながら、自分の業務に合う進め方を確かめてみてください。

## 次に読む

- [AIのブラウザ操作ツール比較｜ログイン・画面・ロボット対策で選ぶ使い分け](https://ai-navigator.dev/articles/ai-browser-tools)
- [Google Antigravityの使い方｜日本語化・料金・非エンジニアの実務例](https://ai-navigator.dev/articles/antigravity-usage)
- [freee MCPの使い方｜Claude Codeからfreee会計を操作する手順と注意点](https://ai-navigator.dev/articles/freee-mcp-claude-code)

---
# タイトル案:
# 1. AIのブラウザ操作ツール比較｜ログイン・画面・ロボット対策で選ぶ使い分け（採用）
# 2. AIにブラウザ操作をさせる道具の選び方｜4ツールの使い分けと比較表
# 3. AIのブラウザ操作はどれを使う？ego lite・agent-browserほか4つの比較
#
# 読者の悩み1文:
# AI にブラウザを操作させたいが、Claude in Chrome・agent-browser・ego lite などの道具が多く、どれを選べばいいか分からない（画面を取られる・ログインで止まる・ロボット対策で弾かれる）。
#
# 狙う語:
# 主: ai ブラウザ操作（月210・増加） / 関連: claude in chrome、agent browser、playwright mcp、computer use、gemini ブラウザ操作、ai エージェント ブラウザ操作、ブラウザ 自動化
# 兄弟記事 claude-code-browser-ego-lite は「claude code ブラウザ操作」側。この記事は題と一番上の見出しを「AI」「ブラウザ操作」に寄せた。
#
# 画像:
# - /assets/ai-browser-tools-choose.webp（自作の図。3つの問いで道具を選ぶ流れ。2026-12-11 作成）
# - /assets/ego-lite-spaces.webp（兄弟記事の画像を1枚だけ再掲）
slug: ai-browser-tools
title: AIのブラウザ操作ツール比較｜ログイン・画面・ロボット対策で選ぶ使い分け
description: AIにブラウザ操作をさせる道具をego lite・agent-browser・cua-driver・Claude in Chromeの4つで比較。ログインを使うか、画面を取られてよいか、ブラウザの外も触るかで選ぶ目安と、止まった場面をまとめます。
eyebrow: AI実録
answer: AIにブラウザ操作をさせる道具は、「自分のログインを使うか」「作業中の画面を取られてよいか」「ブラウザの外のアプリも触るか」の3つで選ぶと迷いにくくなります。私の運用では、自分のアカウントでいつものサイトを触る作業はego lite、ログインの要らない決まった手順のくり返しはagent-browser、ブラウザの外のアプリはcua-driverに分けています。この3つとは別に、普段のChromeを見ながら任せるClaude in Chromeや、クラウドで動くGeminiのTaskもあります。どの道具もログイン・人間確認・ブラウザの許可の確認では止まるので、そこは人が押す前提で組みます。
published: 2026-12-11
image: /assets/ai-browser-tools-ogp.webp
checked: 2026-12-11
pr: false
sources:
  - title: ego(lite) 公式トップページ（日本語）
    url: https://lite.ego.app/ja
  - title: Download ego(lite) | ego(lite) 公式ダウンロード・FAQ
    url: https://lite.ego.app/download
  - title: vercel-labs/agent-browser | GitHub
    url: https://github.com/vercel-labs/agent-browser
  - title: trycua/cua（Cua Driver） | GitHub
    url: https://github.com/trycua/cua
  - title: Platform support | Cua Driver 公式ドキュメント
    url: https://cua.ai/docs/cua-driver/concepts/platform-support
  - title: Claude in Chrome の使い方 | Claude ヘルプセンター
    url: https://support.claude.com/ja/articles/12012173-claude-in-chrome-%E3%81%AE%E4%BD%BF%E3%81%84%E6%96%B9
  - title: Chrome で Claude Code を使用する | Claude Code 公式ドキュメント
    url: https://code.claude.com/docs/ja/chrome
  - title: Gemini アプリでタスクとワークフローを管理する | Gemini アプリ ヘルプ
    url: https://support.google.com/gemini/answer/17094507?hl=ja
  - title: microsoft/playwright-mcp | GitHub
    url: https://github.com/microsoft/playwright-mcp
---

AIにブラウザ操作を任せる道具は、[Claude in Chrome](https://claude.com/claude-in-chrome)、[agent-browser](https://agent-browser.dev/)、[ego lite](https://lite.ego.app/ja)、[Playwright MCP](https://github.com/microsoft/playwright-mcp)、Computer Use（AIが画面を見てパソコンを操作する技術）を使う道具と複数あり、名前だけでは違いが分かりません。実際に使うと「作業中の画面を取られる」「ログインで止まる」「ロボット対策で弾かれる」の3つの壁にぶつかります。

私はこのサイト（AI Navigator）の運営をAIに手伝わせる中で、**ego lite・agent-browser・[cua-driver](https://cua.ai/docs/cua-driver)・Claude in Chrome**の4つを使ったり試したりしてきました。2026年12月11日には、実際に止まった場面をきっかけに使い分けを決め直しています。この記事では、2026年12月11日に確認した公式情報と、その時々の記録をもとに4つを比べ、それぞれの特徴と迷った時の選び方のポイントをまとめます。

## 結論：AIのブラウザ操作は「3つの問い」で道具を選ぶ

AIにブラウザを操作させる道具の違いは、性能の上下よりも「どのブラウザを、誰のログインで、どの画面で動かすか」にあります。どれも「AIが画面を読み、クリックや入力を実行する」という仕組みは似ていますが、作業の内容によって向き不向きがはっきり分かれます。迷ったら以下の3つを順に問います。

1. **自分のログインを使うか**：自分のアカウントで社内システムの管理画面やSNSを触るなら、ログイン状態をそのまま使える道具が必要です
2. **作業中の画面を取られてよいか**：AIの作業中も自分が別の作業を続けるなら、裏で動く道具が必要です
3. **ブラウザの外も触るか**：Excelや設定画面などデスクトップのアプリまで触るなら、ブラウザ専用の道具では届きません

![AIにブラウザ操作をさせる道具を3つの問いで選ぶ流れ。APIで済むならブラウザを使わない。自分のログインが要るならego lite、ログイン不要の決まった手順のくり返しならagent-browser、ブラウザの外のアプリならcua-driver（2026年12月11日に決めた使い分け）](/assets/ai-browser-tools-choose.webp)

この3つで、私の運用は次のように分けています（2026年12月11日に決めた使い分け）。

| 場面 | 使う道具 |
|---|---|
| 自分のアカウントでいつものサイトを触る（Gemini、SEOツール、note、GA4の画面など） | **ego lite**（基本はこれ） |
| ログインの要らない決まった手順のくり返し（公開ページの見え方の確認、たくさんのページを順に開いて撮る など） | **agent-browser** |
| ブラウザの外のアプリ（Excel、Windowsの設定、デスクトップのアプリ） | **cua-driver** |

あわせて、AIがego lite以外の道具を使う時は、先に私に伝えてから使う決まりにしています。SNSの予約投稿やGA4・Search Consoleの数字のように**APIで済む作業は、そもそもブラウザを使わせません**。

## AIのブラウザ操作ツール4つの比較表

4つの道具を「操作する物」「ログイン」「画面を取るか」「速さの手応え」「止まりやすい所」で並べます。速さは今回計測していないため、私の手応えとして書きます。表の下に、私の環境で起きたことと公式の説明を分けて補足します。

| 道具 | 操作する物 | ログイン | 画面を取るか | 速さの手応え | 止まりやすい所 |
|---|---|---|---|---|---|
| ego lite | AI用のブラウザ | 移したログインを使う | 取らない | agent-browserと差なし | 許可の確認 |
| agent-browser | テスト用のChrome | 既定は引き継がない | 取らない | 速い | ロボット対策 |
| cua-driver | アプリとブラウザ | 普段のまま | 取った（1回） | 相当速い | 画面の取り合い |
| Claude in Chrome | 普段のChrome | 普段のまま | 見える窓で動く | 記録なし | ログイン・CAPTCHA |

- **ego lite**：Chromiumベースの、AIエージェント向けのブラウザです。Chromeから移したログインを使え、引き継がれないサイトは初回に人が入ります。AIは裏の専用Spaceで動くため、作業中の画面に出てきません。私の環境では、ブラウザが出す許可の確認で止まったことがあります
- **agent-browser**：テスト用のChrome（Chrome for Testing）をコマンドで操作します。既定では普段のログインを引き継ぎませんが、専用のプロファイルに人が一度ログインすれば使い回せます（起動中のChromeにつなぐ設定もあります）。画面を出さずに動かせます。InstagramとThreadsは、ロボット対策に弾かれてログインできませんでした
- **cua-driver**：デスクトップのアプリと普段のブラウザを、外から操作します。公式は、対応するアプリとOSなら裏で動けると説明していますが、私の環境の1回では、文字を打つたびにChromeが前に出ました
- **Claude in Chrome**：普段のChromeに入れる拡張機能で、普段のログインを共有します。見えるChromeのウィンドウで動き、ログインページやCAPTCHAでは一時停止します（公式）。私の環境では、新しいタブがClaudeのタブグループから外れて操作できないことがありました

ego liteとagent-browserの速さは、前の記事で同じページを1回ずつ測った範囲では大きな差がありませんでした（[Claude Codeのブラウザ操作はego liteで](https://ai-navigator.dev/articles/claude-code-browser-ego-lite)）。違いが出るのは速さよりも、ログインの扱いと画面の取り方です。

料金・対応OS・入れ方は次のとおりです（2026年12月11日に各公式で確認）。

| 道具 | 提供元 | 料金 | 対応OS |
|---|---|---|---|
| ego lite | Citro Labs | 無料・登録不要 | macOS、Windows（ベータ版） |
| agent-browser | Vercel Labs | 無料（オープンソース） | macOS、Linux、Windows |
| cua-driver | Cua（trycua） | 無料（オープンソース） | macOS、Windows、Linux |
| Claude in Chrome | Anthropic | 有料プラン | Chromeが動くPC（拡張機能） |

- **ego lite**：[公式サイト](https://lite.ego.app/download)からダウンロードしてインストールします。[Claude Code](https://code.claude.com/docs/ja/overview)などのエージェントにスキルが自動で入ります。Linux版は時期未定です
- **agent-browser**：Apache-2.0のオープンソースです。[公式の手順](https://agent-browser.dev/installation)では、`npm install -g agent-browser` のあと `agent-browser install` で入れます。Windowsはx64版です
- **cua-driver**：MITのオープンソースです。Windowsは[公式のPowerShellの1行](https://github.com/trycua/cua#cua-driver)でインストールします。別製品のCua Spacesには有料プランがあります
- **Claude in Chrome**：Pro・Max・Ultra・Team・Enterpriseのいずれかが必要で、[Chromeウェブストア](https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn)から拡張機能を入れます。Claude Codeから使う場合は、Microsoft Edgeでも動作します

ego lite・agent-browser・cua-driverは、操作の内容を判断するAI（LLM）を別につないで使うため、AIモデル側の利用料金や契約が道具とは別にかかります。コストは両方を合わせて見ます。Claude in Chromeは、Claudeの有料プランの中で使います。

### クラウドで動く選択肢：GeminiのTaskのリモート ブラウザ

ここまでの4つは、手元のPCでブラウザを動かす道具です。これとは別に、AIのサービス側のクラウドでブラウザを動かす方法もあります。

GoogleのGeminiアプリの[Task（タスク）](https://support.google.com/gemini/answer/17094507?hl=ja)は、Geminiに仕事を割り当てると、パソコンのChromeにつなぐ方法と、**クラウドの別のリモート ブラウザ**を使う方法でウェブサイトを操作します。公式ヘルプ（2026年12月11日確認）によると、リモート ブラウザならデバイスを閉じても処理が続き、ログインが必要なステップではユーザーが引き継ぐまで一時停止します。

使える条件は、18歳以上で、個人のGoogleアカウントでログインしていること、Geminiの履歴がオンになっていることです。仕事用・学校用のGoogleアカウントでは、現時点では使えません。リモート ブラウザはログイン情報を含むCookieなどを次回用に保存するため、設定から削除することも可能です。

自分のPCや画面を使わずに任せたい時の選択肢ですが、会社の業務で使うなら、個人のアカウントに限られる点を先に確かめてください。

### 表の外の選択肢：Playwright MCP

検索でよく名前が挙がる**Playwright MCP**は、プログラムからブラウザを操作するMicrosoftのライブラリ[Playwright](https://playwright.dev/)を、MCP経由でAIにつなぐ道具です。公式のREADME（2026年12月11日確認）によると、Node.js 20以上が必要で、ページをスクリーンショットではなくアクセシビリティツリー（ページの構造をテキストにしたもの）で読み取ります。

ログインの扱いは3つから選べます。既定はログイン情報を保存する専用のプロファイルで、テスト用に毎回まっさらにする隔離モードや、拡張機能を入れて今動いているChromeやEdgeにつなぐ方法もあります。またREADMEは、コーディングエージェントで使うなら、ツールの定義でコンテキストを消費しにくい「Playwright CLI＋スキル」の方を勧めています。

私の運用ではPlaywright MCPを使っていないため、この記事の比較表には入れていません。開発やテストのワークフローにブラウザ操作を組み込みたい場合の候補です。

## 道具ごとの向き・不向き（実際に使った場面）

### ego lite：自分のログインでいつものサイトを触る作業

ego liteは、AIエージェントのために作られたChromiumベースのブラウザです。公式サイトでは「エージェントは設定なしで接続し、最初からログイン状態で、専用の Space で作業します。操作を奪うことはなく」と説明しています。Chromeからブックマーク・パスワード・Cookieをコピーして移せるため、既存のログインを使って、自分のアカウントで触るサイトをAIに任せやすい道具です。人の作業とAIの作業をSpaceという単位で分ける仕組みで、AIが使っているSpaceは一覧から確かめられます。

使っていて一番よかったのは、**AIが裏の別のSpaceでブラウザを操作している間も、私は別のブラウザを普通に使えたこと**です（2026年12月5日）。従来のように、AIに任せている間は画面やマウスを譲って待つ、という時間がありません。

![ego liteの画面を2026年12月11日に録画したもの。はじめにAlt+SのSpace一覧で、AIのSpaceに「Running」と出ている所。続けて、左は人がWikipediaを操作しているSpace、右は同じ時刻に裏でAIがAI Navigatorの記事を読み進めているSpace（後半は1.5倍速。人のほかのSpaceはぼかしています）](/assets/ai-browser-tools-spaces.webp)

一方で、止まる場面もあります。2026年12月11日、私の指示でこのサイトの運営を手伝うAIにGeminiの新しい機能を試させた時、ego liteで開いたGeminiのページに**クリップボードの許可の確認**が出て、AIの作業はそこで止まりました。

また、ego liteはAIの操作中に青い縁や操作バーが画面に重なるため、操作画面の録画には向きません。導入の手順・ログインの受け渡し・録画に向かない理由は、[前の記事](https://ai-navigator.dev/articles/claude-code-browser-ego-lite)に詳しくまとめています。

### agent-browser：ログインの要らない決まった手順のくり返し

agent-browserは、Vercel Labsが公開しているオープンソースのブラウザ自動化CLIです。公式のREADMEによると、Rustで作られたプログラムで、`snapshot`でページを読むと要素ごとに`@e1`のような番号が付き、AIはその番号を指定して押す・入力する、をコマンド1回ずつくり返します。既定ではテスト用のChrome（Chrome for Testing）を使い、セッションごとに別のブラウザが立ち上がります。

```bash
agent-browser open example.com
agent-browser snapshot -i
agent-browser click @e1
```

私の運用では、公開した記事の見え方の確認（ページの移動とスクリーンショット）や、たくさんのページを順に開いてスクリーンショットを撮る作業に向いています。速く、画面を出さずに動かせるので、決まった手順をくり返す作業ほど便利です。2026年11月29日には、AI専用のプロファイルを用意して私が一度noteへログインしておき、noteへの記事の投稿（見出し画像・ハッシュタグまで）をagent-browserで回しました。

弱いのは**ロボット対策**です。2026年12月1日、InstagramとThreadsは、agent-browserでも、普段使っている開発ツール（Orca）の内蔵ブラウザでも、ロボット対策に弾かれてログインできませんでした。11月30日には、agent-browserでclaude.aiを開いた時の人間確認も通せませんでした。自分のアカウントで触る作業は、12月5日からego liteに寄せています。

### cua-driver：ブラウザの外のアプリだけに使う

cua-driverは、GitHubのtrycuaが公開しているオープンソースの道具（Cua Driver）です。公式のREADMEでは、macOS・Windows・Linuxのデスクトップのアプリとブラウザを、AIエージェントが調べて操作するための道具と説明しています。対応するアプリとOSなら、ポインタを動かさず、フォーカスも取らずに裏で動ける（background delivery）とされ、公式の対応表では、WindowsのChromeとEdgeについて、文字の入力や裏からのクリックなどが確認済みの操作として並んでいます。ただし同じ対応表には、Windowsでは裏で動くChromiumの一部の操作や、管理者の権限で動くアプリへの操作は、受け付けられないか確認されていない、という注記もあります。

ただ、私の環境での1回は違いました。2026年12月11日、さきほどのGeminiの試しでego liteが許可の確認で止まったあと、AIは私の普段のChromeをcua-driverで外から操作しました。操作はとても速く、私も「cua-driverって相当操作早くなかった？」と感じました。一方で、**文字を打つたびにChromeが前に出てきて、私の作業画面を取りました**。

そこで「次からはegoでやって」と伝え、cua-driverはExcel・Windowsの設定・デスクトップのアプリなど、ブラウザの外のアプリだけに使うと決めました。公式の説明と私の1回の結果が違った理由は確かめていません。これは道具の限界と決めつけたものではなく、私の運用のルールです。

### Claude in Chrome：普段のChromeで、見ながら任せる時

Claude in Chromeは、AnthropicのChrome拡張機能です。公式ヘルプ（2026年12月11日確認）によると、有料プラン（Pro・Max・Ultra・Team・Enterprise）で使え、Chromeのサイドパネル、Claude Cowork、Claude Codeから起動できます。Claude Codeの公式ドキュメントでは、Claudeはブラウザのログイン状態を共有し、**操作はリアルタイムで表示されるChromeのウィンドウで実行される**と書かれています。ログインページやCAPTCHAに当たると一時停止して、人に手動で処理するよう求めます。

Claudeが開いたタブは、セッションごとのタブグループにまとめられます。2026年12月1日、私がInstagramとThreadsの画面を触らせようとした時は、新しいタブがClaudeのタブグループから外れてしまい、操作できませんでした（私が試してやめた1回の出来事で、原因までは追っていません）。

普段のChromeのログインをそのまま使えて、AIの動きを目で追えるので、自分が見ている画面でAIと一緒に進めたい時や、開発中のWebアプリの動作確認・デバッグに向いています。逆に、AIに任せている間に自分は別の作業をしたい時は、画面が見えるChromeで動く点がぶつかります。なお、Claude Codeから使う場合、APIキーでの認証やWSLでは使えません。

## 迷った時の選び方の順番

道具を選ぶ前に、まず「ブラウザを使わずに済むか」から問います。私はこの順で決めています。

1. **APIで済むか**：SNSの予約投稿、GA4・Search Consoleの数字の取得など、APIがある作業はブラウザを使わない
2. **自分のログインが要るか**：要るならego lite
3. **ログイン不要の決まった手順のくり返しか**：agent-browser。公開ページの確認やスクリーンショットの一括取得など
4. **ブラウザの外のアプリか**：cua-driver。Excelや設定画面など

1〜4は私の運用の決まりです。これとは別に、次の2つは私の決まりの外の道具で、公式の説明から見た候補として足しておきます。

- **普段のChromeを見ながら一緒に進めたい時**：Claude in Chrome
- **自分のPCを閉じても続けてほしい時**：クラウドで動くGeminiのTaskのリモート ブラウザ（個人のGoogleアカウントのみ）

1つの作業の中で道具を乗り換えると、ログインの状態や画面の扱いが変わることがあります。12月11日も、ego liteからcua-driverへ乗り換えた先で画面を取られました。ego lite以外の道具を使う前にAIが私に伝える決まりにしたのは、この時からです。

## つまずきやすい所と対策

### ブラウザの許可の確認は人が押す

ブラウザが出す「許可しますか？」の確認（12月11日はクリップボードの許可）や、AIにブラウザを使わせてよいかを聞く確認では、AIの作業が止まることがあります。各社の公式も、こうした場面では人に渡す作りにしています。具体的には次のとおりです。

- **Claude in Chrome**：ログインページやCAPTCHAに当たると一時停止して、人に処理を求める（Claude Code公式ドキュメント）
- **GeminiのTask**：Geminiが初めてウェブをブラウジングする時、Chromeの自動ブラウジングを接続する許可を求める。ログインが要るステップでは人が引き継ぐまで一時停止する（Gemini公式ヘルプ）
- **ego lite**：AIが`handOff()`で止まり、人がそのSpaceを開いて操作したあと、AIに返せる（前の記事）

対策は、**確認が出たらその場で人へ渡す**ことです。別の道具に乗り換えると、12月11日のように乗り換えた先で別の問題に当たることがあります。このサイトの運営を手伝うAIも、ego liteでログインや人間確認に当たったら、`handOff()`で私に渡す決まりで動いています。

### ロボット対策で弾かれる

agent-browserのように、まっさらなテスト用のブラウザから始める道具は、ロボット対策の厳しいサイトで止まりやすくなります。私の環境では、InstagramとThreadsはログインできず、claude.aiの人間確認も通せませんでした。

対策は2つです。1つは、自分のログイン状態を使える道具（ego liteなど）に回し、初回だけ人がログインすること。もう1つは、どうしても通らない画面は人が操作することです。私はThreadsの画面が要る時、AIに無理をさせず自分で撮っています。また、サイトによっては利用規約で自動操作を制限している場合があるため、業務で使う前に対象のサイトの利用規約も確認します。

### ログインは初回に人が通す

普段のログインを使える道具でも、すべてのサイトが最初からログイン済みになるとは限りません。前の記事で試した時、ego liteへ移したログインは、Googleは引き継がれ、claude.aiとMicrosoft 365は引き継がれていませんでした。

最初から「全部自動でログインできる」と当てにせず、**初回だけは人がログインする手順**で組みます。パスワードや認証コードは、AIとのチャットに貼らないでください。GeminiのTaskの公式ヘルプも、ログイン情報・支払いの詳細・デリケートな情報をタスクのスレッドに直接入力せず、ブラウザ上で直接入力するよう案内しています。

### ログイン済みのブラウザを任せる時のセキュリティ

ログイン済みのブラウザをAIに任せると、AIは人と同じ権限でサイトにアクセスし、操作できます。Claude in Chromeの公式ヘルプは「安全分類器で強化されていますが、リスクがあります」と書き、GeminiのTaskの公式ヘルプは、ウェブページやメールに隠れた悪意のある指示でAIに意図しない動作をさせる**プロンプトインジェクション**の例（メールやドキュメントの個人情報を一般公開の外部サイトに投稿する、など）を挙げ、AIが意図しない動作をする可能性があると説明しています。同じヘルプは「意図しない有害なアクションを防ぐうえでユーザーによる監視が重要となります」とも書いています。

- 触らせるサイトとアカウントを絞る
- 送信・支払い・公開・設定の変更など、取り消せない最後のボタンは人が押す（フォームの送信も含める）
- タスクが完了したら、保存されたブラウザのデータを必要に応じて削除する（GeminiのTaskは設定から削除できる）

ego liteの公式サイトも、請求書の取得や突き合わせはAIに任せても「承認と支払いは引き続きあなたが行います」と書いています。どの道具でも、取り消せない操作の確認は人が行う前提で使います。

## よくある質問

### AIにブラウザ操作をさせる無料の道具はありますか？

あります。ego liteは無料でアカウント登録も不要、agent-browserとcua-driverはオープンソースで無料です（2026年12月11日時点の公式情報）。Claude in ChromeはAnthropicの有料プランが必要です。ego lite・agent-browser・cua-driverは、つなぐAIモデル側の利用料金が別にかかります。

### Claude in Chromeとego liteは何が違いますか？

どちらも自分のログイン状態を使えますが、動く場所が違います。Claude in Chromeは普段のChromeの見えるウィンドウで動くため、AIの動きを目で追えます。ego liteはAI用の別のSpaceで裏で動くため、AIの作業中も人は別の作業を続けられます。

### agent-browserでInstagramやThreadsにログインできないのはなぜですか？

私の環境（2026年12月1日）では、ロボット対策に弾かれてログインできませんでした。原因の詳細までは確かめていません。ロボット対策の厳しいサイトは、自分のログイン状態を使える道具に回すか、人が操作すると止まりにくくなります。

### cua-driverでブラウザを操作しても大丈夫ですか？

公式は、対応するアプリとOSなら裏で動けると説明しています。ただ私の環境では、Chromeに文字を打たせた時にChromeが前に出て作業画面を取られたため、ブラウザの操作には使わず、ブラウザの外のアプリだけに使っています。

### Playwright MCPとの違いは何ですか？

Playwright MCPは、Playwrightのブラウザ自動化をMCPでAIにつなぐ道具で、Node.js 20以上が必要です。既定ではログイン情報を保存する専用のプロファイルで動き、テスト用の隔離モードや、拡張機能で今動いているブラウザにつなぐ方法も選べます。私は使っていないため比較表には入れていませんが、開発やテストの自動化に組み込みたい場合の候補です。

### WindowsとMacのどちらでも使えますか？

ego liteはmacOSとWindows（ベータ版）、agent-browserとcua-driverはmacOS・Windows・Linuxに対応しています。Claude in ChromeはChromeが動くPCで使えます（Claude Codeから使う場合はWSLを除く）。

## まとめ

- **3つの問いで選ぶ**：自分のログインを使うか、画面を取られてよいか、ブラウザの外も触るか
- **ego lite**：自分のアカウントでいつものサイトを触る作業の基本。AIが裏で動く間も、人は別のブラウザを普通に使える
- **agent-browser**：ログインの要らない決まった手順のくり返しに。速いが、ロボット対策の厳しいサイトでは止まりやすい
- **cua-driver**：ブラウザの外のアプリだけに。私の環境ではブラウザの文字入力で画面を取られた
- **Claude in Chrome**：私の決まりの外の候補。普段のChromeでAIの動きを見ながら一緒に進める時に
- **止まる所は人が押す**：ログイン・人間確認・ブラウザの許可の確認は、その場で人へ渡す

まずは、自分が任せたい作業を1つ選び、「ログインが要るか」「画面を取られてよいか」の2つだけ書き出してみてください。それだけで、試す道具をかなり絞り込めます。AIエージェントやAIブラウザを業務へ取り入れる順番は、今後まとめるAI独学ロードマップの記事でも整理していきます。ひとりで環境構築や実務への組み込みを進めるのが不安な方は、AIスクールの無料相談なども活用しながら、自分の業務に合う進め方を確かめてみてください。

## 次に読む

- [Claude Codeのブラウザ操作はego liteで｜画面を奪われずログインも引き継ぐ手順](https://ai-navigator.dev/articles/claude-code-browser-ego-lite)
- [Threads（スレッズ）予約投稿を無料ツールBufferで｜Xと同時に予約する手順と注意点](https://ai-navigator.dev/articles/threads-scheduled-post)
- [1Passwordの拡張機能が毎回パスワードを聞く時の直し方](https://ai-navigator.dev/articles/1password-browser-extension)

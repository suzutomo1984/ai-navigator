---
# タイトル案:
# 1. freee MCPの使い方｜Claude Codeからfreee会計を操作する手順と注意点（採用）
# 2. freee MCPをClaude Codeで使う｜導入手順と複数アカウントを行き来する実例
# 3. freee MCPとは？Claude Codeでの導入から毎月の経理で使う注意点まで
#
# 読者の悩み1文:
# freee を使っていても経理の入力や突き合わせに毎月時間を取られていて、話題の freee MCP で Claude（Claude Code）から freee を動かせると聞いたが、つなぎ方・何ができるか・安全に使えるかが分からない。
#
# 狙う語:
# 主: freee mcp（キーワードプランナー 月2,900） / 関連: freee mcp claude（月30）、freee mcp 使い方（月20）、freee mcp サーバー（月70）、freee claude（月170）、freee ai（月1,600）
#
# 画像:
# - /assets/freee-mcp-claude-code-kb-top.webp（2026-12-07 に ego で freee 公式「freee-mcpとは？」の冒頭を撮影）
# - /assets/freee-mcp-claude-code-oss-remote.webp（2026-12-07 に ego で同ページの OSS版とリモート版の比較表を撮影）
# - /assets/freee-mcp-claude-code-github-plugin.webp（2026-12-07 に ego で GitHub freee/freee-mcp の README「Claude Code Plugin として使う」を撮影）
# - /assets/freee-mcp-claude-code-support-faq.webp（2026-12-07 に ego で freee ヘルプセンター「freee-mcp（リモート版）を設定して利用する」のよくあるお問い合わせを撮影）
slug: freee-mcp-claude-code
title: freee MCPの使い方｜Claude Codeからfreee会計を操作する手順と注意点
description: freee MCP（freee-mcp）でAIエージェントのClaude Codeからfreee会計を操作する手順を解説。公開中のリモート版とOSS版の違い、2つのアカウントを行き来する実例と安全な使い方をまとめます。
eyebrow: AI実録
answer: freee MCPは、freeeが公式に公開しているMCPサーバーです。Claude CodeなどのAIエージェントから、freee会計の取引の取得や仕訳の登録を頼めます。Claude Codeでは公式プラグインを入れるか、リモート版のURLをMCPサーバーとして追加し、/mcp からfreeeにログインすれば使えます。複数のアカウントは別名で登録して行き来でき、書き込む前にどちらのアカウントかを確かめるのが安全です。
published: 2026-12-07
checked: 2026-12-12
pr: true
image: /assets/freee-mcp-claude-code-ogp.webp
sources:
  - title: freee-mcpとは？できることや導入手順、トラブル時の解決策なども紹介 | freee 公式
    url: https://www.freee.co.jp/kb/kb-ai/freee-mcp/
  - title: freee/freee-mcp（README） | GitHub
    url: https://github.com/freee/freee-mcp
  - title: freee-mcp Releases | GitHub
    url: https://github.com/freee/freee-mcp/releases
  - title: freee-mcp（リモート版）を設定して利用する | freee ヘルプセンター
    url: https://support.freee.co.jp/hc/ja/articles/56390747520537
  - title: freeeの提供するPublic API | freee ヘルプセンター
    url: https://support.freee.co.jp/hc/ja/articles/115000143186
  - title: 【個人】freee会計のプランについて | freee ヘルプセンター
    url: https://support.freee.co.jp/hc/ja/articles/213726523
  - title: 【法人】freee会計のプランについて（2024年7月以降） | freee ヘルプセンター
    url: https://support.freee.co.jp/hc/ja/articles/27975180546713
  - title: AIエージェントからfreeeの基幹業務を操作可能にするMCPサーバー「freee-mcp」をOSSとして公開 | フリー株式会社
    url: https://corp.freee.co.jp/news/20260302freee_mcp.html
  - title: MCP を使用して Claude Code をツールに接続する | Claude Code 公式ドキュメント
    url: https://code.claude.com/docs/ja/mcp
  - title: 個人事業主向け料金プラン｜freee
    url: https://www.freee.co.jp/personal-business/accounting/pricing/
  - title: freeeのアカウントを登録する | freee ヘルプセンター
    url: https://support.freee.co.jp/hc/ja/articles/202847230
  - title: Claude Code をセットアップする | Claude Code 公式ドキュメント
    url: https://code.claude.com/docs/ja/setup
---

freeeを使っていても、毎月の仕訳の入力や銀行明細との突き合わせに時間を取られていませんか。**[freee MCP](https://github.com/freee/freee-mcp)**を使うと、[Claude Code](https://code.claude.com/docs/ja/overview)などのAIエージェントにチャットで頼むだけで、[freee会計](https://www.freee.co.jp/accounting/)の取引の取得や登録を任せられます。

私は2026年10月23日から、Claude Codeに同じfreee MCPを別名で2つ登録し、仕事用と個人用のfreeeを行き来しながら、毎月の仕訳チェックや請求書の登録に使っています。2026年12月7日時点の公式情報で確かめたつなぎ方と、実際の経理で使って分かった注意点をまとめます。

## freee MCPとは？Claude Codeからfreeeを動かす仕組み

### freee MCPとは何か

freee MCP（正式名は**freee-mcp**）は、フリー株式会社が公式に提供するMCPサーバーと**Agent Skills**のセットです。もとはfreeeのエンジニアが個人で開発・公開したもので、2026年3月にfreeeが公式OSSとして引き継ぐと発表しました。同じ3月から、インストール不要のリモート版も提供されています。

![freee公式サイト「freee-mcpとは？できることや導入手順、トラブル時の解決策なども紹介」の冒頭。最終更新日は2026年10月28日（2026年12月7日撮影）](/assets/freee-mcp-claude-code-kb-top.webp)

| 項目 | 公式の情報（2026年12月7日確認） |
|---|---|
| 提供元 | フリー株式会社（GitHubで公開・Apache-2.0ライセンス） |
| 対応するfreee | 会計・人事労務・請求書・工数管理・販売・IT管理・固定資産・債権管理・業務委託管理・サーベイ・開業・人事評価・申告の13のAPIと、freeeサイン（READMEでは636操作。サインは専用コマンド freee-sign-mcp をローカルで起動する場合のみ） |
| 形 | リモート版（freeeのサーバーにURLで接続）と、OSS版（自分のPCでサーバーを起動） |
| 対応AIツール | Claude（ブラウザ版）・Claude Desktop・Claude Code・Cursor・Codexなど。ブラウザ版のClaudeはリモート版のみ |
| 料金 | freee-mcp自体の利用料金の案内は公式ページに見当たらない。freee会計のPublic APIは全プランで利用でき、プラン未契約になると連携は止まる。AIツール側の契約は別に必要 |
| 位置づけ | ヘルプセンターでは「β版」として提供。無保証で、サポートの対象外 |

### MCPの役割：AIとfreeeをつなぐ共通の差込口

**MCP（Model Context Protocol）**は、Anthropicが公開したオープンなプロトコルで、AIが外部のサービスやデータに接続するための決まりです。freee MCPでは、AIがまずAgent Skills（APIの説明書と操作の手順書）を読み、MCPサーバーが認証とリクエストの検証をしてからfreee APIを呼びます。

そのため、freeeの画面をクリックしなくても、「先月の取引を一覧にして」と頼めばAIが取引データを取得して表にします。AIが操作できるのは、freeeにログインしているユーザーの権限と同じ範囲だけで、閲覧できないデータを取ることはありません（ヘルプセンターのよくあるお問い合わせ）。

## freee MCPでできること

### AIに任せられる主な操作

freee公式の解説では、freee会計の仕訳の作成・取引データの取得・勘定科目の管理、freee人事労務の従業員情報や勤怠データの確認、freee請求書の作成と送付、freee販売の見積書の作成などが挙げられています。

Claude Codeから見た道具（ツール）は、READMEの一覧によると次の2種類です。

| 種類 | 主なツール | 役割 |
|---|---|---|
| 管理ツール | `freee_auth_status`・`freee_current_user`・`freee_list_companies`・`freee_set_current_company` | 認証の状態、ログイン中のユーザー、事業所の一覧と切り替え |
| APIツール | `freee_api_get`・`freee_api_post`・`freee_api_put`・`freee_api_delete`・`freee_api_bulk_write`など | データの取得・作成・更新・削除。パスはOpenAPIの仕様で自動で検証される |

`freee_api_get`と`bulk_get`が読むだけ、`post`・`put`・`patch`・`delete`・`bulk_write`が書き込みです。この区別が安全な使い方の土台になります。

### Agent Skillsも一緒に入れる

ヘルプセンターは**Agent Skillsを必ずインストールする**よう案内しています。無いとトークンを多く消費する可能性があるためです。Claude Codeでは公式プラグインに含まれ、単体なら`npx skills add freee/freee-mcp`で入れられます（Claude Desktopでは`freee-api-skill.zip`をダウンロードしてアップロード）。

## まだfreeeを使っていない場合：この記事の手順を試すのに必要なもの

この記事の手順は、freee会計をすでに使っている人向けです。まだfreeeを使っていない場合は、次の3つを先にそろえます（2026年12月12日に公式ページで確認）。

| 必要なもの | 内容 |
|---|---|
| freeeのアカウント | メールアドレスか、Google・Microsoft・Office365・Apple IDのアカウントで無料で作れます。登録の途中で選ぶ「事業形態」（個人事業主・法人）は後から変えられません |
| freee会計のプラン | freee会計のPublic API（freee MCPが使う仕組み）は全プランで使えます。プランが未契約になると、APIを使った連携は止まります |
| Claude Code | Pro・Max・Ultra・Team・Enterprise、またはConsoleのアカウントが必要です。無料のclaude.aiのプランではClaude Codeは使えません |

### freee会計の料金（個人事業主向け）

| プラン | 料金（税抜） | 主な違い |
|---|---|---|
| スターター | 月払い 1,780円/月、年払い 11,760円/年（月あたり980円） | 確定申告書類の作成、銀行・クレジットカードの明細の取得、見積書・請求書の作成。レシートの取り込みは月5枚まで |
| スタンダード | 月払い 2,980円/月、年払い 23,760円/年（月あたり1,980円） | スターターの全機能に加えて、消費税の申告（インボイス制度対応）、レシートの取り込みは月10GBまで |
| プレミアム | 年払いのみ 39,800円/年 | スタンダードの全機能に加えて、電話サポート、税務調査のサポート |
| 入力おまかせ | 年払いのみ 49,800円/年 | プレミアムの全機能に加えて、入力・仕訳作業の代行 |

表示はすべて税抜きです（freee公式の料金ページ）。法人の料金は「【法人】freee会計のプランについて」にあります。

### 30日間のお試しと、その間の制限

freeeのヘルプでは、登録の最後に選んだプランを30日間無料で試せると案内されています（入力おまかせにはお試しがありません）。お試しが終わると、自動でプラン未契約に切り替わります。

お試しの間は、次の制限があります（【個人】freee会計のプランについて）。

- 取引データの閲覧・編集は、直近1か月に登録したデータだけ
- 確定申告書類は、申告内容の入力まで（出力は有料プラン）
- 取引データのCSV出力・チャットサポートは使えない

お試しの間にfreee MCPを使えるかは、freeeのヘルプ（プランの説明・freee-mcpの設定の説明）には書かれていません（2026年12月12日確認）。

### 新しく始める時の入口

始め方は2つあります。

**自分で登録して始める（30日間のお試しから）**

1. [freee会計の料金ページ](https://www.freee.co.jp/personal-business/accounting/pricing/)から登録し、事業形態（個人事業主か法人か）を選ぶ
2. 「あなたの事業について」を入力し、有料プランを始めるか、30日間のお試しを始める
3. 銀行口座やクレジットカードをfreeeにつなぎ、明細を取り込む（この記事の「明細との突き合わせ」は、ここで取り込んだ明細を使います）
4. このあとの「freee MCPの導入手順（Claude Code）」へ進む

**販売代理店に相談して導入する**

freee会計は、販売代理店の株式会社Wizの窓口からも申し込めます。フォームに名前・電話番号・メールアドレスと相談したい内容を入れると、代理店から連絡が来る形です。どのプランが合うかを人に相談してから決めたい場合は、こちらが向いています。

PR｜下のリンクから代理店に申し込むと、運営者に紹介料が入ります。

- [freee会計の導入相談・申し込み（販売代理店 株式会社Wizの窓口）](https://px.a8.net/svt/ejp?a8mat=4BIL0B+5R6W2I+3SPO+9FDI8Y)

## freee MCPの導入手順（Claude Code）

![freee公式サイトの「freee-mcpはOSS版とリモート版｜比較表」。リモート版は設定の難易度が低くサーバー管理が不要、OSS版はカスタマイズ性が高い（2026年12月7日撮影）](/assets/freee-mcp-claude-code-oss-remote.webp)

### リモート版の設定方法

リモート版はfreeeのサーバーにURLで接続するので、自分でサーバーを用意する必要がありません。Claude Codeでは2つの方法があります。

**方法1：公式プラグインで入れる（READMEで案内されている方法）**

[GitHubのREADME](https://github.com/freee/freee-mcp)では、Claude Codeのプラグインとして入れる方法が案内されています。リモート版のMCPサーバーとAgent Skillsがまとめて入ります。

```bash
claude plugin marketplace add freee/freee-mcp
claude plugin install freee-mcp@freee-mcp-marketplace
```

![GitHub freee/freee-mcp のREADME「Claude Code Plugin として使う」。2つのコマンドを順に実行し、/mcp で freee サーバーを選んでブラウザでログインするよう書かれている（2026年12月7日撮影）](/assets/freee-mcp-claude-code-github-plugin.webp)

インストール後、Claude Codeで`/mcp`を開いて`freee`のサーバーを選び、ブラウザでfreeeにログインして「許可する」を押せば完了です。

**方法2：MCPサーバーだけを追加する（私の登録方法）**

私はURLを直接MCPサーバーとして登録しています。`--scope user`（短く書くと`-s user`）を付けると、すべてのプロジェクトで使えます。

```bash
claude mcp add --transport http --scope user freee-mcp https://mcp.freee.co.jp/mcp
```

このあと`/mcp`からログインする流れは方法1と同じです。ただし、この方法ではAgent Skillsは入らないので、上の`npx skills add`を別に実行します。なお、プラグインで入れた接続と、`claude mcp add`で足した接続を併用する形は、私は試していません。

### OSS版のインストール手順

OSS版（ローカル版）は、自分で作ったfreeeのアプリでMCPサーバーをPC上に起動する方法です。基本的な手順は以下のとおりです（公式解説とREADME）。

1. [Node.js](https://nodejs.org/ja)（公式解説ではv18以上推奨）を入れる
2. [freeeアプリストアの開発者向けページ](https://app.secure.freee.co.jp/developers)でプライベートアプリを作り、コールバックURLに`http://127.0.0.1:54321/callback`を入れ、Client IDとClient Secretを控える
3. 同じ画面で、AIに許す権限（参照・作成・更新）を業務に必要な項目だけにチェックする
4. `npx freee-mcp configure`を実行し、対話式の案内で認証と事業所の選択を済ませる
5. Claude Codeには、同じコマンド（`npx freee-mcp`）を起動するMCPサーバーとして追加する（READMEは「その他のMCPクライアントでは同じcommandとargsを追加」と案内）

OSS版ではサーベイ・開業・人事評価が使えず（リモート版限定）、逆に証憑ファイルのアップロード（`freee_file_upload`）はOSS版でしか使えません。

## 実例：仕事用と個人用、2つのfreeeアカウントを行き来する

ここからは公式ページに無い、私の使い方です。2026年10月23日に、仕事用と個人用の2つのfreeeアカウントを両方ともClaude Codeから使えるようにしました。

### 同じURLを別名で2つ登録する

リモート版のURLは1つですが、接続名を変えれば同じURLを複数登録できます（私は2つ）。1つ目を`freee-mcp`、2つ目を`freee-personal`という名前にしました。

```bash
claude mcp add --transport http -s user freee-personal https://mcp.freee.co.jp/mcp
```

ログイン情報（トークン）は接続名ごとに別々に保存されるので、2つ目を登録しても1つ目のログインは上書きされません。Claude Codeのツール名も`mcp__freee-mcp__…`と`mcp__freee-personal__…`に分かれるため、AIにどちらを使うかを指定できます。

### 2つ目のログインはシークレットウィンドウで開く

ここが落とし穴です。2つ目の接続のログインを`/mcp`から始めると、Claude Codeが認証用のURLを出します。これを**普段のブラウザで開くと、すでにログインしている仕事用のfreeeアカウントで「許可」まで進んでしまいます**。名前は「個人用」なのに、中身は仕事用のアカウントにつながる状態です。

2つ目のアカウントでログインする時は、認証用のURLを**シークレットウィンドウ**に貼って開き、そこで個人用のアカウントでログインします。

### 書く前に「どちらのアカウントか」を確かめる

仕訳の登録など書き込みを頼む前には、`freee_current_user`でログイン中のユーザーを確かめるようにしています。1つのアカウントの中に複数の事業所がある場合は、`freee_get_current_company`で今の事業所を確かめ、違えば`freee_set_current_company`で切り替えます。READMEでも、リクエストに入れる`company_id`が今の事業所と一致しないとエラーになると書かれています。

## freee MCPの活用事例：毎月の経理で使っている2つの作業

私は、よく使う手順をClaude Codeのスキル（手順書）にまとめて、毎月同じ流れで動かしています。

### 会計業務の自動化：銀行明細と仕訳の突き合わせ（個人用のfreee）

1つ目は、個人用のfreeeの月次チェックです。

1. 対象月の取引（`/api/1/deals`）と銀行明細（`/api/1/wallet_txns`）をAIに取得させる
2. 2つを突き合わせ、「仕訳漏れ」「勘定科目の誤り」「摘要が空」「未処理の明細」を表にさせる
3. 私が表を見て承認した分だけ、登録・修正させる

使って分かった注意点が3つあります。

- **明細から取引を作る**: `POST /api/1/deals`で作った取引は銀行明細と紐付かず、明細が未処理のまま残りました。明細から取引を作るAPI（`/api/1/wallet_txns/{id}/create_deal`）を使うと紐付いて処理済みになります。2026年11月9日にこの方法で77件を登録しました
- **更新では明細行のIDを必ず入れる**: 取引を`PUT`で直す時、明細行の`id`を省くと既存の行が消えます
- **200が返っても変わっていないことがある**: 既存の支払いの口座を`PUT`で変えると、成功の`200`が返っても変わっていませんでした。支払いを削除してから付け直します

### 請求書管理の効率化：請求書PDFから仕訳を登録（仕事用のfreee）

2つ目は、仕事用のfreeeで受け取った請求書の登録です。請求書のPDFをClaude Codeに読ませ、次の順で進めます。

1. 請求元・金額・インボイスの登録番号の有無などを読み取って表にする
2. 同じ取引先の過去の取引を取得し、勘定科目や税区分をまねて仕訳案を作る
3. 私が案を確認してから登録し、証憑のPDFを取引に紐付ける

過去のデータを参考にするやり方は、READMEの「データ作成のベストプラクティス」でもすすめられています。注意点は、**リモート版のMCPでは証憑ファイルをアップロードできない**ことです（`freee_file_upload`はOSS版のみ）。私は別のスクリプトでPDFを上げてから、取引に紐付けています。

## 安全に使うための確認（書き込み前・任せる範囲・アカウント）

freee MCPは登録・更新・削除までできるので、次の3点を先に決めておきます。

1. **書き込み前に人が確認する**: AIには仕訳案を表で出させ、人が見てから登録させます。私のスキルは、登録の前に必ず確認を挟む作りにしています
2. **AIに任せる範囲を決める**: 取得・突き合わせ・案作りはAIに任せ、登録・修正・削除は承認した分だけにします。初めての取引先などAIが判断できない取引は、推測で勘定科目を決めさせず、人に聞かせます
3. **どのアカウントに書くかを確かめる**: 上の実例のとおり、書く前に`freee_current_user`と今の事業所を確かめます

![freeeヘルプセンターのよくあるお問い合わせ。AIから操作できる権限はログインユーザーと同じ範囲で、Agent Skillsは必ずインストールするよう書かれている（2026年12月7日撮影）](/assets/freee-mcp-claude-code-support-faq.webp)

あわせて、ヘルプセンターの免責事項にある次の点も押さえておきます。

- freee APIの通信には財務データなどの機密情報が含まれる。入力した情報がAIの学習に使われないよう、AIツールの設定（オプトアウト）を自分で確かめる
- 接続先のURLを取り違えない。READMEも「freee公式以外のURLを入力しない」よう注意している

## よくあるトラブルとその解決策

### 認証エラー・再ログインの対処法

Claude Codeは、保存したログイン情報を自動で更新します。`freee_auth_status`で認証の状態を確かめると、期限が切れていても「次回API使用時に自動更新されます」と表示されました（2026年12月7日確認）。私の記録では、ログインし直しが要るのは次の場合です。

- ログイン情報の期限が切れて、自動で更新できなかった
- 保存していたログイン情報が消えた
- freee側でアプリ連携を解除した

ログインし直す時は、`/mcp`で該当のサーバーを選んでサインインします。freeeで「許可する」を押したあと、ブラウザに「接続が拒否されました」と出ることがあります。その時はアドレスバーのURLを丸ごとコピーし、Claude Codeが表示する入力欄に貼り付けます（Claude Code公式ドキュメントの手順）。私の記録では、時間がたつとURLの中の確認用の値が無効になったので、表示されたらすぐに貼るようにしています。

OSS版で`401 Unauthorized`が出る時は、アプリのコールバックURLが`localhost`ではなく`http://127.0.0.1:54321/callback`になっているかを見ます。

### 接続できない・操作が実行されない時

- **接続の状態を見る**: `claude mcp list`を実行すると、登録したサーバーごとに接続済みかが出ます（私の環境では2026年12月7日に2つとも`Connected`）
- **リモート版がつながらない**: ファイアウォールやプロキシが接続を止めていないかを確かめる
- **操作が実行されない**: freeeのプランが未契約になっていないか、短い時間にAPIを呼びすぎて上限に達していないかを見る

私の個人用のfreeeでは、勘定科目の一覧を取るAPIが`403`で使えませんでした。勘定科目のIDは、試算表（`/api/1/reports/trial_pl`）の結果から引いています。

## freee MCPの最新情報（2026年12月時点）

### アップデート情報

freee-mcpは更新がとても速いツールです。GitHubのReleasesでは、2026年12月1日のv0.39.0から12月4日のv0.39.4まで、4日間で5回の更新が出ています（日本時間）。2026年12月7日に`freee_server_info`で確かめると、私がつないでいるリモート版も`0.39.4`でした。

### ほかの導入方法と、不具合・要望の伝え方

- Codexのプラグインや、GitHub CLI（v2.90.0以降）の`gh skill install`でもAgent Skillsを入れられる
- freee-mcpの不具合・改善要望はGitHubのIssues、freee APIの機能の要望はfreeeのご要望フォームへ送る（ヘルプセンター）

## よくある質問

### freee MCPは無料で使えますか？

freee-mcp自体はOSSとして公開されており、2026年12月7日時点で公式ページに利用料金の案内は見当たりません。freee会計のPublic APIは全プランで使えますが、プランが未契約になると連携は止まります。Claude CodeなどAIツール側の契約は別に必要です。

freee会計をまだ使っていない場合は、個人事業主向けのプランが年払いで月あたり980円（スターター・税抜）からで、30日間のお試しもあります（2026年12月12日確認）。詳しくは「まだfreeeを使っていない場合」の節にまとめています。

### Claude Codeではプラグインとclaude mcp addのどちらで入れればいいですか？

1つのアカウントなら、MCPサーバーとAgent Skillsがまとめて入る公式プラグインが手軽です。複数のアカウントを使い分けるなら、`claude mcp add`で同じURLを別名で登録すると、接続ごとにログインを分けられます。

### 複数のfreeeアカウントや事業所を切り替えられますか？

アカウントは接続を別名で登録して分け、2つ目のログインはシークレットウィンドウで開きます。1つのアカウントの中の事業所は`freee_set_current_company`で切り替えます。

### freeeをまだ使っていなくても、この記事の手順を試せますか？

freeeのアカウントとfreee会計のプラン、Claude Codeの有料プランかConsoleのアカウントがあれば試せます。freee会計は30日間のお試しから始められますが、お試しの間は直近1か月に登録した取引しか閲覧・編集できません。お試しの間にfreee MCPを使えるかは、freeeのヘルプには書かれていません（2026年12月12日確認）。

### AIが勝手に仕訳を登録しませんか？

登録・更新・削除のツールがあるので、頼めば書き込みます。仕訳案を人が確認してから登録させ、書く前にアカウントを確かめる手順を決めておきます。

### リモート版とOSS版はどちらを選べばいいですか？

公式がすすめるのは、環境の準備が要らないリモート版です。証憑ファイルのアップロードを使う場合や、自分で作ったアプリで権限を絞りたい場合はOSS版を選びます。freeeサインは、どちらとも別の専用コマンド（freee-sign-mcp）をローカルで設定します。

## まとめ

- **freee MCPは公式のMCPサーバー**: AIエージェントからfreee会計・人事労務・請求書などを操作できる（β版の扱い）
- **Claude Codeは公式プラグインが手軽**: 複数アカウントなら同じURLを別名で登録し、2つ目のログインはシークレットウィンドウで開く
- **書く前に確かめる**: アカウントを確かめ、仕訳案は人が承認してから登録する
- **毎月の経理に組み込む**: 明細との突き合わせや請求書の登録を手順書にまとめ、毎月同じ流れで任せる

まずは読むだけの操作から、「先月の取引を一覧にして」と頼んで、自分のfreeeのデータが返ってくるかを確かめてみてください。Claude CodeなどのAIエージェントを業務へ取り入れる手順は、今後まとめるAI独学ロードマップの記事でも整理していきます。

## 次に読む

- [Claude Codeのブラウザ操作はego liteで｜画面を奪われずログインも引き継ぐ手順](https://ai-navigator.dev/articles/claude-code-browser-ego-lite)
- [Google Antigravityの使い方｜日本語化・料金・非エンジニアの実務例](https://ai-navigator.dev/articles/antigravity-usage)

PR｜下のリンクから代理店に申し込むと、運営者に紹介料が入ります。

- [freee会計の導入相談・申し込み（販売代理店 株式会社Wizの窓口）](https://px.a8.net/svt/ejp?a8mat=4BIL0B+5R6W2I+3SPO+9FDI8Y)


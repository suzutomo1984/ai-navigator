---
# タイトル案:
# 1. Threads（スレッズ）予約投稿を無料ツールBufferで｜Xと同時に予約する手順と注意点（採用）
# 2. Threadsの予約投稿のやり方｜公式機能と無料ツールでXと同時に予約する方法（前の版）
# 3. Threads予約投稿はBufferが便利｜無料プランでXも一緒に予約する設定と確認方法
#
# 読者の悩み1文:
# Threadsの公式アプリでの予約は自分で触って分かっている人が、XやInstagramにも同じ投稿をまとめて予約したい時に、無料のツール（Buffer）で何がどこまででき、どう設定し、予約した投稿をどこで確かめればいいかを知りたい。
#
# 下敷き: パスカル「threads 予約投稿」記事作成レポート（2026-11-30。月間検索数210・難易度4.5）。2026-12-01 友也さんの指示で「公式アプリの操作は読者が分かっている。Bufferの方を知りたいはず」に合わせて、Bufferを主役に組み直した。
# 画面の写真: 2026-12-01 に AI 用ブラウザ（kuro）で Buffer（無料プラン）を開いて撮った。投稿・予約・下書きは作っていない（撮影後に Buffer の下書き・予約が0件であることを MCP で確認）。
slug: threads-scheduled-post
title: Threads（スレッズ）予約投稿を無料ツールBufferで｜Xと同時に予約する手順と注意点
description: Threads（スレッズ）の予約投稿を、無料で使える外部ツールBufferでXと同時に行う方法を画面つきで解説。公式の予約機能との違い、無料プランでできること、チャンネルの接続・投稿枠の設定・日時指定の手順、予約した投稿の確認、文字数や投稿されない時の対処まで、運営者の実例でまとめます。
eyebrow: AI実録
answer: Threadsだけなら、公式アプリの作成画面の「…」から予約できます。XやInstagramにも同じ話題を出すなら、無料で使えるBufferが便利です。ThreadsとXをつないで作成画面で両方を選び、日時を指定すれば、1回の作業で両方に予約できます。
published: 2026-12-03
checked: 2026-12-11
pr: false
image: /assets/threads-scheduled-post-ogp.webp
sources:
  - title: "Threads (@threads) 予約投稿ができるようになった告知（2025-01-23）"
    url: https://www.threads.com/@threads/post/DFLXKN5yOQj
  - title: "Adam Mosseri (@mosseri) 予約投稿のテスト開始と返信は予約できない旨（2024-12-17）"
    url: https://www.threads.com/@mosseri/post/DDsaaXqT5Xv
  - title: New Threads Features for Creators and Businesses | Meta Newsroom（2024-08-15）
    url: https://about.fb.com/news/2024/08/new-threads-features-for-creators-and-businesses/
  - title: Threads posts | Meta for Developers
    url: https://developers.facebook.com/documentation/threads/posts
  - title: Counting Characters | X Developer Documentation
    url: https://docs.x.com/fundamentals/counting-characters
  - title: Pricing | Buffer
    url: https://buffer.com/pricing
  - title: How many posts can I schedule in advance? | Buffer Help Center
    url: https://support.buffer.com/en-us/articles/how-many-posts-can-i-schedule-in-advance-Kmy2IEecqm
  - title: Connecting your channels to Buffer | Buffer Help Center
    url: https://support.buffer.com/en-us/articles/connecting-your-channels-to-buffer-HvWLgAJvL9
  - title: Scheduling posts | Buffer Help Center
    url: https://support.buffer.com/en-us/articles/scheduling-posts-4Qdld7giAZ
  - title: Using Threads with Buffer | Buffer Help Center
    url: https://support.buffer.com/en-us/articles/using-threads-with-buffer-HN9ZUFnVZv
  - title: Disconnecting a channel from Buffer | Buffer Help Center
    url: https://support.buffer.com/en-us/articles/disconnecting-a-channel-from-buffer-33vFDqJJjv
  - title: MCP server | Buffer API
    url: https://developers.buffer.com/guides/integrations/mcp.html
---

[Threads](https://www.threads.com/)（スレッズ）の予約投稿は、公式アプリの作成画面から利用できます。ただ、[X](https://x.com/)や[Instagram](https://www.instagram.com/)にも同じ話題を出していると、アプリごとに同じ投稿を作って日時を設定するのは手間です。この記事では、複数のSNSの予約をまとめて管理できる無料の外部ツール[Buffer](https://buffer.com/)で、ThreadsとXを一緒に予約する方法を、実際の画面の情報とともに説明します。

このサイト（AI Navigator）の朝刊と更新のお知らせは、BufferからXとThreadsへ毎回自動で投稿しています。画面の写真は、2026年12月1日に私のBuffer（無料プラン）で撮ったものです。

## Threads公式の予約機能とBufferの違い

公式の予約機能は、作成画面の「…」（3点メニュー）から「Schedule」を選び、日時を指定してもう一度「Schedule」を押すだけです（Threads公式アカウントの告知、2025年1月23日）。予約した投稿は下書きフォルダに入り、そこで編集や削除ができます。

| 比べる点 | Threads公式の予約機能 | Buffer（無料プラン） |
|---|---|---|
| 予約できる先 | Threadsだけ | Threads・X・Instagramなど（3チャンネルまで） |
| 1回の作業で複数のSNSへ | できない | できる |
| 予約の確認 | 下書きフォルダ | 一覧とカレンダー |
| 返信・連投の予約 | 返信は予約できない（Mosseri氏の告知） | 連投は1チャンネルにつき同時に1件まで |
| 予約できる件数・期間 | 公式の説明では見つからなかった | 1チャンネルにつき同時に10件まで |

Threadsだけに出すなら公式機能で十分です。公式機能の件数や期間の上限は公式の説明に無いので、予約の画面でどこまで先の日付を選べるかを見ておきます。XやInstagramにも出すなら、Bufferがおすすめです。

## Bufferの無料プランでできること

無料プラン（$0/月）の情報です（Buffer公式の料金ページとヘルプ、2026年11月30日時点）。

| 項目 | 無料プラン |
|---|---|
| つなげるSNSアカウント（チャンネル） | 3つまで |
| 1チャンネルに予約しておける投稿 | 同時に10件まで（公開されると枠が空く） |
| 連投（スレッド）の予約 | 1チャンネルにつき同時に1件まで |
| 利用できる人数 | 1人 |
| AIとの連携（MCP） | 使える |

「10件」は月の上限ではなく同時にためておける数で、1日1投稿なら常に10日先まで予約できます。私はXとThreadsの2つをつないで無料プランのまま使っていて、送信済みの投稿は2つ合わせて733件になりました（2026年12月1日時点）。

## BufferでThreadsを予約投稿する手順

画面は英語です。ボタンの名前は、2026年12月1日に見た画面のとおりに書きます。

### 1. ThreadsとXをつなぐ

左のメニューの「Connect Channel」を押すと「Connect a New Channel」が開き、つなぐSNSを選べます。Threadsを選び、画面の案内に従ってアクセスを許可します。Xも同じようにつなぎます。

![Bufferの「Connect a New Channel」の画面。Instagram・Threads・LinkedIn・Facebook・Bluesky・Substack・YouTube・TikTok・Mastodonなどから、つなぐSNSを選ぶ](/assets/threads-sched-buffer-connect.webp)

Buffer公式ヘルプでは、Threadsをつなぐ条件として次の2つを挙げています。

- ThreadsのアカウントがInstagramのアカウントと連携していること
- Threadsのアカウントが公開アカウントであること

つなぐ時はアカウントを選ぶ画面が出ず、ブラウザでログイン中のアカウントがつながります。複数のアカウントを持っている人は、先に正しいアカウントでログインしておきます。

### 2. タイムゾーンと投稿枠を設定する

左のメニューでチャンネル名を押し、「Channel settings」を開きます。「Posting Schedule」の画面で、次の2つを設定します。

- **Time Zone**: 日本の時刻で予約するために「Tokyo」にする
- **Posting Slots**: 曜日ごとの投稿の時刻（投稿枠）。下の「Add a new posting time for」で曜日と時刻を選び、「Add Posting Slot」で追加する

![BufferのChannel Settings（Posting Schedule）の画面。Time ZoneがTokyo、Posting Slotsに曜日ごとの投稿時刻が並ぶ](/assets/threads-sched-buffer-slots.webp)

設定はチャンネルごとなので、ThreadsとXの両方で行います。投稿枠を作っておくと、毎回日時を選ばなくても、作成画面の「Next Available」で次の空いている枠に入れられます。

### 3. 投稿を作って日時を指定する

「+ New」（または「New Post」）で作成画面（Create Post）を開き、上に並ぶアイコンから、投稿先のThreadsとXを選びます。本文（テキスト）を入れ、必要なら画像も添付すると、右側に投稿の見え方（Post Previews）が出ます。

下の「Next Available」を押すと、予約のしかたを選べます。

- **Next Available**: 投稿枠の次の空きに入れる
- **Prioritize**: 予約の列の先頭に入れる
- **Now**: すぐに投稿する（押すと公開されるので注意）
- **Set Date and Time**: 日付と時刻を指定する

「Set Date and Time」を選ぶとカレンダーが開くので、日付と時刻（Select Time）を選び、「Done」を押します。時刻の横に「Asia/Tokyo」と出ていれば、日本の時刻で予約されます。

![Bufferの作成画面。投稿先にThreadsとXの2つを選び、「Set Date and Time」のカレンダーで日時を指定しているところ（Asia/Tokyo）](/assets/threads-sched-buffer-composer.webp)

### 4. ThreadsとXで本文を分けて調整する

「Customize for each network」を押すと、ThreadsとXの入力欄が分かれ、内容をSNSごとに直せます。それぞれの欄の下に、残りの字数が出ます。Threadsの欄では、連投にする「Start Thread」や、トピック（Topic）も入れられます。最後に右下の「Schedule Posts」を押すと予約が確定します。

![Bufferの「Customize for each network」の画面。Threadsの欄に本文、残り字数444、Start Thread、Topic、Locationが並ぶ](/assets/threads-sched-buffer-customize.webp)

## 予約した投稿の確認・編集・削除

予約した投稿は、左のメニューの「Publish」で確認します。上のタブで「Queue」（予約）・「Drafts」（下書き）・「Sent」（送信済み）を切り替え、右上の「List」と「Calendar」で、一覧かカレンダーかを選べます。

![BufferのPublish画面（List）。Queue・Drafts・Approvals・Sentのタブと、Tokyoの時刻で並ぶ投稿枠](/assets/threads-sched-buffer-queue.webp)

![BufferのPublish画面（Calendar）。週ごとのカレンダーに、XとThreadsへ送った朝刊の投稿が並ぶ](/assets/threads-sched-buffer-calendar.webp)

カレンダーでは、XとThreadsに同じ時刻に出した投稿が並んで見えます。公開前の投稿はここから開いて直したり削除したりできます。同時に作った投稿も、予約後はチャンネルごとの別の投稿になるので、一括では直せません。公開後の編集・削除はBufferからはできず、Threadsの画面で操作します（Buffer公式ヘルプ）。

## ThreadsとXを同時に運用する時の文字数

ThreadsとXは文字数の数え方が違います。

| 項目 | X（旧Twitter。無料のアカウント） | Threads |
|---|---|---|
| 上限 | 重み付きで280 | 500字 |
| 日本語1字 | 2と数える（すべて日本語なら140字まで） | 1字 |
| URL | 長さに関係なく23と数える | そのままの文字数 |

出典: X Developer Documentation（Counting Characters）、Meta for Developers（Threads posts）

Bufferの画面も、この数え方で残りの字数を出していました。2026年12月1日に日本語42字と英字14字（計56字）を入れると、Threadsの欄は残り444（500−56）、Xの欄は残り182（280−98）でした。Xの280に収まる本文なら、Threadsの500字にもそのまま収まります。

## 予約投稿が失敗・公開されないときの原因と対処

公式機能で予約した時は、最後の「Schedule」まで押したか、下書きフォルダに予約した投稿と日時が入っているか、返信を予約しようとしていないかを確かめます。Bufferで予約した時に私が経験したことは次の3つです。

**1. 文字数の見積もりが外れた**

2026年7月30日、AI（Claude Code）に用意させたXとThreadsの投稿文は、AIが目分量で見積もった字数と実際に数えた字数を比べると、3案とも上限を超えていました。

| 投稿案 | 目分量の見積もり | 数えた結果 | 結果 |
|---|---|---|---|
| X案A | 約170字 | 重み315（上限280） | 35超過 |
| X案B | 約160字 | 重み281（上限280） | 1超過 |
| Threads案 | 約480字 | 511字（上限500） | 11超過 |

紹介したいURLだけで96字あり、本文を削っても収まらなかったため、URLを2投稿目（連投の続き）に移すと、1投稿目482字・2投稿目110字で通りました。予約する前に、各欄の残り字数を見てください。長いURLは削らずに2投稿目へ回します。

**2. 予約した投稿がエラーのまま残っていた**

2026年8月12日に失敗した投稿を調べると、8月9日予定のThreadsの投稿が「処理中で止まっている」まま残っていました。Bufferの表示は「やり直せば通るはず」で、やり直しも削除もできる状態でした。Bufferは失敗を知らせてくれないので、予約した日の後に「Publish」の一覧を見て、残っていればやり直すか削除してください。

**3. Threadsは公開までに少し時間がかかる**

2026年11月29日の投稿では、Xは直後から「送信済み（sent）」でしたが、Threadsは直後が「送信中（sending）」で、約10秒後に送信済みになり公開URLが付きました。送信中と出ても失敗と決めず、少し待ってから、もう一度状態とThreadsのプロフィールを見てください。

## 外部ツールにつなぐときの権限とセキュリティ

外部ツールにつなぐと、ツールがあなたのアカウントで投稿できるようになります。ツールの利用規約と公式ヘルプで、何を許可するのかを先に知っておきます。

- **つなぐ時の権限**: Buffer公式ヘルプは、表示される権限をすべて許可するよう案内しています。
- **AIとつなぐ時（MCP）**: Buffer公式の説明には、つなぐとアカウント内のすべてのチャンネルに届くこと、つなぐ先は公式の `https://mcp.buffer.com/mcp` を使うこと、AI側の実行前の確認をオンのままにすることが書かれています。最初はAIに「下書きに保存して」と頼み、画面で中身を見てから予約すると誤投稿を防げます。
- **複数人で運用する時**: パスワードを共有せず、ユーザー招待の機能を使います。Bufferの無料プランは1人までで、人を増やすには有料のTeamプランが必要です。
- **使うのをやめる時**: Bufferでは「Channels」を開き、外したいチャンネルの「…」から「Disconnect Channel」を選びます。予約済みの投稿や分析のデータも消え、元に戻せません（Buffer公式ヘルプ）。

## よくある質問

### Threadsで予約投稿はできますか？

可能です。公式の予約機能は2025年1月23日に使えるようになりました。作成画面の「…」から「Schedule」を選び、日時を指定してもう一度「Schedule」を押します。XやInstagramにも同時に出すなら、Bufferのような外部ツールを使います。

### 予約した投稿はどこで確認できますか？

公式の予約機能なら下書きフォルダです。Bufferなら左のメニューの「Publish」で、「Queue」のタブを一覧（List）かカレンダー（Calendar）で見ます。

### Threadsの予約投稿は無料で使えますか？

公式の予約機能は作成画面からそのまま使え、料金の案内は公式の発表にありません。Bufferには無料プランがあり、3チャンネルまで、1チャンネルにつき同時に10件まで予約できます（2026年11月30日時点）。

### Bufferで返信や連投（スレッド）も予約できますか？

Threadsの欄の「Start Thread」で連投を作って予約できます。無料プランでは1チャンネルにつき同時に1件までです。公式の予約機能では返信は予約できません。

### Bufferの予約時刻が日本の時刻とずれるのはなぜですか？

チャンネルの「Channel settings」→「Posting Schedule」で、Time Zoneが「Tokyo」になっているかを見てください。設定はチャンネルごとなので、ThreadsとXの両方を確かめます。

## まとめ

- Threadsだけなら公式の予約機能（作成画面の「…」→「Schedule」）で足りる
- XやInstagramにも出すなら、Bufferの無料プラン（3チャンネル・各10件）で1回の作業で予約できる
- 最初にチャンネルごとにTime Zoneを「Tokyo」にし、投稿枠（Posting Slots）を作っておく
- 「Customize for each network」でThreadsとXの本文を分け、残りの字数を見てから「Schedule Posts」を押す
- 予約した日の後は「Publish」で、送信済みになったか、エラーが残っていないかを見る

まずは[Bufferの無料プラン](https://buffer.com/pricing)でThreadsとXをつなぎ、明日出したい投稿を1件だけ予約してみてください。

## 次に読む

- [Claude Codeのブラウザ操作はego liteで｜画面を奪われずログインも引き継ぐ手順](https://ai-navigator.dev/articles/claude-code-browser-ego-lite)

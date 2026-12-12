---
# タイトル案:
# 1. 1Passwordの拡張機能が毎回パスワードを聞く時の直し方（32字・採用）
# 2. 1Password拡張機能が毎回パスワードを聞く原因と直し方（31字）
# 3. 1Passwordの拡張機能とアプリを連携してロック解除をそろえる（33字）
#
# 読者の悩み1文:
# 1Password の拡張機能を開くたびにパスワードを聞かれて面倒・Chrome 以外のブラウザ（AI 用ブラウザなど）で自動入力が使えず、PC のロック解除と一緒に開くようにしたい。
#
# 狙う語:
# 主: 1password 拡張機能（平均月320・2026年11月720） / 関連: 1password chrome（月1,300）、1password chrome 拡張機能（月170）、1password 使い方（月720）、1password ログインできない（月90）
#
# 画像:
# - /assets/1password-browser-extension-support-settings.webp（2026-12-10 に公式ヘルプ https://support.1password.com/connect-1password-browser-app/ の Check your settings 節を撮影）
# - /assets/1password-browser-extension-support-additional-browsers.webp（2026-12-10 に公式ヘルプ https://support.1password.com/additional-browsers/ の Windows 手順を撮影）
# - /assets/1password-browser-extension-app-browser-settings.webp（2026-12-10 に Windows 版 1Password アプリの「設定 › ブラウザ」を撮影。ユーザー名は伏せ字に塗り替え済み）
# - /assets/1password-browser-extension-support-windows-registry.webp（2026-12-10 に公式ヘルプ https://support.1password.com/connect-1password-browser-app/ の If you're using a Windows PC 節を撮影）
slug: 1password-browser-extension
title: 1Passwordの拡張機能が毎回パスワードを聞く時の直し方
description: 1Passwordの拡張機能が毎回パスワードを聞く時は、デスクトップアプリとの連携設定で直せます。ChromeやSafariでの確認手順、追加ブラウザの登録方法、注意点まで解説します。
eyebrow: 困った時の直し方
answer: 1Passwordのブラウザ拡張機能が毎回アカウントパスワードを聞くのは、デスクトップアプリと連携できていないためです。1Passwordアプリ側の「設定 › ブラウザ」と拡張機能側の設定で連携を有効にし、ブラウザを再起動すると、1Passwordアプリのロックを解除すれば拡張機能も一緒に開き、Windows Hello・Touch IDでの解除も使えるようになります（PCのロック解除と一緒に開く設定は、アプリ側で「デバイスによるロック解除」をオンにした場合の働きです）。対応一覧に無いブラウザを使う場合は、アプリの「ブラウザを追加する」から実行ファイルを登録します。
published: 2026-12-10
checked: 2026-12-11
pr: true
image: /assets/1password-browser-extension-ogp.webp
sources:
  - title: If the 1Password browser extension doesn’t unlock when you unlock the 1Password app | 1Password Support
    url: https://support.1password.com/connect-1password-browser-app/
  - title: Connect additional browsers to the 1Password app | 1Password Support
    url: https://support.1password.com/additional-browsers/
  - title: About the security of the 1Password app and browser extension connection | 1Password Support
    url: https://support.1password.com/1password-browser-connection-security/
  - title: Manage your unlock and auto-lock settings in 1Password | 1Password Support
    url: https://support.1password.com/unlock-auto-lock/
  - title: Set up and use Windows Hello to unlock 1Password | 1Password Support
    url: https://support.1password.com/windows-hello/
  - title: System requirements for 1Password | 1Password Support
    url: https://support.1password.com/system-requirements/
  - title: NativeHostsExecutablesLaunchDirectly | Microsoft Learn
    url: https://learn.microsoft.com/deployedge/microsoft-edge-browser-policies/nativehostsexecutableslaunchdirectly
---

[1Password](https://1password.com/)のブラウザ拡張機能を開くたびにアカウントパスワードの入力を求められると、ログインのたびに手が止まります。Chrome以外のブラウザやAI用ブラウザを追加した場面では、そもそも自動入力が連動しないこともあります。

私も以前はAI向けブラウザで拡張機能に直接サインインする運用をしており、デスクトップアプリとの連携は使っていませんでした。2026年12月にアプリ側の設定を見直して実行ファイルを登録したところ、1Passwordアプリをパスワードで1回開けば、拡張機能ごとにパスワードを打ち直さなくても一緒に開くようになりました。この記事では、2026年12月10日時点で確認した1Password公式サポート（英語版のみ、以下「公式ヘルプ」）の手順と、実際に試した範囲の記録・注意点を分けて整理します。

## 1Passwordの拡張機能がデスクトップアプリとつながっているか確かめる

1Passwordのブラウザ拡張機能は、PCの1Passwordアプリ（Windows・Mac・Linux版）と**接続できます**。つながると、アカウント情報と暗号化鍵がこの接続でやり取りされ、保管庫とロック状態が共有されます。アプリを生体認証（Windows Hello・Touch ID）で解除している場合は、拡張機能も生体認証で解除できます。

逆に、拡張機能だけでサインインしている場合や接続が切れている場合は、拡張機能単体で毎回ロック解除やアカウントパスワードの入力が必要になります。まずは現在の接続状態を、次の手順で確かめてみてください。

1. デスクトップ版の[1Passwordアプリ](https://1password.com/downloads/)を開き、ロックを解除する
2. ブラウザのツールバーにある1Password拡張機能のアイコンをクリックする
3. 拡張機能も同時にロック解除されていれば連携済み、改めてパスワード入力を求められる場合は未連携です

未連携だった場合は、使用しているブラウザが標準の対応ブラウザに含まれているかを確認します。公式ヘルプの動作要件および接続トラブルの案内（2026年12月10日に確認）で挙げられている標準対応ブラウザは次のとおりです。

| ブラウザ | 要件（1Password拡張機能） | 備考 |
|---|---|---|
| Google Chrome | 140以降 | 標準でアプリと自動接続 |
| Firefox | 140以降 | 標準でアプリと自動接続 |
| Microsoft Edge | 140以降 | 標準でアプリと自動接続 |
| Brave | 1.82.0以降 | 標準でアプリと自動接続 |
| Safari | 18.6以降（macOS Ventura 13以降） | Macのみ。アプリ無しでもTouch ID解除に対応 |

追加ブラウザのヘルプでは、これらに加えてArcも標準で接続するブラウザに挙げられています。

また、公式ヘルプでは設定を触る前に、1Passwordアプリ・1Password拡張機能・ブラウザのすべてが最新バージョンかどうかも確認するよう案内されています。古いバージョンのままだと連携機能が安定して動かないことがあるため、先に更新を済ませておくと切り分けがしやすくなります。

## つながっていない時の直し方：アプリと拡張機能の2か所をオンにする

標準対応のブラウザを使っているのに毎回パスワードを聞かれる時は、1Passwordデスクトップアプリ側とブラウザ拡張機能側の両方で連携設定がオンになっているかを確認します。公式ヘルプは英語（English）のみのため、アプリ側の項目名は2026年12月10日に日本語版アプリの画面で確かめた表記（システムトレイの `Quit` を除く、括弧内に英語表記）で、拡張機能側の項目名は公式ヘルプの英語表記で記載しています。

![1Password公式ヘルプの「Check your settings」の案内。左に1Passwordデスクトップアプリ側、右に1Passwordブラウザ拡張機能側の設定手順が並んでいる](/assets/1password-browser-extension-support-settings.webp)

### 1Passwordデスクトップアプリ側の手順

1. 1Passwordアプリを開いてロックを解除する
2. 左上のアカウント名の横にあるメニューから「設定……」（`Settings`）を開き、別ウィンドウで開いた設定画面の左メニューから「ブラウザ」（`Browser`）を選ぶ
3. 「ブラウザで1Passwordに接続する」（`Connect with 1Password in the browser`）にチェックが入っているか確かめる
4. メニューバーまたはシステムトレイの1Passwordアイコンを右クリックして `Quit`（終了）を選び、1Passwordアプリを開き直す

### ブラウザ拡張機能側の手順

1. ブラウザのツールバーから1Passwordのアイコンをクリックし、ロックを解除する
2. ポップアップ左上のアカウントメニューを選択し、`Settings`（設定）を開く
3. `General`（一般）を選び、`Integrate this extension with the 1Password desktop app`（デスクトップアプリ連携の項目）をオンにする
4. ブラウザを完全に終了して再起動する

なお、拡張機能の `Settings` › `Security & privacy`（セキュリティとプライバシー）には、PCの操作が無い状態が続いた時の自動ロック時間やスリープ時のロック設定も用意されています。ブラウザを終了すると拡張機能側は常にロックされる仕様です。

また、Windows環境でWindows HelloやPCのロック解除と連動して開きたい場合は、アプリ側の「設定 › セキュリティ」（`Settings` › `Security`）にある「Windows Helloでロックを解除する」（`Unlock using Windows Hello`）や、アプリやデバイスを再起動してもWindows Helloでロック解除できるようにする「デバイスのTrusted Platform Moduleを使用してロックを解除する」（`Use your device’s Trusted Platform Module to unlock`）も関係します。自動ロックの欄には「デバイスのロックまたはスリープ時にロックする」「デバイスが次の時間、アイドル状態になるとロックする：」といった項目も並びます。私の環境では、以前はWindows Helloを設定し直して解除していた時期がありますが、なぜかパスキーがうまく使えなくなることがあり、今はWindows Helloを外しています。なお、PCのロックを解除すると1Passwordも自動で開く「デバイスによるロック解除」（`Unlock with device`）も、TPMの設定と同時にオンにできなかったためオフのままにしています。

Mac（macOS Ventura以降）を使っている場合は、Macの `System Settings` › `General` › `Login Items & Extensions`（システム設定 › 一般 › ログイン項目と拡張機能）のバックグラウンド動作で1Passwordが許可されているかも確認してください。

## 一覧に無いブラウザは「ブラウザを追加する」で実行ファイルを足す

ChromeやEdgeなどの主要ブラウザではなく、VivaldiやAI向けブラウザなど標準一覧に無いブラウザを使っている場合、拡張機能を入れてもデスクトップアプリは自動では接続してくれません。Windows環境およびMac環境では、1Passwordアプリ側でそのブラウザを明示的に許可する必要があります。

公式ヘルプ（[Connect additional browsers to the 1Password app](https://support.1password.com/additional-browsers/)）によると、追加機能を使う前提条件は次の2点です。

- Mac・Windows・Linux向けの1Passwordアプリを使っていること
- ChromeウェブストアまたはFirefoxアドオンサイトから1Password拡張機能をインストールできるブラウザであること

![1Password公式ヘルプの「Connect an additional browser to 1Password」のWindows向け手順。設定のBrowserからAdd Browserを選び、実行ファイルを指定する図が載っている](/assets/1password-browser-extension-support-additional-browsers.webp)

Windows版での登録手順は次のとおりです（Macの場合は「アプリケーション」フォルダ内でAppleのコード署名があるアプリを選択します）。

1. 1Passwordアプリを開いてロックを解除する
2. 左上のアカウント名の横にあるメニューから「設定……」（`Settings`）を開き、左メニューから「ブラウザ」（`Browser`）を選ぶ
3. 「追加ブラウザに接続する」（`Connect to additional browsers`）の下にある「ブラウザを追加する」（`Add Browser`）を押す
4. 追加したいブラウザの実行ファイル（Windowsではコード署名済み、または管理者権限で `C:\Program Files` にシステム全体向けにインストールされた実行ファイル）を選ぶ

公式の解説では、「追加ブラウザに接続する」（`Connect to additional browsers`）の画面例としてWaterfoxやOperaの `.exe` ファイルを指定する図が掲載されています。Linuxの場合は `/etc/1password/custom_allowed_browsers` ファイルにバイナリ名を追記して1Passwordアプリを再起動する手順が案内されています。

### 実例：AI用ブラウザのego liteとOrcaを連携させた記録

私は、AIにも操作を任せられるブラウザ「[ego lite](https://lite.ego.app/ja)」と、[Orca](https://orca.dev/)の内蔵ブラウザを使っています。

2026年10月にOrcaの実験機能からChromeウェブストア経由で1Password拡張機能を入れた当初は、Windowsではアプリとの連携が未検証とされていたため使わず、拡張機能に直接サインインして使っていました。その後、2026年12月6日夜から7日にかけて設定を見直し、1Passwordアプリの「設定 › ブラウザ › ブラウザを追加する」から次の2つの実行ファイルを登録しました。

- **ego (lite)**：`C:\Program Files\Citro Labs\ego lite\Application\ego.exe`
- **Orca**：`C:\Users\<ユーザー名>\AppData\Local\Programs\orca\Orca.exe`（署名：SignPath Foundation）

![Windows版1Passwordアプリの「設定 › ブラウザ」画面。「ブラウザで1Passwordに接続する」がオンになっており、「追加ブラウザに接続する」の一覧にego (lite)とOrcaの実行ファイルが登録されている（2026年12月10日撮影）](/assets/1password-browser-extension-app-browser-settings.webp)

Orcaを追加した際には、1Password側から「ブラウザ Orca に 1Password へのアクセスを許可する」という認証画面が表示され、マスターパスワードの入力を求められました。この認証を通したあとPCを再起動すると、ego lite・Orcaともにアプリ側のロック解除に合わせて拡張機能も開く状態を確認できました（Windows Helloを外した今は、PCへログインしたあと1Passwordアプリをアカウントパスワードで1回開けば、拡張機能ごとにパスワードを入れ直さずに済みます）。

このように、標準一覧に載っていないChromium系ブラウザであっても、公式の条件（コード署名済み、または管理者権限で `C:\Program Files` にシステム全体向けにインストールされていること）を満たす実行ファイルを登録すれば、毎回アカウントパスワードを打ち直す手間を減らせます。

## 拡張機能とアプリをつなぐ時の代償と注意点

デスクトップアプリとブラウザをつなぐと快適になる反面、運用上のリスクも増えます。公式ヘルプの「重要」（Important）および接続セキュリティの解説でも、この点は明確に警告されています。

- 追加したブラウザは、1Passwordアプリがロック解除されている間、自動入力や保存のために保存済みデータへ全面的にアクセスできるようになる
- 1Passwordは非対応ブラウザ側のセキュリティやポリシーを保証できない
- ブラウザ自体にはマルウェアやデバッグツール、不正な拡張機能による制御を完全に防ぐ仕組みが無く、アプリ解除中は画面に表示が出ていなくても情報へ届くおそれがある

私の環境でも、ego liteやOrcaをアプリ連携に切り替えたことで、**1Passwordアプリのロックが解除されている間は、AIが操作するブラウザの拡張機能からも保管庫全体の情報に届く状態**になりました。

便利だからと仕事用・個人用のすべての保管庫を開放したままAIにブラウザ操作を任せると、意図しない画面でパスワードや認証情報を読み取られるおそれがあります。AI操作用のブラウザをつなぐ場合は、信頼できる開発元のブラウザかどうかを確かめたうえで、ロックする時間を短めに設定したり、操作中はどのアカウントや保管庫が見えているかを意識したりするなど、安全に管理する運用が必要です。

## それでも直らない時：Windowsのレジストリ設定と会社のPCポリシー

標準対応ブラウザを使い、アプリ側・拡張機能側の両方とも連携をオンにして再起動してもつながらない時は、ブラウザとアプリが通信する「ネイティブメッセージング」（Native Messaging）がOSや組織の制限で止まっている可能性があります。公式ヘルプでは、Windows向けの対処と組織管理PCでの確認方法が案内されています。

![1Password公式ヘルプの「If you’re using a Windows PC」の節。レジストリエディターでNativeHostsExecutablesLaunchDirectlyを設定する手順が記載されている](/assets/1password-browser-extension-support-windows-registry.webp)

### Windowsでレジストリのポリシーを設定する方法

Windows版1Passwordがブラウザ拡張機能と接続できない場合、公式ヘルプではレジストリエディターで `NativeHostsExecutablesLaunchDirectly` を有効にする手順が挙げられています（Microsoft LearnのEdgeポリシー解説によると、ブラウザがネイティブメッセージングホストの実行ファイルを `cmd.exe` を介さず直接起動するように強制する設定です）。

**注意**：レジストリの編集はWindowsの設定を直接書き換える作業です。誤ったキーを変更・削除するとブラウザやOSの動作に支障が出ることがあるため、操作前に該当キーをエクスポートして控えを取ったうえで、手順どおりの位置だけを変更してください。会社のPCで権限が無い場合は、無理に触らずIT管理者に相談してください。

1. スタートメニューを開いて `Registry Editor`（レジストリ エディター / `regedit`）と入力し、Enterキーを押す
2. 使っているブラウザに合わせて、Chromeは `Computer\HKEY_LOCAL_MACHINE\SOFTWARE\Policies\Google\Chrome`、Edgeは `Computer\HKEY_LOCAL_MACHINE\SOFTWARE\Policies\Microsoft\Edge`、Braveは `Computer\HKEY_LOCAL_MACHINE\SOFTWARE\Policies\BraveSoftware\Brave` へ移動する（`Policies` の下にブラウザ名のキーが無い場合は `Edit` › `New` › `Key`（編集 › 新規 › キー）で作成する）
3. ブラウザのキーの中で `Edit` › `New` › `DWORD (32-bit) Value`（編集 › 新規 › DWORD (32ビット) 値）を選ぶ
4. 名前に `NativeHostsExecutablesLaunchDirectly` と入力する
5. 作成した値をダブルクリック（または `Edit` › `Modify`）して値のデータに `1` を入力し、`OK` を押す
6. ブラウザを再起動する

### 会社や組織が管理しているPCでの確認方法

職場のPCなどIT部門が管理している端末では、組織のポリシーによって拡張機能とローカルアプリの通信自体が禁止されている場合があります。公式ヘルプの案内どおり、ブラウザのアドレスバーに次のいずれかを入力してポリシー一覧を開いてみてください。

- Chrome：`chrome://policy`
- Edge：`edge://policy`
- Brave：`brave://policy`

画面右上のポリシー検索欄に `NativeMessagingUserLevelHosts` を入力し、値が `false` と表示されている場合は、このポリシーが変更されない限り1Passwordの拡張機能とデスクトップアプリは連携できません。個人では変更できない設定のため、IT管理部門へ許可を依頼する必要があります。

それでも解決しない時は、ブラウザで診断レポート（diagnostics report）を作成し、問題の説明と一緒に1Passwordのサポートへ問い合わせてください。

## よくある質問

### ブラウザ拡張機能だけで使っても問題ありませんか？

拡張機能単体でもパスワードの保存・自動入力・生成などの基本機能は使えます。ただし、デスクトップアプリと連携しない場合は、ブラウザを閉じるたびにアカウントパスワードを手入力してロック解除する必要があります。Windows HelloやTouch IDによる手軽なロック解除を使いたい場合は、デスクトップアプリとの併用と連携設定が必要です（MacのSafariは、アプリが無くてもTouch IDで解除できます）。

### FirefoxやBraveなどChrome以外のブラウザでも同じ直し方で直りますか？

はい、Firefox・Edge・Brave・Safari（Mac）・Arcはいずれも公式で標準対応しているため、アプリ側と拡張機能側の2か所の連携設定とブラウザの再起動で解消が見込めます。Windowsのレジストリ対処（`NativeHostsExecutablesLaunchDirectly`）は、公式ヘルプではChrome・Edge・Braveの3つが対象として記載されています。

### 拡張機能の連携を切ったあと、また毎回パスワードを聞かれるように戻せますか？

戻せます。AI用ブラウザだけ連携を止めたい時は、1Passwordアプリの「設定 › ブラウザ」（`Settings` › `Browser`）の「追加ブラウザに接続する」で、追加したブラウザの横にある削除ボタン（−）を押します（「ブラウザで1Passwordに接続する」のチェックを外すと、標準対応のブラウザを含めすべての連携が切れます）。また、アプリのロックをこまめに掛けるか、ロックまでの時間を短くしておく方法も有効です。

### マスターパスワードを何度も入力せず安全に使い続けるコツはありますか？

WindowsならWindows Hello（顔認証や指紋認証）とTPMを使ったロック解除を設定しておくと、PCを再起動した後も、パスワードを打たずにWindows Helloで開けます（ただし、設定した間隔ごとにアカウントパスワードの確認が求められるほか、顔や指紋が認識されない時にも入力が必要です）。MacならTouch IDが使えます。なお、職場や家族と共用している端末では自動ロックの時間を短くし、離席時は必ずロックする運用にしてください。

## まとめ

- **原因**：拡張機能が毎回パスワードを聞くのは、デスクトップアプリと未連携のため
- **基本の直し方**：アプリ側の「設定 › ブラウザ」（「ブラウザで1Passwordに接続する」）と拡張機能側の `Settings` › `General`（一般）で連携をオンにし、ブラウザを再起動する
- **非対応ブラウザ**：アプリの「ブラウザを追加する」から実行ファイルを登録すれば、AI用ブラウザなどでもアプリ側のロック解除や生体認証と連動して解除できる（ただしアプリ解除中は保管庫全体へ届く点に注意）
- **Windowsや職場PCで直らない時**：レジストリの `NativeHostsExecutablesLaunchDirectly` を確認し、職場PCなら `chrome://policy` 等で `NativeMessagingUserLevelHosts` が `false` になっていないか調べる

まずは1Passwordデスクトップアプリを開いた状態で拡張機能をクリックし、連携が切れていないか確かめるところから始めてみてください。

## 次に読む

1Passwordの初期導入やBitwardenからの乗り換え手順、Windows Helloの顔認証でつまずいた時の対処は、[Bitwardenから1Passwordへ移行する手順｜パスキーはiPhone転送で移せる](https://ai-navigator.dev/articles/bitwarden-to-1password)に実体験ベースでまとめています。

パスワード管理やAIツールの業務組み込みを順序立てて学びたい方は、今後まとめるAI独学ロードマップの記事もあわせてご覧ください。

1Passwordは、公式サイトのほか、ソースネクストでも販売されています。

PR｜下のリンクから購入すると、運営者に紹介料が入ります。

- [1Password（ソースネクストの商品ページ）](https://px.a8.net/svt/ejp?a8mat=4BIOXW+5OT5NE+46SM+BW8O2&a8ejpredirect=https%3A%2F%2Fwww.sourcenext.com%2Fproduct%2F1password%2F)

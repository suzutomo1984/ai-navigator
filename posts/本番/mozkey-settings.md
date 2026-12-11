---
# タイトル案:
# 1. Mozkeyの設定｜日本語入力IMEの入れ方とライブ変換・Zenz・辞書の見直し（採用）
# 2. Mozkeyの設定方法｜Windowsへの導入から最初に見直す変換・辞書・通信の確認まで
# 3. Mozkeyの入れ方と設定ガイド｜「Mozc」表示の見分け方とライブ変換・辞書の調整
#
# 読者の悩み1文:
# 話題のMozkeyを入れたのに入力方法の一覧に見当たらない・設定画面やユーザー辞書の開き方が分からない・PCの外に入力が送られないか不安で、最初に何をどう設定すればいいか知りたい。
#
# 狙う語:
# 主: mozkey 設定（キーワードプランナー 平均月30・2026年11月は390／パスカル 難易度2.0） / 関連: mozkey（月1,300・11月9,900）、mozkey 使い方（11月90）
#
# 画像:
# - /assets/mozkey-settings-official-top.webp（2026-12-10 に Playwright で Mozkey 公式サイトのトップ画面を撮影）
# - /assets/mozkey-settings-download.webp（2026-12-10 に Playwright で公式サイトの OS 別ダウンロード欄を撮影）
# - /assets/mozkey-settings-github-release.webp（2026-12-10 に Playwright で GitHub Releases v1.3.0 ページを撮影）
# - /assets/mozkey-settings-smartscreen.webp（2026-12-10 に CUA で Mozkey v1.3.0 MSI 実行時の SmartScreen 画面を撮影）
# - /assets/mozkey-settings-winspace.webp（2026-12-10 に CUA で Win + Space の「キーボード レイアウト」一覧を撮影）
# - /assets/mozkey-settings-config-input-support.webp（2026-12-10 に CUA で「Mozkey プロパティ」の入力補助タブを撮影）
# - /assets/mozkey-settings-live-conversion.webp（2026-12-10 に CUA で Mozkey 1.2.0 メモ帳でのライブ変換の様子を録画・下の打鍵キー帯は後付け）
# - /assets/mozkey-settings-word-register.webp（2026-12-10 に CUA で「Mozkey 単語登録」画面を撮影）
# - /assets/mozkey-settings-offline.webp（2026-12-10 に Playwright で公式サイトのオフライン設計の説明欄を撮影）
slug: mozkey-settings
title: Mozkeyの設定｜日本語入力IMEの入れ方とライブ変換・Zenz・辞書の見直し
description: ローカルAIで文脈補正できる日本語入力IME「Mozkey」のWindows向け設定と入れ方を解説。Win+Spaceで一覧に見当たらない時の確認、最初に見直すライブ変換・Zenz・句読点の単打確定・既定IMEの設定、辞書ツールと通信の確認、手動更新をまとめます。
eyebrow: AI実録
answer: MozkeyをWindowsに入れたら、公式案内どおりWin+Spaceから「Mozkey」を選びます（筆者のv1.2.0環境も「Mozkey」表示。v1.0.0導入時は「Mozc」と出たため、無ければMozcも探します）。見直す設定は「入力補助」タブのライブ変換（初期値228ms）・Zenz補正（700ms）・ルビ・単打確定（v1.2.0以降はOFF）と「その他」タブの既定IMEです。推論はPC内で完結し、更新はGitHubから手動で行います。
published: 2026-12-10
checked: 2026-12-11
pr: false
image: /assets/mozkey-settings-ogp.webp
sources:
  - title: Mozkey（もずきー）公式サイト | koyasi777
    url: https://koyasi777.com/mozkey/
  - title: koyasi777/mozkey（README） | GitHub
    url: https://github.com/koyasi777/mozkey
  - title: Mozkey Releases（v1.0.0〜v1.3.0 リリースノート） | GitHub
    url: https://github.com/koyasi777/mozkey/releases
  - title: Secure Offline Guarantee（オフライン動作の設計と制限） | koyasi777/mozkey
    url: https://github.com/koyasi777/mozkey/blob/main/docs/security/offline_guarantee.md
  - title: About Branding（Google 日本語入力と Mozc の違い） | koyasi777/mozkey
    url: https://github.com/koyasi777/mozkey/blob/main/docs/about_branding.md
  - title: Security Policy | koyasi777/mozkey
    url: https://github.com/koyasi777/mozkey/blob/main/SECURITY.md
  - title: Code Signing Policy | koyasi777/mozkey
    url: https://github.com/koyasi777/mozkey/blob/main/CODE_SIGNING_POLICY.md
  - title: Third-party notices | koyasi777/mozkey
    url: https://github.com/koyasi777/mozkey/blob/main/THIRD_PARTY_NOTICES.md
  - title: config.proto（v1.3.0 タグ） | koyasi777/mozkey
    url: https://github.com/koyasi777/mozkey/blob/v1.3.0/src/protocol/config.proto
---

日本語入力IME「**[Mozkey（もずきー）](https://koyasi777.com/mozkey/)**」をWindowsに入れたのに一覧に見当たらない、設定画面や辞書の開き方が分からない、入力がPCの外に送られないか不安——そんな疑問に答える導入・設定ガイドです。

私は2026年11月18日に仕事用のWindows PCへ導入し、12月7日にv1.2.0へ手動更新して使っています（12月10日に最新**v1.3.0**が公開）。公式情報（2026年12月10日確認）と実体験でまとめます。

## Mozkeyとは？設定の前に知っておきたい特徴と違い

![Mozkey公式サイトのトップ画面。v1.3.0のWindows x64版ダウンロードボタンと、ライブ変換・AI文脈補正・自分好みに調整できる3つの特徴が並ぶ（2026年12月10日撮影）](/assets/mozkey-settings-official-top.webp)

### Mozcがもと・ZenzによるAI文脈補正とライブ変換

**Mozkey**は、koyasi777氏が公開しているオープンソースの日本語入力ソフトです。Google日本語入力のOSS版**Mozc**をベースに、Spaceキーを押さずに変換する**ライブ変換**と、ローカルAIの**Zenz**による文脈補正の機能を備えています。句読点・記号の単打確定や外観調整、打鍵音、論理配列にも対応し、推論はPC内だけで完結します（配布環境はWindows x64 / ARM64とmacOS Universal）。

### Google日本語入力・Mozcとの違い

READMEのとおり、Google日本語入力やgoogle/mozcの公式配布物ではありません。About BrandingとREADMEに記載がある項目を比べると次のとおりです。

| 比べる点 | Google日本語入力 | Mozc（OSS版） | Mozkey（非公式フォーク） |
|---|---|---|---|
| 配布形態 | バイナリ | ソースコード | インストーラー（GitHub） |
| 対象環境 | Win / macOS / Android / ChromeOS | Linux / Win / macOS / Android | Win（x64・ARM64）/ macOS |
| 統計・クラッシュ報告 | オプトイン（dev版有効） | なし | なし（無効化） |
| 自動更新 | あり（Google Update） | なし | なし（オフライン重視） |

なおREADMEでは、Mozcとの互換性のため一部の内部ファイル名・パス・識別子に`mozc` / `Mozc`名が残ると説明しています。

## Windowsに入れる手順と「一覧に見当たらない」時の確認

### インストーラーの入手先（公式サイトとGitHub Releases）

[Mozkey公式サイト](https://koyasi777.com/mozkey/)か[GitHub Releases](https://github.com/koyasi777/mozkey/releases)のAssetsから、Windows 64bitなら`Mozkey_vX.Y.Z_windows_x64.msi`（ARM64なら`arm64`）を選びます。

![Mozkey公式サイトのOS別ダウンロード欄。お使いの環境向けとしてWindows x64のv1.3.0が表示され、各カード下にSHA-256の表示欄がある（2026年12月10日撮影）](/assets/mozkey-settings-download.webp)

公式サイトをJavaScriptなしで開くと、埋め込まれた古い版の案内が出ることがあります。私は11月18日にその表示で`v1.0.0`（約109MB）を入れ、11月11日公開の`v1.1.0`へ入れ直しました。ブラウザで公式サイト下部を見るか、GitHub Releasesを開いて`SHA256SUMS.txt`と照合すると確実です。

```powershell
Get-FileHash "C:\Users\<ユーザー名>\Downloads\Mozkey_v1.3.0_windows_x64.msi" -Algorithm SHA256
```

![GitHub ReleasesのMozkey v1.3.0ページ（Latest表示とリリースノートの冒頭。2026年12月10日撮影）](/assets/mozkey-settings-github-release.webp)

### SmartScreenの警告が出た時の進み方

Windows向けMSIは未署名のため、実行時に「Windows によって PC が保護されました」と表示されることがあります（Code Signing PolicyによるとSignPath Foundationへ申請準備中）。v1.3.0のMSIを開いた時も、次のSmartScreen画面が出ました。

![Microsoft Defender SmartScreenの警告で「詳細情報」を開いた画面。アプリにMozkey_v1.3.0_windows_x64.msi、発行元に不明な発行元と「実行」「実行しない」ボタンが出ている（2026年12月10日撮影）](/assets/mozkey-settings-smartscreen.webp)

READMEの注意どおり、SmartScreenやDefender全体は無効化しないでください。正規の配布元から落としてSHA-256を確認できた場合だけ、**「詳細情報」→アプリ名確認→「実行」**で進みます。

### 導入後に一覧で見当たらない時の確認（「Mozkey」と「Mozc」）

公式READMEでは、`Win + Space`やタスクバーの入力切り替えから**「Mozkey」**を選び、出なければ再サインインまたは再起動後に確認するよう案内されています。

私のv1.2.0環境で2026年12月10日に`Win + Space`（「キーボード レイアウト」）を開いた時も、公式どおり「**日本語 / Mozkey**」と表示されました（ほかに「日本語 / Copilot Keyboard」「日本語 / Microsoft IME」）。

![Windowsの「キーボード レイアウト」（Win + Space）一覧の上の部分。「日本語 / Mozkey」と「日本語 / Copilot Keyboard」が並んでいる（2026年12月10日撮影）](/assets/mozkey-settings-winspace.webp)

一方、11月18日にv1.0.0を入れた時の記録では、一覧に「Mozkey」ではなく「**Mozc**」と出ていました（インストール先も`C:\Program Files (x86)\Mozc`）。版や環境で違う可能性もあるため、まず「Mozkey」を探し、無ければ「Mozc」も確認し、どちらも無ければ再サインインか再起動を試します。

## 最初に見直すMozkeyの設定（プロパティ・ライブ変換・句読点・既定のIME）

### プロパティ（設定画面）の開き方

設定画面「**Mozkey プロパティ**」は、次のコマンドで開けます（2026年11月20日確認）。

```powershell
& "C:\Program Files (x86)\Mozc\mozc_tool.exe" --mode=config_dialog
```

タスクバーのIMEアイコン右クリックはMozc標準の開き方です（コマンド起動のみ確認。v1.2.0ではIME無効時の右クリックも改善）。画面は「一般」「辞書」「入力補助」「入力外観」「サジェスト」「プライバシー」「その他」の7タブです。

![「Mozkey プロパティ」の「入力補助」タブ。単打確定はOFF、ライブ変換はON（228 ms・2文字）、Zenzライブ補正はON（700 ms）で、ルビ表示は筆者の環境ではOFFになっている（2026年12月10日撮影）](/assets/mozkey-settings-config-input-support.webp)

上の画面では「ライブ変換中にルビ表示を出す」が筆者の環境ではOFFになっていますが、v1.2.0以降の初期値はONです。

### 入力補助タブ：ライブ変換とZenzライブ補正の遅延・ルビ表示

変換のタイミングは「**入力補助**」タブで調整します。公式のREADMEとソース（`config.proto`等）で確認した初期値（v1.2.0〜v1.3.0）は次のとおりです。

| 設定項目 | 初期値（v1.2.0以降） | 見直しの目安 |
|---|---|---|
| ライブ変換を有効にする | ON | 自動変換を止めたい時はOFF |
| ライブ変換の遅延 | 228 ms（0〜1000 ms） | ちらつく時は長めに（0 msで即時） |
| ライブ変換開始の最小文字数 | 2 文字 | 初期値の2文字は、1文字の助詞の誤変換を避けるため（README） |
| ライブ変換中にルビ表示を出す | ON（v1.1.0はOFF） | 読みの重なりが邪魔ならOFF |
| Zenz ライブ補正を有効にする | ON | ローカルAI補正（OFFでも手動実行は可） |
| Zenz 補正開始の遅延 | 700 ms（0〜5000 ms） | 待ち時間を縮めたい時に短く調整 |
| Zenz 補正開始の最小文字数 | 2 文字（2〜20 文字） | 短文に補正をかけないなら増やす |
| Zenz 補正結果が返るまでライブ変換結果（Mozc）を表示しない | OFF（上限 250 ms） | 結果が書き換わるちらつきを減らしたい時の任意設定 |

入力中にすぐ切り替えたい時は「`こまんど`」の変換候補から個別にON/OFFできます。「厳密な読み保持（実験的）」（初期値OFF）と「Zenz による絵文字変換を抑制する」（初期値ON）も同タブにあります。

![メモ帳でローマ字を打つと、変換キーを押さなくても「今日は会議の資料を作ります」まで漢字まじりに変わっていく様子（Mozkey 1.2.0・2026年12月10日記録）](/assets/mozkey-settings-live-conversion.webp)

変換キーを押さずにローマ字を打ち続けるだけで、確定前の文字が「今日は会議の資料を作ります」まで漢字まじりに変わっていき、最後にEnterで確定します。途中で一時的に別の漢字（「海」「開銀」など）になることがあり、打ち進めると直っていきます。Mozkey 1.2.0のメモ帳での表示例です（下の「打ったキー：」の帯は後から追記）。

### 入力補助タブ：句読点・記号の単打確定と句読点変換

「`、`や`。`を打った瞬間に確定される」動きは「**句読点・記号の単打確定を有効にする**」で決まります。v1.1.0までは初期値ONでしたが、意図しない確定や誤送信を防ぐため、**v1.2.0からは初期値OFF**になりました（旧版からの引き継ぎ環境は元の設定が残る場合あり）。対象は初期状態で「`、。？！「」`」の6つです。ほかに「`・`」や丸括弧も選べ、数字直後の`.`や`,`は対象外です。「句読点変換を有効にする」はv1.2.0からライブ変換と排他になりました。

### その他タブ・一般・入力補助（打鍵音）・辞書：既定のIMEなどの調整

「**その他**」タブの「既定の IME」で「**Windows の既定 IME に設定**」を押すと、再起動後もMozkeyが標準で使われます（「以前の設定に戻す」で復元可。私は11月18日にPowerShellの`Set-WinDefaultInputMethodOverride`で設定しました）。

- **一般タブ**: キー設定（MS-IME風 / ATOK風 / カスタム）、ローマ字テーブルプリセット、v1.3.0の「論理配列（ローマ字）」（大西配列・Colemakなど）
- **入力補助タブ**: v1.3.0の打鍵音（初期値ON・Silent・音量25%。無音にするにはOFFか音量0%）
- **入力外観タブ**: 候補・サジェスト・ルビの配色（自動／ライト／ダーク／カスタム）、フォント、サイズ
- **辞書タブ**: 「変換確定直後の取り消しによる学習削除」（ON）、「英字表記辞書」（ON）、「外部辞書」（TSV・OFF）

## 単語登録とユーザー辞書の設定手順

### 辞書ツールと単語登録画面の開き方

Mozc標準の辞書ツールが入っています。私の環境では「**Mozkey 辞書ツール**」（`--mode=dictionary_tool`、11月18日確認）と1語登録の「**Mozkey 単語登録**」（`--mode=word_register_dialog`、12月10日確認）が開きました。v1.2.0からは辞書ツール内でライブ変換が自動で無効になります。

```powershell
& "C:\Program Files (x86)\Mozc\mozc_tool.exe" --mode=dictionary_tool
```

![「Mozkey 単語登録」画面。単語・よみ・品詞・登録先辞書の欄と「ユーザ辞書の編集...」「OK」「Cancel」ボタンが表示されている（2026年12月10日撮影）](/assets/mozkey-settings-word-register.webp)

### 単語の登録・Microsoft IMEからの取り込みとAI補正からの保護

「Mozkey 単語登録」は開いた時にクリップボードの文字が「単語」欄へ入ることがあり、登録先の「ユーザ辞書の編集...」からも一覧を開けます。11月18日に辞書ツールで登録した時は、「よみ」と「単語」を入れて閉じるだけで保存できました。「**管理**」メニューの「**Microsoft IME のユーザ辞書をインポート**」からMS-IMEの単語も取り込めます（昇格プロセスからは不可）。

ユーザー辞書の語はZenzの補正で書き換えられにくいよう保護されます。型番や定型文を一覧から引きたい時は、「辞書」タブの「外部辞書の設定…」でUTF-8のTSVを登録すると、通常は約3秒以内に変更が検出されて候補へ反映されます。

## つまずいた所と直し方（更新・通信・学習とバックアップ）

### 自動更新は無い：手動アップデートとデータのバックアップ手順

![Mozkey公式サイトの「あなたの入力は、あなたのもの。」の案内。オフライン動作重視のため、テレメトリ送信を無効化し自動更新機能も搭載していないと説明されている（2026年12月10日撮影）](/assets/mozkey-settings-offline.webp)

Mozkeyには**自動更新機能がありません**。12月7日に私がv1.1.0からv1.2.0へ上げた時は次の順で進めました。

1. `C:\Users\<ユーザー名>\AppData\LocalLow\Mozc`のユーザーデータ6ファイル（`user_dictionary.db`・`config1.db`・`segment.db`・`zenz_feedback.tsv`など）を別フォルダへ控える（リリースノートでも事前バックアップを推奨）
2. GitHub Releasesで`SHA256SUMS.txt`等とMSIのSHA-256を照合する
3. 古い版を消さずMSIを上書き実行する（私の時は終了コード`3010`で再起動後に完全反映。6ファイルと既定のIME設定はそのまま残りました）

導入済みの版は、アプリのアンインストール一覧では内部番号（v1.0.0は`101.0.0`）が出るため、`C:\Program Files (x86)\Mozc\mozc_tip64.dll`の製品バージョンで見ます。v1.3.0からは「`ばーじょん`」の変換候補でも公開版を確認できるようになりました。私は更新を見落とさないよう、週1回GitHub Releasesの最新を確認する仕組みをPCに入れています。

### PCの外に通信しない？オフライン設計と確認方法

公式設計書（Secure Offline Guarantee）によると、クラウド変換や統計送信は無効化され、Zenzの推論も`127.0.0.1`のローカル通信で完結します。Windows版インストーラーは、`mozc_server.exe`や`llama-server.exe`など7つの実行ファイルにWindowsファイアウォールの**送信ブロック**を追加します。

私もv1.0.0直後とv1.1.0再起動後に各1回確認し、待ち受け無し（v1.0.0）または`127.0.0.1`のみ・外部接続ゼロ（v1.1.0）でした。シークレットモードやパスワード欄では学習も止まります（ローカル保護にはBitLocker等が推奨）。

### 誤った補正・学習の戻し方と設定のバックアップ

- **Space（Zenz補正中）**: 確定せず元のMozc変換へ戻す
- **確定直後のBackspace / Ctrl+Z**: 直前の学習を削除（初期値ON）
- **Ctrl+Delete（Zenz補正中）**: その補正を手動ブロックしてMozc結果へ戻す
- **Ctrl+Delete（通常候補）**: 1回目で履歴削除、2回目で「非表示候補」へ登録

7文字未満の読みではZenzフィードバックを自動適用しない制限（初期値ON）も働きます。「Zenz 学習」は書き出し可能ですが、Mozcの変換履歴を別PCへ移せるかは未確認です。

## よくある質問

### Mozkeyを入れたのにWindowsの入力切替（Win + Space）に出てきません

公式READMEどおり、筆者のv1.2.0環境でも`Win + Space`の一覧には「**Mozkey**」と表示されます。ただ、v1.0.0を入れた時は「**Mozc**」と表示されたことがあったため、「Mozkey」が無ければ「Mozc」も探し、どちらも無ければ再サインインか再起動を試してください。

### Mozkeyは入力内容を外部のサーバーやAIに送信しますか？

通常の日本語入力とローカルZenz補正はPC内で完結します（Secure Offline Guarantee）。統計送信は無効で、Windows版は7つの実行ファイルに送信ブロックを入れます。ローカル辞書の保護にはBitLocker等が推奨されています。

### ライブ変換やZenzのAI補正をオフにしたり、反応を早くしたりできますか？

設定画面（`mozc_tool.exe --mode=config_dialog`）の「入力補助」タブで遅延やON/OFFを変えられます。「`こまんど`」変換での切り替えも可能です。

### 句読点（、や。）を打つと勝手に確定されてしまいます

「入力補助」タブの「句読点・記号の単打確定を有効にする」がONだと句読点で確定されます。v1.2.0以降は初期値OFFですが、旧版から上げた時にONのままならOFFにしてください。

### アップデートは自動ですか？ユーザー辞書や学習データは残りますか？

自動更新はありません。GitHub Releasesから新しいMSIを上書き実行します。v1.1.0→v1.2.0では6ファイルと既定IMEがそのまま残りました（事前のフォルダ退避推奨）。

## まとめ

- **入れ方と切り替え**: 公式サイト（JS表示）かGitHub Releasesで最新版とSHA-256を確認し、`Win + Space`で「Mozkey」（無ければ「Mozc」も確認し、再サインイン・再起動）を選ぶ
- **最初に見直す設定**: 「入力補助」タブのライブ変換・Zenz遅延・ルビ・単打確定（v1.2.0以降はOFF）と、「その他」タブの既定IMEを整える
- **辞書と更新**: `mozc_tool.exe --mode=dictionary_tool`で登録でき、更新時は設定フォルダを控えて手動で上書きする

まずは「入力補助」タブで反応を試してみてください。仕事やAIツールの整理は今後まとめるAI独学ロードマップの記事でも扱います。環境構築が不安なら、AIスクールの無料相談なども活用しながら進め方を確かめてみてください。

## 次に読む

- [Bitwardenから1Passwordへ移行する手順｜パスキーはiPhone転送で移せる](https://ai-navigator.dev/articles/bitwarden-to-1password)
- [Looker StudioのPDFダウンロードで数字が空白になる時の直し方](https://ai-navigator.dev/articles/looker-studio-pdf-blank)

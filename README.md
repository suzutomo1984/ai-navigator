# AI Navigator 手順書

AI Navigator は、AI と業務効率化のニュースを毎日2回自動で集めて載せるサイトです。
本番は https://ai-navigator.dev です（Cloudflare Pages が配信）。
コードはこのフォルダ（GitHub の `suzutomo1984/ai-navigator`、ブランチ `main`）にあります。
収集と配信の自動処理は、保管庫のリポジトリ（`suzutomo-organization/my-vault`）の GitHub Actions が動かします。
本番の中身は `suzutomo1984/ai-navigator` の `gh-pages` ブランチです。`main` に push しただけでは本番は変わりません。

**この手順書が正本です。** AI が守る約束事は [AGENTS.md](AGENTS.md) にあります。作業の前に両方を読んでください。

| やりたいこと | 読む節 |
|---|---|
| 記事（/articles/）を公開する | [① 記事を出す](#-記事を出す) |
| 公開した記事を Google に知らせる | [①-3 Google に知らせる](#1-3-google-に知らせる) |
| 見た目や動きを直す・手元で確かめる | [② サイトを直す](#-サイトを直す) |
| 直したものを本番に出す | [③ 本番に出す](#-本番に出す) |
| いつ何が自動で動くかを知る | [④ 自動の流れ](#-自動の流れ) |
| 本番が更新されない・表示がおかしい | [⑤ 困ったとき・落とし穴](#-困ったとき落とし穴) |

コマンドはすべて、この PC（Windows）の PowerShell で打つ前提です。
フォルダの場所は `C:\Users\suzuki.tomoya\Documents\Obsidian保管庫\ai-navigator` です（以下「このフォルダ」）。

---

## ① 記事を出す

記事は https://ai-navigator.dev/articles/ に並ぶ読み物です（2026-10-31 に1本目を公開）。
原稿の書き方は [posts/_README.md](posts/_README.md) にあります。**原稿の書き方はそちらが正本です。ここには写しません。**
`posts/_README.md` は友也向けの説明書です。KURO は中身を書き換えません。

### 1-1. 仕組み（KURO が知っておくこと）

- 原稿の置き場は2つです。公開する原稿は `posts/本番/<名前>.md`、まだ出さない原稿は `posts/準備中/<名前>.md` です（2026-12-12 に分けた）。名前が `_` で始まるファイルと `posts/_drafts/` は記事になりません。`posts/` 直下に置いた原稿は本番に出ず、警告が出ます。
- 準備中の原稿は git で追跡しません（`.gitignore` に `posts/準備中/` を入れてあり、`git add` しても入りません。公開するまで GitHub に出さない）。公開するときに `posts/本番/` へ移して commit します。
- `build_articles.py` が原稿から HTML を作ります。出力先は `articles/` です（git では追跡しない生成物）。
- 引数なしで動かすと、`本番/` と `準備中/` の両方を、下書きも含めて作ります。`sitemap.xml` と `llms.txt` には触りません。
- `--publish` を付けると、`posts/本番/` の中で公開日（`published:`）が今日（日本時間）以前の記事だけを作ります。`posts/準備中/` の原稿は日付に関係なく作りません。あわせて `sitemap.xml` と `llms.txt` に記事を書き足します。
- 次の原稿があると「警告:」を出します（止めません）: 準備中にあるのに `published:` が今日以前／本番にあるのに `published:` が空か未来。
- 同じ slug の原稿が2つあると、エラーで止まります（フォルダが違っても）。`--publish` で公開する記事が0本のとき（`posts/本番/` が無い、またはあっても公開日が来た原稿が無い）もエラーで止まります（0本で成功して本番の記事を消さないため。配信は前回の本番の記事ページと記事の索引を一組で戻します。④の手順 7）。
- **`--publish` は配信の自動処理（④）が本番で動かします。手元では打ちません。** 手元で打つと、git で追跡している `llms.txt` が書き換わります。
- 本番に出るのは、`posts/本番/` にあって `published:` が今日以前の記事だけです。未来の日付なら、その日の配信まで出ません。
- 写真は `assets/` に `.webp` で置きます。本文からは `/assets/<名前>.webp` で参照します。**配信は `assets/*.webp` しかコピーしません。** `.png` や `.jpg` は本番に出ません。
- 友也は `記事プレビュー.bat` で自分で原稿を直して確かめます（中身は `preview_articles.py`。下書きモードで作り直し、`http://127.0.0.1:8080/articles/` を開く）。

### 1-2. KURO がやる公開の作業

友也から「〇〇の記事を公開して」と言われたら、上から順にやります。

1. 原稿の頭の設定を確かめる。`slug`・`title`・`checked`・`published` が入っているか。`published` が今日以前か。
   ```powershell
   cd C:\Users\suzuki.tomoya\Documents\Obsidian保管庫\ai-navigator
   Select-String -Path posts\準備中\<名前>.md -Encoding UTF8 -Pattern '^(slug|title|published|checked):'
   ```
2. 本文が参照する写真が `assets/` に `.webp` であるか確かめる。
   ```powershell
   Select-String -Path posts\準備中\<名前>.md -Encoding UTF8 -Pattern '/assets/'
   ```
3. 手元で作れるか確かめる（下書きモード。`articles/` だけが変わる。準備中の原稿も作られる）。エラーが出たら、出た行を友也に伝えて止まる。
   ```powershell
   python build_articles.py
   ```
4. 友也に「この内容で本番に出してよいか」を聞き、**「OK」をもらう。**
5. 原稿を `posts/準備中/` から `posts/本番/` へ移し、原稿と写真だけを commit して push する。今いるブランチが `main` であることを先に確かめる。
   `posts/準備中/` は `.gitignore` 済みで git が追跡していないので、`git mv` ではなく `Move-Item` で移す。
   ```powershell
   git branch --show-current   # main と出ること
   Move-Item posts\準備中\<名前>.md posts\本番\<名前>.md
   python build_articles.py    # その原稿について「警告:」が出ないこと
   git status --short
   git add posts\本番\<名前>.md assets\<写真>.webp
   git commit -m "feat: 記事「<タイトル>」を公開"
   git push origin HEAD:main
   ```
6. [③ 本番に出す](#-本番に出す) の手順 4〜8 をやる（配信を走らせて、届いたかを確かめる）。
7. 本番で記事が出たことを確かめる。タイトルが原稿と同じなら届いている。
   ```powershell
   $nc = [DateTimeOffset]::Now.ToUnixTimeSeconds()
   $page = Invoke-WebRequest "https://ai-navigator.dev/articles/<slug>?nc=$nc" -UseBasicParsing
   [regex]::Match($page.Content, '<title>[^<]*</title>').Value
   ([regex]::Matches((Invoke-WebRequest "https://ai-navigator.dev/sitemap.xml?nc=$nc" -UseBasicParsing).Content, '<loc>[^<]*articles[^<]*</loc>')).Value
   ```
   存在しないパスは `404`（`404.html`）で返ります（2026-12-12 の SEO 直しを本番に出した後。それまでは `200` で TOP の HTML が返っていた）。それでも**状態コードだけでなく、タイトルで判断します。**
8. 次の「1-3. Google に知らせる」をやる。

### 1-3. Google に知らせる

記事が本番に出たら、2つのことをします。

**(1) サイトマップを送り直す（API で送れる）**

- Search Console API の `PUT /webmasters/v3/sites/{site}/sitemaps/{feed}` を使います。成功すると `204` が返ります（2026-10-31 実測。`.agents/memory/reference_agent_browser_usage.md`）。
- 鍵は GSC MCP の設定（`~/.claude.json` の `mcpServers.google-search-console.env`）にある `GOOGLE_CLIENT_ID`・`GOOGLE_CLIENT_SECRET`・`GOOGLE_REFRESH_TOKEN` です。この鍵には書き込みの権限が付いています。
- 鍵の値は画面にもファイルにも出しません。
- `{site}` は `sc-domain:ai-navigator.dev` です（ドメイン単位のプロパティ。2026-08-15 のメモリ `project_ai_navigator_domain_migration.md`）。
- `{feed}` はフルURL `https://ai-navigator.dev/sitemap.xml` です。ドメイン単位のプロパティでは、パスだけだと「サイトマップ アドレスが無効です」で弾かれます。

```powershell
# 2026-10-31 に KURO がこのまま走らせて 204 を確認
$cfg = (Get-Content "$HOME\.claude.json" -Raw | ConvertFrom-Json).mcpServers.'google-search-console'.env
$tok = Invoke-RestMethod -Method Post 'https://oauth2.googleapis.com/token' -Body @{
  client_id = $cfg.GOOGLE_CLIENT_ID; client_secret = $cfg.GOOGLE_CLIENT_SECRET
  refresh_token = $cfg.GOOGLE_REFRESH_TOKEN; grant_type = 'refresh_token' }
$site = [uri]::EscapeDataString('sc-domain:ai-navigator.dev')
$feed = [uri]::EscapeDataString('https://ai-navigator.dev/sitemap.xml')
$url  = "https://www.googleapis.com/webmasters/v3/sites/$site/sitemaps/$feed"
(Invoke-WebRequest -Method Put $url -Headers @{ Authorization = "Bearer $($tok.access_token)" } -UseBasicParsing).StatusCode   # 204 なら成功
(Invoke-RestMethod $url -Headers @{ Authorization = "Bearer $($tok.access_token)" }).lastSubmitted   # 送った時刻（UTC。日本時間は +9 時間）
```

**(2) 記事の URL の「インデックス登録をリクエスト」を押す（画面でしかできない）**

- この操作には API がありません。AI 用ブラウザ agent-browser の `kuro` セッションで、Search Console の画面から押します。
- `kuro` のプロファイルは Google（suzuki.tomoya@smart2j.com）にログイン済みです（2026-10-31）。
- **GSC MCP の `submit_url_for_indexing` は使いません。** これは別の API（Indexing API）で、このサイトでは失敗します。
- `/search-console/inspect?…` の直リンクは 404 になります。URL 検査の入力欄から入れます。

```powershell
$prof = 'C:\Users\suzuki.tomoya\.agent-browser\profiles\kuro'
# 2026-10-31 にこの URL で ai-navigator.dev のサマリーが開くことを確認
agent-browser --session kuro --profile $prof --headed open 'https://search.google.com/search-console?resource_id=sc-domain%3Aai-navigator.dev'
agent-browser --session kuro snapshot -i                 # 上部の「URL検査」入力欄の ref（@eNN）を探す
agent-browser --session kuro fill '@eNN' 'https://ai-navigator.dev/articles/<slug>'
agent-browser --session kuro press Enter
agent-browser --session kuro snapshot -i                 # 「インデックス登録をリクエスト」の ref を探す
agent-browser --session kuro click '@eNN'
```

- PowerShell では `@eNN` を引用符で囲みます。
- ログインが切れていたら、`--headed` の画面で友也にログインしてもらいます。パスワードは KURO が入れません。

---

## ② サイトを直す

### 2-1. 主なファイル

| ファイル | 役割 |
|---|---|
| `index.html` | TOP（`/`）。今日の重要4本・最新ニュース・統計 |
| `news.html` | ニュース一覧（`/news`） |
| `official.html` / `official.js` | リリースノート（ツールの更新情報） |
| `about.html` / `privacy.html` | このサイトについて／プライバシー |
| `app.js` / `style.css` | 全ページ共通の動きと見た目 |
| `parse_news.py` | 保管庫の `自動ニュース配信/*_テックニュース.md` から `articles.json` を作る。TOP などの数字も書き換える |
| `daily/morning_edition.py` | 朝刊（`/daily/`）を作る |
| `build_articles.py` / `posts/本番/`・`posts/準備中/` | 記事（`/articles/`）を作る。本番に出るのは `posts/本番/` の原稿だけ |
| `本番に反映.bat` / `publish_edits.py` | 友也が自分で直した記事を本番に出す（③ 3-4） |
| `_headers` / `_redirects` / `llms.txt` / `robots.txt` / `sitemap.xml` | Cloudflare の設定と、検索エンジン・AI 向けの案内 |

`articles.json`・`articles/`・`sitemap.xml`・`robots.txt` は自動生成物です。git では追跡しません（`.gitignore`）。

### 2-2. 手元で確かめる

本番と同じデータで見るのが基本です。**`parse_news.py` は手元では走らせません。**
手元で走らせると、git で追跡している `index.html`・`news.html`・`official.html`・`about.html` の数字が書き換わります。しかも手元の md が古いので、数字も古くなります。

1. 本番の `articles.json` を落とす（`.gitignore` 済みなので commit されない）。
   ```powershell
   cd C:\Users\suzuki.tomoya\Documents\Obsidian保管庫\ai-navigator
   Invoke-WebRequest 'https://ai-navigator.dev/articles.json' -OutFile articles.json -UseBasicParsing
   ```
2. キャッシュしないサーバーを立てる（別の窓で動かし続ける）。
   ```powershell
   python daily\preview_server.py --root . --port 8799
   ```
   - `http://127.0.0.1:8799/` で TOP が開きます。
   - 普通の `python -m http.server` は使いません。ブラウザが古いファイルを掴みます。
   - `start.bat` も使いません。中で `parse_news.py` を走らせます。
3. 朝刊を手元で作って見たいときは、次を使います（初回だけ `npm ci`）。`AI_GATEWAY_API_KEY` と `GEMINI_API_KEY` が要ります。
   ```powershell
   npm ci
   python daily\local_preview.py
   ```
   本番の `articles.json` から今日の朝刊を作り、`http://127.0.0.1:8799/` で表示します。

### 2-3. スマホ幅で確かめる

スマホ幅は Playwright CLI（`playwright-cli`）で見ます。Claude in Chrome は画面幅を変えても CSS の `@media` が効きません。

```powershell
playwright-cli open
playwright-cli resize 390 844
playwright-cli goto "http://127.0.0.1:8799/?v=test"
playwright-cli eval "window.matchMedia('(max-width: 768px)').matches"   # true ならスマホ幅で見えている
playwright-cli screenshot --filename=check-390.png
playwright-cli resize 1280 900
playwright-cli screenshot --filename=check-1280.png
playwright-cli close
```

- **数字だけで判断しません。** スクショを開いて見ます。左右の入れ替わりなどは数字に出ません。
- 終わったら、友也にも `http://127.0.0.1:8799/` で見てもらいます。

### 2-4. 直したあとに確かめること

- [ ] `git status --short` に、自分が直したファイルだけが出ている（`parse_news.py` や `build_articles.py --publish` で書き換わったファイルが混ざっていない）
- [ ] `parse_news.py` を直したら `python -c "import py_compile; py_compile.compile('parse_news.py', doraise=True)"` が通る
- [ ] テストがあるものは走らせる（`tests/` に `test_*.py` と `*_regression.mjs` がある）
- [ ] 見た目を直したら、PC 幅とスマホ幅（390px）のスクショを両方見た
- [ ] 友也が手元で見て「OK」と言った

---

## ③ 本番に出す

**本番に出すのは、友也の「OK」「反映して」をもらってからです。** 「何を入れるか」の確認と「出してよいか」の確認は別です。

### 3-1. 手順

1. このフォルダで、出すものだけを commit する。最初に、今いるブランチが `main` であることを確かめる（手順 2 は今のブランチの中身を `main` に送るため）。
   ```powershell
   cd C:\Users\suzuki.tomoya\Documents\Obsidian保管庫\ai-navigator
   git branch --show-current   # main と出ること
   git status --short
   git add <ファイル>
   git commit -m "fix: <何を直したか>"
   ```
2. `main` に push する。
   ```powershell
   git push origin HEAD:main
   ```
3. push が届いたか確かめる。2つの値が同じならよい。
   ```powershell
   git fetch origin
   git rev-parse HEAD origin/main
   ```
4. 配信（パーソナルピック）を手で走らせる。走らせる直前の時刻（UTC）を控えておく。
   ```powershell
   $start = (Get-Date).ToUniversalTime(); $start
   gh workflow run personal-pick.yml --repo suzutomo-organization/my-vault --ref master
   ```
   - 手で走らせると、SNS への投稿はしません（入力 `post_sns` の既定が false）。
   - 朝刊は、その日の号が本番に無いときだけ作ります。作り直すなら `-f generate_morning=true` を足します。
   - 自動の配信が動いている最中なら、終わるまで待ってから動きます（同時には動かない）。
5. 数秒待ってから実行の番号を取り、終わるまで待つ。すぐに一覧を見ると、前回の実行が出ることがある。開始時刻が手順 4 の時刻より後の行を選ぶ。
   ```powershell
   gh run list --repo suzutomo-organization/my-vault --workflow personal-pick.yml --limit 1
   gh run watch <番号> --repo suzutomo-organization/my-vault --exit-status
   ```
6. `gh-pages` が書き換わったか確かめる。時刻は UTC です。手順 4 で控えた `$start` より後なら書き換わっています。
   ```powershell
   gh api "repos/suzutomo1984/ai-navigator/commits?sha=gh-pages&per_page=1" --jq '.[0].commit.author.date'
   ```
   **実行が success でも、配信の段だけ失敗していることがあります**（配信の段は失敗しても全体を止めない設定）。だからこの確認を飛ばしません。
7. Cloudflare が `gh-pages` から作り直すのを待つ（20〜60秒ほど）。作り直しが成功したかは、`gh-pages` の最新 commit の check-run「Cloudflare Pages」で確かめる。
   ```powershell
   gh api "repos/suzutomo1984/ai-navigator/commits/gh-pages/check-runs" --jq '.check_runs[] | select(.name=="Cloudflare Pages") | {status, conclusion, completed_at, details_url}'
   ```
   - `conclusion` が `success` なら手順 8 へ進む。
   - `failure` なら、待ち続けずに配信（手順 4〜6）を1回だけやり直す。
   - 2回続けて `failure` なら止めて、Cloudflare の管理画面のログ（`details_url`）を友也に見てもらう。
   - 理由: 2026-11-25（日本時間）、反映の失敗に気づかず、本番の表示が変わるのをずっと待っていた。
8. 本番に届いたかを、本文で確かめる。直した箇所に固有の文字列を探します。
   ```powershell
   $nc = [DateTimeOffset]::Now.ToUnixTimeSeconds()
   (Invoke-WebRequest "https://ai-navigator.dev/style.css?nc=$nc" -UseBasicParsing).Content -match '<直した箇所の目印>'
   ```
9. 友也にスマホでも再読み込みして見てもらう。

### 3-2. 保管庫側のこと

- 配信は、ai-navigator の `origin/main` をその場で clone して使います（`personal-pick.yml` 96〜106行）。保管庫のサブモジュール参照（gitlink）は見ていません。
- だから**サブモジュール参照の更新は、本番に出すためには要りません。** 保管庫の `git status` に `M ai-navigator` が出ても、配信には効きません。整えたいときだけ commit します。
- 逆に、`.github/workflows/*.yml` や `.github/scripts/*.py` を変えたときは、**保管庫（my-vault）の `master` に push しないと効きません。** 保管庫には bot の commit が頻繁に入るので、push の前に取り込みます。
  ```powershell
  cd C:\Users\suzuki.tomoya\Documents\Obsidian保管庫
  git pull --rebase origin master
  git push origin master
  ```

### 3-3. 新しいファイルを本番に出すとき

配信は、決まったファイルしか本番にコピーしません（`personal-pick.yml` 374行の一覧と 387〜407行の `cp`。2026-12-12 時点）。
新しいファイルを本番に出すには、保管庫の `personal-pick.yml` の**2か所（存在を確かめる一覧と `cp`）に足して**、保管庫に push します。
片方だけだと、配信が止まるか、本番に出ません。
例外として、`assets/*.webp`・`articles/*.html`・`daily/` はまとめてコピーされます。

### 3-4. 友也が自分で直して出すとき（本番に反映.bat）

公開中の記事を友也が自分で少し直したときは、このフォルダの `本番に反映.bat` をダブルクリックすれば本番に出せます（2026-12-12 に作った。中身は `publish_edits.py`）。
黒い窓で「本番に出しますか? (y/N)」に `y` と答えることが、約束事 1 の友也の「OK」にあたります。`y` 以外なら何も変えずに終わります。

- **出すもの**: `posts/本番/*.md` の変更・追加と、本番の記事ページが実際に使う `assets/*.webp` の変更・追加だけ。画像は、3 で本番と同じ作り方（`build_articles.py --publish`）で作った記事の HTML の `src`・`href`・`content` に出てくる、このサイトの `/assets/` だけを数えます（準備中の原稿・外の URL・本文の文字やコードに書いただけの物は数えない。日本語のファイル名もそのまま扱う）。
- **出さないもの**: `posts/準備中/`、本番の記事が使っていない画像、README など記事・画像以外のファイル。窓に「出さない物」として並べるだけで、`git add` も削除もしません。
- **確認した物と送る物を同じにする**: 1 で確かめた GitHub の main の SHA を親に固定し、3 の時点の出すファイルの中身（`git hash-object -w`）を控えて、一時の index（`GIT_INDEX_FILE`）で「固定した親＋控えた中身だけ」の候補の commit を作ります。これは**正解の見本**で、送るのは 5 で手元に作る commit です。
- **手元で commit してから送る**（2026-12-12 ナビ育て係の決定）: 5 で、git 自身の `git commit --only -- <出すファイル>` で手元に commit します。`--only` は、ほかの人が `git add` した物を巻き込まず、index の更新も git の lock の中で行います（新しいファイルは先に `git add -N` で「追加予定」の印だけ付ける）。
  - commit の直前に確かめ、どれかが違えば **commit せずに**「もう一度押してください」で止まる: 手元の HEAD（`main`）が 1 の GitHub の main のまま／出すファイルの index の行が HEAD と同じ（誰も stage していない。中身が同じでも stage されていれば止める）／出すファイルの中身が 3 で控えた blob と同じ（y を押すまでに書き換えたら止まる。もう一度押せば今の中身で確認し直す）／GitHub の main が 1 から進んでいない（送れない commit を手元に残さないため。これはナビ育て係の指示の3つに足した物）。
  - commit の後、push の前に確かめる: 新しい commit の tree が見本の候補の tree と完全に同じか／親が 1 の GitHub の main（1つだけ）か。違えば **push せず**、「手元に commit ができたまま止まりました。ナビ育て係に頼んでください」と出る（自分で reset はしない）。
  - 確かめが通った時だけ、その commit を `git push origin <SHA>:refs/heads/main` で送る（`HEAD:main` と同じ commit。確かめた SHA を名指しして、確かめた後に HEAD が動いても別の物を送らないようにしている）。
  - だから送った後の手元の main は GitHub と同じになり、出したファイルは「変更あり」から消えます。ほかの人の作業中の変更や stage（README など）はそのまま残ります。次に押した時の取り込み（1）の `git merge --ff-only` もそのまま通ります（1回目で出す → また直す → 2回目で出す、の通しをテストで確かめている）。
  - 1 の後でボットなどが手元に commit した時は、commit の直前の確かめで止まるので、その commit は本番の main に入りません。
- **次に押した時の取り込み（1）**: 普通の `git merge --ff-only`（＝`git pull --ff-only`）が通る時だけ進めます。通らなければ何も書き換えずに止まります。手元で「変更あり」のファイルが GitHub の新しい中身と同じ時（ほかの所から同じ物が出た等）は「…GitHub の新しい中身と同じだからです…ナビ育て係に手元をそろえてもらってください」、手元でさらに書き換えていて GitHub と違う時は「このまま取り込むと書き換えが消えてしまうため」と出ます。
  - ナビ育て係（KURO）の手のそろえ方: 窓に並んだファイルが GitHub と同じ中身なら `git checkout -- <そのファイル>`（新しいファイルは消す）してから `git pull --ff-only`。さらに書き換えていたファイルは控えてから同じようにし、書き換えを戻す。ほかの人の作業中の変更（README など）は触らない。
- 窓に出る順番:
  1. 準備の確認: ブランチが `main` か、`git fetch` して GitHub の `main` が進んでいれば `git merge --ff-only`（通らなければ何も書き換えずに止まる。上）、gh にログインしていて配信を動かせるか（ログインユーザー名も控える）。手元に未送信の commit や `git add` 済みの物があれば止まる。
  2. 出す物を集める（`git status` から上のとおり選ぶ）。無ければ「直した記事が見つかりません」で終わる。
  3. 中身の確認: 上の候補の commit を一時フォルダに書き出して `build_articles.py --publish` を走らせる（`sitemap.xml` は配信で作る物なので空の物を置く。記事の HTML には効かない）。作れるか、出す原稿の `published:` が空・未来でないか、slug が変わっていないか、使っている画像が `.webp` で送る物の中にあるか。出す記事ごとに題・URL・変わった行数と、送る commit の `git diff --stat` を出す。出す物に関係しない警告は「参考」として出すだけ。本物のフォルダの `articles/` には何も書かない。
  4. 朝刊の時間の確認（下）と「本番に出しますか? (y/N)」。
  5. 手元で `git commit --only` して、見本と同じかを確かめてから push する（上）。push が失敗と出たら `git ls-remote origin refs/heads/main` で届いたかを確かめる（送った commit と同じなら続ける。ほかの変更で進んでいたら fetch して送った commit がその祖先か見る: 祖先なら届いている、祖先でなければ送れていない。ls-remote・fetch・祖先の判定のどれかができなければ「届いたか分からない」として止まる）。送れなかった時・分からない時は、手元に commit が残ったまま止まるので、もう一度押さずにナビ育て係へ。
  6. 配信を手で動かす: 動かす直前に1回だけ、次のどれかに当たるかを確かめる。当たれば動かさず「push は済んでいます。次の自動配信（5:00 か 15:45）で本番に出ます」と出して終わる（本番の確認はしない）。
     - 日本時間 23:50〜6:00
     - 15:30〜16:30（15:45 の自動配信の前後。この時間なら 4 の y の前にも「自動配信で本番に出します」と出る）
     - 今日の朝刊が本番に無い（または、あるかを確かめられない）
     - personal-pick か auto-news が queued・in_progress・waiting など（同じ concurrency の待ちは新しい実行に置き換えられるので、待っている自動配信を押しのけないため）
     最後の確かめから動かすまでの数秒の競合は受け入れる（2026-12-12 ナビ育て係の判断）。当たらなければ `gh workflow run`。gh 2.99 は作った実行の URL を返す（GitHub が返した時だけ）ので、あればその実行（`workflow_dispatch` で自分が動かした物かは確かめる）の終わりを待つ → `gh-pages` が書き換わったか → Cloudflare の check-run。**URL が返らなかった時は、ほかの実行を候補として拾わず**、実行を見張らずに 7 の本番の確認だけで決める（1分ごとに最大15分見直す）。
  7. 本番の確認: 出した記事、差し替えた画像を使う記事、記事一覧（`/articles/`）を `?nc=<時刻>` 付きで取り、**3 で作った HTML とページ全体が同じか**を見る。比べる前に外すのは、改行（CRLF/LF）と Cloudflare が足す計測の1行（`static.cloudflareinsights.com/beacon.min.js` の `<script>`）だけ（2026-12-12 に本番の記事ページ10枚がこの2つを除いて `--publish` の出力と一字ずつ同じことを確かめた。日付・時刻で変わる部分は無かった）。何度か取り直しても違えば「本番の反映を確かめられませんでした」。画像は本番のファイルが送った中身と同じか。出典・確認日・PR表記・og:image だけを直した時も、古いページのままなら気づける。
- **朝刊の時間**: 手で動かした配信は、その日の朝刊（`daily/<日付>-am.html`）が本番に無いと朝刊も作ります。止める入力はありません（`generate_morning=false` でも作る）。0時〜5時台はその日のニュースが無いので「朝刊候補が0件」で失敗し、Slack に知らせが出ます（2026-12-12 00:39 に実際に起きた）。作れたときも、手で動かした回は朝刊の SNS 投稿をせず、後の自動配信は朝刊を作り直さないので、その日の朝刊の投稿が抜けます。だから `本番に反映.bat` は、**23:50〜6:00**（0時をまたぐ前に余裕を持たせる）と、**今日の朝刊がまだ本番に無いとき**は、何も送らずに「朝刊の配信（5:00）が終わってから押してください」と出して止まります。送った後に、この時間に入った・朝刊が無いと分かった時は、配信を動かさず、次の自動配信に任せて終わります（6 の条件）。
- **失敗したとき**: 窓に、止まった理由と「本番はいま: …」「次にすること: …」が出ます。push した後の失敗でも元に戻しません。
  - commit 前（準備・確認・時間・y/N・commit の直前の確かめ）: 本番も GitHub も手元の main も何も変わっていない。理由を直すか時間をおいて、もう一度押す。
  - 手元で commit した後・push が届いていない（見本と違った・送れなかった）: 本番も GitHub も変わっていないが、手元に commit が残っている。「手元に commit ができたまま止まりました」と出るので、自分で消さずにナビ育て係へ。
  - push が届いたか分からない: 手元に commit が残っている。もう一度押さずに、ナビ育て係へ。
  - push 後・配信前: 6 の条件に当たって動かさなかった時は、失敗ではなく「push は済んでいます。次の自動配信（5:00 か 15:45）で本番に出ます」で終わる。gh の不具合などで止まった時は、本番は前のまま、記事は GitHub の main にあり、次の自動配信で本番に出る。急ぐならナビ育て係へ。
  - 配信中（失敗・gh-pages が変わらない等）: 本番は確かめられていない。もう一度押さずに、実行の URL と一緒にナビ育て係へ。
  - URL が返らず本番のページだけを見た時: 15分見ても変わらなければ、しばらくたって記事の URL を開き、変わっていなければナビ育て係へ。
  - 本番の確認: 配信は終わったが確かめられない。数分たって記事の URL を開き、変わっていなければナビ育て係へ。
  KURO は窓の文から段を見て、3-1 の手順の続きをやります。
- 新しい記事（`posts/本番/` に初めて置いた原稿）も出せますが、Google への案内（①の 1-3）は KURO がやります。記事の公開そのものは今までどおり ① の流れが基本です。
- 試すとき（KURO 向け）: `python publish_edits.py --dry-run` は 3 の確認と朝刊の時間の確認までで止まり、push・配信をせず、ブランチも index もファイルも変えません（3 で作る中身と候補の commit は、どのブランチからも指されない git の物として `.git` に残るだけ）。テストは `tests/test_publish_edits.py`（偽の origin・偽の gh・偽の配信で 1〜7 を通す。偽の配信は、動かされた時の偽の origin の main から `--publish` で記事を作って本番にする）。

---

## ④ 自動の流れ

すべて保管庫（`suzutomo-organization/my-vault`）の GitHub Actions です。時刻は日本時間です。

| いつ | ワークフロー（ファイル） | すること |
|---|---|---|
| 毎日 05:00 と 15:45 | 自動ニュース配信（`.github/workflows/auto-news.yml`） | RSS を集めて Gemini で要約し、`自動ニュース配信/YYYY-MM-DD_テックニュース.md` を作って保管庫に commit する |
| 上が成功した直後 | パーソナルピック（`.github/workflows/personal-pick.yml`、ID `229227365`） | ピックを作り、`articles.json`・朝刊・記事を作って `gh-pages` に配信する |
| `gh-pages` が変わったとき | Cloudflare Pages | `gh-pages` から本番を作り直す |

- GitHub の都合で、予定の時刻より遅れて動くことがあります。
- 同じ日の同じ回（朝・夕）は、2回目以降は収集しません（台帳 `.github/state/news_delivery.json`）。収集しなかった回は、パーソナルピックも配信しません。
- 手で走らせたパーソナルピックは、台帳に関係なく配信します。

### パーソナルピックの中身（上から順に）

1. ai-navigator の `origin/main` を clone する。
2. `.github/scripts/personal_pick.py` が `自動ニュース配信/YYYY-MM-DD_パーソナルピック.md` を作る。スプレッドシートにも写す。保管庫に commit する。
3. 本番の前回分 `articles.json` を `gh-pages` から取る（サムネや初出時刻を引き継ぐため）。
4. 本番の前回分 `daily/` を `gh-pages` から取る。取れなければ配信を止める（朝刊を失わないため）。
5. `parse_news.py` が `articles.json` を作り直す。`index.html`・`news.html`・`official.html`・`about.html` の数字や一覧と、`sitemap.xml`・`robots.txt` も書き換える。`index.html` の目印（`TOP_STATS_BAR` などの `<!-- 名前:start -->`）が欠けていると、エラーで止まる。
   - 記事数が前回の7割を切ったら、終了コード 42 で止まり、配信しない（古い本番を守るため）。
6. **朝刊は、その日の号（`daily/YYYY-MM-DD-am.html`）が本番に無いときだけ作る。** 作らない回は、前回の `daily/` をそのまま使う。
   - 朝刊を作れなかったら Slack に知らせ、サイト本体の配信は続ける。
   - 過去の号は本文を作り直さない。作った回に、前後の号へのリンクだけ更新される（`daily/morning_edition.py` 626行付近）。
7. `build_articles.py --publish` が記事ページを作り、`sitemap.xml` と `llms.txt` に足す。失敗したら（公開する記事が0本のときも失敗）、前回の本番（`gh-pages`）の記事ページと記事の索引（`sitemap.xml` と `llms.txt` の記事の行）を一組で戻して配信を続け、Slack に知らせる。一組で戻せないときは、その回の配信を止めて前の本番をそのまま残す。
8. 決まったファイルを1つのフォルダに集め、`gh-pages` に force push する。
9. 朝刊を作った回は、朝刊を X / Threads に投稿する（Buffer 経由。号ごとに1回）。
10. 更新のお知らせを X / Threads に投稿する（回ごとに1回）。

### 本番に出るもの

`index.html`・`news.html`・`app.js`・`style.css`・`official.html`・`official.js`・`about.html`・`privacy.html`・`AI_Navigator_全自動フロー.drawio.png`・`articles.json`・`_headers`・`sitemap.xml`・`robots.txt`・`_redirects`・`llms.txt`・`404.html`・`ogp.png`・`assets/*.webp`・`articles/*.html`・`daily/`。

`ai-consult.js`（AI 相談ボタン）は**今は出しません**（2026-12-12 友也さん決定）。本体・`app.js`/`official.js` の呼び出し・テストは残し、各 HTML の `<script src="ai-consult.js">` の読み込みだけを外しています（読み込むと、本番に無いので `404` になる）。出す時は、各 HTML（`index.html`・`news.html`・`official.html`・`about.html`・`privacy.html`）の読み込みを戻し、保管庫の `personal-pick.yml` の配信の一覧（存在の確認と `cp`）に足し、`tests/ai_consult_regression.mjs` の「読み込みが無いこと」の確かめを「1回だけ読み込むこと」に戻します。

### articles.json のおもな中身

- 全体: `generatedAt`・`latestBatchAt`（一番新しい配信の時刻）・`totalArticles`・`dates`・`categories`・`articles`・`trending` など
- 記事1本: `id`・`date`・`title`・`url`・`source`・`category`・`summary`・`isPick`・`isOfficial`・`addedAt`（初めて載った時刻。引き継がれる）・`thumbnail` など
- NEW の札は、`addedAt` が `latestBatchAt` と同じ記事に付きます。

### カテゴリ

`official`（リリースノート）・`sales-marketing`・`back-office`・`productivity`・`strategy`・`info-mgmt`・`ai-tech`・`side-business`・`other`。
分類は、Gemini が出す md の `##` 見出しで決まります。足し方は [AGENTS.md](AGENTS.md) の約束事 2 にあります。

---

## ⑤ 困ったとき・落とし穴

| 症状 | まず見ること | 理由 |
|---|---|---|
| 本番が古い日付のまま | パーソナルピックの実行結果（自動ニュース配信ではなく） | 配信するのはパーソナルピックです。自動ニュース配信が成功でも、配信は別です |
| パーソナルピックは success なのに本番が古い | ③の手順 6（`gh-pages` の時刻）と、実行ログの `記事数激減ガード` `parse_news.py 実行失敗` | 配信の段は失敗しても全体を success にします |
| 記事数が激減したと止まった | `$env:OGP_BUDGET_SEC='0'; python parse_news.py` を手元で走らせ、最新日付が出るか（終わったら `Remove-Item Env:OGP_BUDGET_SEC` と、[AGENTS.md](AGENTS.md) の約束事 4 のとおり書き換わったファイルを戻す） | 2026-06-17、サムネ取得が遅すぎて書き出し前に止まったことがあります |
| `gh-pages` は新しいのに本番が変わらない | `gh-pages` の最新 commit の check-run「Cloudflare Pages」（③の手順 7） | Cloudflare の作り直しが失敗していることがあります。失敗なら配信を1回やり直します |
| 直したのに見た目が変わらない | ③の手順 8 で本番の本文に届いているか | 届いていればブラウザのキャッシュです。届いていなければ配信がまだか、直した場所が違います |
| 本番の URL が `200` を返すのにおかしい | `Content-Type` と本文 | 2026-12-12 の SEO 直しより前は、存在しないパスにも TOP の HTML が `200` で返っていました。今は `404.html` が `404` で返ります。`200` で TOP が返るなら、`404.html` が本番に出ていないかを見ます |
| Python から本番を叩くと `403` | User-Agent を変える | Cloudflare が `Python-urllib` を弾きます。PowerShell と curl は通ります（2026-08-12 の観察。今回は PowerShell で通ることだけ確かめた） |
| 新しいファイルが本番に無い | `personal-pick.yml` の一覧 | ③の 3-3 のとおり、決まったファイルしか出ません |
| 記事の写真が本番に出ない | 拡張子 | `assets/*.webp` しか出ません |
| 朝刊のテンプレートを直したのに変わらない | その日の号がもう本番にあるか | 朝刊は、その日の号が無い回にしか作り直しません。`generate_morning=true` で手で走らせます |
| 古い号やファイルを消したのに URL が開く | 本文が TOP の HTML ではないか | Cloudflare は過去に配信したファイルを返し続けることがあります（2026-08-08 の観察。今回は未確認）。消すなら `_redirects` などで対処します |
| 旧ドメインで開かれる | — | 旧 `ai-news-eev.pages.dev` は、各 HTML の頭の JS で新ドメインへ移ります（`pages.dev` では 301 を設定できない） |

---

## 最終確認日 2026-10-31

この日に実物で確かめたもの:

- `.github/workflows/personal-pick.yml`（保管庫）: 起動条件、`submodules: false` と `origin/main` の clone（77・96〜106行）、配信の段の `continue-on-error`（170行）、朝刊の判定（205〜221行）、記事生成（268〜281行）、配信ファイルの一覧（284行）と `cp`（297〜330行）、SNS の段と `post_sns` の扱い（429〜499行）。`origin/master` と同じ（`78fe473e` まで）
- `.github/workflows/auto-news.yml`（保管庫）: cron `0 20 * * *`（05:00）と `45 6 * * *`（15:45）
- `.github/scripts/news_delivery.py` の `cmd_gate_deploy`（291〜323行）と `cmd_morning_decision`（376〜387行）
- `gh workflow list`: パーソナルピックの ID `229227365`。`gh run list`: 10-31 の実行はすべて success
- `gh api` で `gh-pages` の中身（`articles/`・`daily/`・`assets/` あり、`trending.html` なし）と最終配信時刻（2026-10-31 13:10 UTC）
- 本番: `/`・`/articles/`・`/articles/bitwarden-to-1password`・`/daily/` が `200`、`Server: cloudflare`。`sitemap.xml` に記事2件。`/ai-consult.js` は `text/html`
- 本番の `articles.json` の項目名とカテゴリ
- `build_articles.py`（202〜258行）、`preview_articles.py`、`記事プレビュー.bat`、`daily/preview_server.py`、`daily/local_preview.py`
- `parse_news.py`: 書き込むファイル（29〜37行）、激減ガード（633〜647行）、環境変数 `OGP_BUDGET_SEC`・`OGP_WORKERS`、`CATEGORY_MAP`（65〜74行）
- `app.js` の `CAT_LABELS`（269行）。`ai-navigator/.github/workflows/` は `probe-release-notes.yml`（手動起動・読み取りのみ）だけ
- `playwright-cli --help` と `agent-browser --help` のコマンド名

- 1-3 のサイトマップ送信スニペット（そのまま走らせて `204`）、Search Console を開く URL、`sc-domain:ai-navigator.dev`（KURO が実行して確認）

確かめていないもの: ⑤の「Python から叩くと 403」「消したファイルを返し続ける」（どちらも過去の観察。表の中に書いた）。

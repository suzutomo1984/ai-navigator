"""
AI NEWS HUB パーサー
自動ニュース配信/ フォルダのMDファイルを articles.json に変換する
"""

import io
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

# ============================================================
# 設定
# ============================================================

JST = timezone(timedelta(hours=9))
VAULT_ROOT = Path(__file__).parent.parent
NEWS_DIR = VAULT_ROOT / "自動ニュース配信"
OUTPUT_FILE = Path(__file__).parent / "articles.json"
AUDIT_FILE = Path(__file__).parent / "audit_report.txt"
# SEO基礎工事の出力先と公開URL（作品として正しく存在するための自動生成物）
SITEMAP_FILE = Path(__file__).parent / "sitemap.xml"
ROBOTS_FILE = Path(__file__).parent / "robots.txt"
INDEX_FILE = Path(__file__).parent / "index.html"
ABOUT_FILE = Path(__file__).parent / "about.html"
NEWS_FILE = Path(__file__).parent / "news.html"
OFFICIAL_FILE = Path(__file__).parent / "official.html"
# 手書きの悩みごとページ。1ページ = guide/<slug>.html。無い・空でもsitemap生成は続ける。
GUIDE_DIR = Path(__file__).parent / "guide"
BASE_URL = "https://ai-navigator.dev"
# article:modified_time / article:published_time の日付部分。時刻があっても日だけ使う。
_GUIDE_DAY = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:$|T)")

# app.js の isValidArticle と同じURL検証。描画件数と掲載件数が再びずれないよう、
# どちらかの仕様を変更するときは両方を同期すること。
ARTICLE_URL_PATTERN = re.compile(r"^https?://[^/\s]+", re.IGNORECASE)

# 記事データからは算出できない運用方針の固定値。
# トップの指標バー／数字グリッド（および about.html）は必ずここから生成し、
# HTMLへ同じ値を重複して直書きしない。
TOP_STATS_FIXED = (
    {
        "value": "1日2回",
        "unit": "",
        "label": "更新頻度",
        "about_label": "更新頻度（全自動）",
        "detail": "JST 5:45 / 15:45",
    },
    {"value": "0", "unit": "分/日", "label": "人の運用作業", "detail": ""},
    {"value": "0", "unit": "円/月", "label": "運営コスト", "detail": ""},
    {"value": "ほぼ0", "unit": "行", "label": "手書きしたコード", "detail": ""},
)

# 基準日（直近7日ボーナス判定用）
NOW = datetime.now(JST)
SEVEN_DAYS_AGO = (NOW - timedelta(days=7)).strftime("%Y-%m-%d")

# カテゴリ正規化マッピング（優先順位順）
CATEGORY_MAP = [
    ("official",        "リリースノート",    "📦", ["📦", "リリースノート", "公式リリース", "AI企業アップデート"]),
    ("sales-marketing", "営業・マーケ",      "📈", ["📈", "営業", "マーケ", "SEO", "広告", "SNS", "集客", "CRM", "Webマーケティング"]),
    ("back-office",     "経理・総務・管理",  "📋", ["📋", "経理", "総務", "人事", "HR", "採用", "法務", "バックオフィス", "会計"]),
    ("productivity",    "業務効率化",        "⚡", ["⚡", "業務効率化", "DX", "時短", "自動化", "ノーコード", "作業効率"]),
    ("strategy",        "経営・戦略",        "🏢", ["🏢", "経営", "戦略", "AI導入", "コスト削減", "投資", "ビジネスモデル", "新規事業", "💡", "トレンド", "教養", "動向", "解説", "入門", "まとめ"]),
    ("info-mgmt",       "情報管理・ナレッジ","🧠", ["🧠", "知識管理", "情報整理", "ナレッジ", "ドキュメント", "社内共有", "Obsidian", "PKM"]),
    ("ai-tech",         "AI技術・ツール",    "🔧", ["🔧", "AI技術", "AIツール", "エージェント", "MCP", "LLM", "モデル", "API"]),
    ("side-business",   "副業・フリーランス","💰", ["💰", "副業", "フリーランス", "複業", "個人開発", "案件獲得"]),
]

# スキップと見なす固定セクションのキーワード
SKIP_SECTIONS = ["今日のサマリー", "GitHub Trending", "その他の注目ニュース", "収集ソース"]

# リリースノート判定リスト（isOfficial: True をセットするソース名）
# 2026-06-27 再設計: 公式ブログ（読み物）はここから除外し、用途カテゴリへ振り分ける。
# このリストはツールの更新通知（リリースノート）のみ。category="official"（ラベル=リリースノート）に集約する。
OFFICIAL_SOURCES = [
    "Claude Code Releases",
    "Anthropic SDK Releases",
    "OpenAI SDK Releases",
    "Google GenAI SDK Releases",
    "Anthropic TypeScript SDK Releases",
    "OpenAI Node.js SDK Releases",
    "MCP Specification Releases",
    "MCP Python SDK Releases",
    "LangChain Releases",
    "LlamaIndex Releases",
    "Ollama Releases",
    "vLLM Releases",
    "LiteLLM Releases",
    "CrewAI Releases",
    "Dify Releases",
    "Flowise Releases",
    "Gemini CLI Releases",
    "Antigravity CLI Releases",
    "Antigravity SDK Releases",
    "Kimi CLI Releases",
    "Codex CLI Releases",
]

# 公式ブログ（読み物）ソース。isOfficial=False とし、内容に応じて用途カテゴリへ振り分ける対象。
# 既存データのルールベース再振り分け・分類プロンプトの判定に使う。
OFFICIAL_BLOG_SOURCES = [
    "OpenAI Blog",
    "Google AI Blog",
    "Google DeepMind Blog",
    "Gemini Blog",
    "Microsoft Foundry Blog",
    "Hugging Face Blog",
    "Anthropic News",
    "Anthropic Research",
    "Claude News",
]

# 要約生成スキップ判定（ファイルがほぼ空）
SKIP_THRESHOLD = 200  # バイト



# ============================================================
# カテゴリ正規化
# ============================================================

def normalize_category(h2_text: str) -> tuple[str, str, str]:
    """H2カテゴリ名を正規化ID・ラベル・絵文字に変換する"""
    # サブタイトル（/ 以降）を除去してチェック
    base = h2_text.split("/")[0].strip()

    for cat_id, label, emoji, keywords in CATEGORY_MAP:
        for kw in keywords:
            if kw in base:
                return cat_id, label, emoji

    # フォールバック: その他
    return "other", "その他", "📰"


def is_skip_section(h2_text: str) -> bool:
    """固定セクション（サマリー等）かどうか判定"""
    for skip in SKIP_SECTIONS:
        if skip in h2_text:
            return True
    return False


def build_official_summary(title: str, source: str) -> str:
    """タイトルとソース名だけで、検証可能な公式リリース定型文を作る。"""
    clean_title = re.sub(r"\s+", " ", title).strip()
    tool_name = re.sub(r"\s+Releases$", "", source).strip()
    subject = f"{tool_name}の新しいバージョン" if tool_name else "新しいバージョン"
    return (
        f"{clean_title}: {subject}が公開されました。"
        "変更内容はリンク先の公式リリースノートを参照してください。"
    )


def fill_missing_official_summaries(articles: list[dict]) -> int:
    """要約が無い公式リリースだけを定型文で補い、補填件数を返す。

    auto_news.py が Atom 本文から生成した要約は上書きしない。
    （2026-08-12: 全件を無条件に定型文へ置換していたため、本文ベースの
    要約が毎回消えていた。空・欠落のときだけ補う方式に変更）
    """
    filled = 0
    for article in articles:
        if article.get("isOfficial") is not True:
            continue
        if str(article.get("summary", "")).strip():
            continue
        article["summary"] = build_official_summary(
            str(article.get("title", "")), str(article.get("source", ""))
        )
        filled += 1
    return filled


# ============================================================
# テックニュース.md パーサー
# ============================================================

def parse_tech_news(filepath: Path, date_str: str) -> list[dict]:
    """テックニュースMDから記事リストを抽出する"""
    content = filepath.read_text(encoding="utf-8")
    articles = []

    current_category_id = "other"
    current_category_label = "その他"
    current_category_emoji = "📰"
    current_section = "main"
    article_num = 0
    skipped_without_url = 0

    lines = content.split("\n")
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # H2: カテゴリ判定
        h2_match = re.match(r"^##\s+(.+)", stripped)
        if h2_match and not stripped.startswith("###"):
            h2_text = h2_match.group(1).strip()

            if is_skip_section(h2_text):
                # 固定セクションはスキップ（Trendingは別処理）
                if "Trending" in h2_text:
                    current_section = "trending"
                elif "その他" in h2_text:
                    current_section = "other_news"
                elif "収集ソース" in h2_text:
                    current_section = "sources"
                else:
                    current_section = "skip"
            else:
                current_section = "main"
                cat_id, cat_label, cat_emoji = normalize_category(h2_text)
                current_category_id = cat_id
                current_category_label = cat_label
                current_category_emoji = cat_emoji

            i += 1
            continue

        # H3: 番号付き記事（### N. タイトル）
        art_match = re.match(r"^###\s+(\d+)\.\s+(.+)", stripped)
        if art_match and current_section == "main":
            title = art_match.group(2).strip()
            # タイトルから Markdown リンクを除去
            title = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", title)
            # 絵文字タイトルヘッダーを除去（例: 💎 今日のイチオシ）
            if re.match(r"^[^\w\s].*", title) and len(title) < 20:
                i += 1
                continue

            source = ""
            url = ""
            summary = ""

            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("##"):
                sline = lines[j].strip()

                # ソース行: - ソース: [名前](URL)
                src_match = re.match(r"^-\s*ソース:\s*\[(.+?)\]\((.+?)\)", sline)
                if src_match:
                    source = src_match.group(1)
                    url = src_match.group(2)

                # 要約行: - 要約・ポイント: テキスト
                sum_match = re.match(r"^-\s*(?:要約・ポイント|要約|ポイント):\s*(.+)", sline)
                if sum_match:
                    summary = sum_match.group(1)

                j += 1

            if not url.strip():
                skipped_without_url += 1
                i = j
                continue

            is_official = source in OFFICIAL_SOURCES
            # カテゴリ決定（2026-06-28 「公式」再設計）。
            # - リリースノート枠（category="official", ラベル=リリースノート）に入れて良いのは
            #   OFFICIAL_SOURCES（ツールの更新通知）の記事だけ。
            # - 公式ブログ（OFFICIAL_BLOG_SOURCES）や一般記事（Zenn/ITmedia等）が、過去mdで
            #   「📢 公式リリース」セクションに置かれていた名残で current_category_id="official" に
            #   正規化されることがあるが、それは誤り。リリースノート枠から弾いて用途カテゴリへ戻す。
            #   用途カテゴリが判別できない（official落ち）ものは一律 ai-tech にフォールバック。
            if is_official:
                category = "official"
            elif current_category_id == "official":
                # OFFICIAL_SOURCES以外がリリースノート枠に落ちたら再振り分け
                category = "ai-tech"
            else:
                category = current_category_id
            article_num += 1
            articles.append({
                "id": f"{date_str}_{article_num}",
                "date": date_str,
                "title": title,
                "url": url,
                "source": source,
                "category": category,
                "summary": summary,
                "section": "main",
                "isPick": False,
                "pickPriority": None,
                "rankingTier": 3,
                "rankingScore": 0,
                "isOfficial": is_official,
                "addedAt": NOW.isoformat(),
            })
            i = j
            continue

        i += 1

    if skipped_without_url:
        print(f"⚠️ URLなし項目をスキップ: {skipped_without_url}件")

    return articles


# ============================================================
# パーソナルピック.md パーサー
# ============================================================

def parse_personal_pick(filepath: Path) -> list[dict]:
    """パーソナルピックMDからPICK情報を抽出する"""
    content = filepath.read_text(encoding="utf-8")
    picks = []

    current_priority = None

    lines = content.split("\n")
    i = 0

    while i < len(lines):
        stripped = lines[i].strip()

        # 優先度セクション判定
        if "必読" in stripped and stripped.startswith("##"):
            current_priority = "must-read"
        elif "チェック推奨" in stripped and stripped.startswith("##"):
            current_priority = "worth-checking"
        elif "参考情報" in stripped and stripped.startswith("##"):
            current_priority = "fyi"
        elif stripped.startswith("## ") and current_priority:
            # 他のH2が来たらリセット
            if "選定" not in stripped and "つながり" not in stripped and "連鎖" not in stripped:
                current_priority = None

        # 記事エントリ: ### N. [タイトル](URL)
        if current_priority and stripped.startswith("###"):
            link_match = re.match(r"^###\s+\d+\.\s+\[(.+?)\]\((.+?)\)", stripped)
            if link_match:
                title = link_match.group(1).strip()
                url = link_match.group(2).strip()
                picks.append({
                    "title": title,
                    "url": url,
                    "priority": current_priority,
                })

        i += 1

    return picks


# ============================================================
# PICK統合
# ============================================================

def merge_picks(articles: list[dict], picks: list[dict]) -> list[dict]:
    """テックニュース記事にPICK情報を統合する"""
    # URLで高速マッチング用辞書
    url_to_pick = {p["url"]: p for p in picks if p["url"]}

    for article in articles:
        # URLマッチ（第一優先）
        if article["url"] and article["url"] in url_to_pick:
            pick = url_to_pick[article["url"]]
            article["isPick"] = True
            article["pickPriority"] = pick["priority"]
            continue

        # タイトル部分一致（フォールバック）
        for pick in picks:
            if pick["title"] and pick["title"][:20] in article["title"]:
                article["isPick"] = True
                article["pickPriority"] = pick["priority"]
                break

    return articles


# ============================================================
# RANKINGスコア算出（tier + score方式）
# ============================================================

def calc_ranking(articles: list[dict]) -> list[dict]:
    """tier（1=must-read, 2=worth-checking, 3=none）とスコアを算出"""
    for article in articles:
        score = 0

        # セクションボーナス
        if article["section"] == "main":
            score += 3
        elif article["section"] == "trending":
            score += 2
        else:
            score += 1

        # カテゴリボーナス
        if article["category"] == "ai-agent":
            score += 2

        # 直近7日ボーナス
        if article["date"] >= SEVEN_DAYS_AGO:
            score += 1

        # tierの設定
        if article["isPick"] and article["pickPriority"] == "must-read":
            tier = 1
        elif article["isPick"] and article["pickPriority"] in ("worth-checking", "fyi"):
            tier = 2
        else:
            tier = 3

        article["rankingTier"] = tier
        article["rankingScore"] = score

    return articles


# ============================================================
# メイン処理
# ============================================================

def apply_existing_added_at(
    articles: list[dict], existing_added_at: dict[str, str]
) -> int:
    """Restore the original timestamp for known URLs and count newly seen articles."""
    new_count = 0
    for article in articles:
        url = article.get("url", "")
        if url and url in existing_added_at:
            article["addedAt"] = existing_added_at[url]
        else:
            article["addedAt"] = NOW.isoformat()
            new_count += 1
    return new_count


def main():
    all_articles = []
    dates_meta = []
    audit_lines = ["=== AI NEWS HUB 監査レポート ===\n"]
    url_seen = {}  # URL重複検出用

    # 既存のthumbnailキャッシュを読み込む（article url → thumbnail URL）
    # addedAt も同時にキャッシュする（url → 初回登場時刻）。
    # これにより既出記事の addedAt は固定され、新規記事だけが今回の NOW を持つ。
    existing_thumbnails = {}
    existing_added_at = {}
    existing_data = {}
    if OUTPUT_FILE.exists():
        try:
            existing_data = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
            for a in existing_data.get("articles", []):
                if a.get("thumbnail") and a.get("url"):
                    existing_thumbnails[a["url"]] = a["thumbnail"]
                if a.get("addedAt") and a.get("url"):
                    existing_added_at[a["url"]] = a["addedAt"]
        except Exception:
            pass

    # テックニュースファイルを日付順で処理
    tech_files = sorted(NEWS_DIR.glob("*_テックニュース.md"))

    for tech_path in tech_files:
        date_str = tech_path.name.split("_")[0]

        # ファイルサイズチェック（スキップ判定）
        file_size = tech_path.stat().st_size
        if file_size < SKIP_THRESHOLD:
            audit_lines.append(f"[SKIPPED] {date_str} - ファイル小さすぎ ({file_size}bytes)")
            dates_meta.append({
                "date": date_str,
                "dayOfWeek": get_day_of_week(date_str),
                "articleCount": 0,
                "status": "skipped",
                "dailySummary": "",
            })
            continue

        # 記事パース
        articles = parse_tech_news(tech_path, date_str)

        # パーソナルピック統合
        pick_path = NEWS_DIR / f"{date_str}_パーソナルピック.md"
        if pick_path.exists():
            picks = parse_personal_pick(pick_path)
            articles = merge_picks(articles, picks)

        # RANKINGスコア算出
        articles = calc_ranking(articles)

        # URL重複チェック
        for art in articles:
            if art["url"]:
                if art["url"] in url_seen:
                    audit_lines.append(
                        f"[DUPLICATE_URL] {date_str} '{art['title'][:30]}' "
                        f"→ 重複: {url_seen[art['url']]}"
                    )
                else:
                    url_seen[art["url"]] = date_str

        pick_count = sum(1 for a in articles if a["isPick"])
        audit_lines.append(
            f"[OK] {date_str} - {len(articles)}記事 (PICK: {pick_count}件)"
        )

        # デイリーサマリーを取得（📌 今日のサマリーセクション）
        daily_summary = extract_daily_summary(tech_path)

        dates_meta.append({
            "date": date_str,
            "dayOfWeek": get_day_of_week(date_str),
            "articleCount": len(articles),
            "status": "ok",
            "dailySummary": daily_summary,
        })

        all_articles.extend(articles)

    # 公式リリースで要約が無いものだけ定型文で補う。
    # auto_news.py が Atom 本文から生成した要約はそのまま残す。
    official_summaries_filled = fill_missing_official_summaries(all_articles)
    print(f"📦 公式リリース定型文の補填: {official_summaries_filled}件")

    # カテゴリ集計
    category_counts = {}
    for art in all_articles:
        cat = art["category"]
        category_counts[cat] = category_counts.get(cat, 0) + 1

    categories = []
    for cat_id, label, emoji, _ in CATEGORY_MAP:
        categories.append({
            "id": cat_id,
            "label": label,
            "emoji": emoji,
            "articleCount": category_counts.get(cat_id, 0),
        })
    if category_counts.get("other", 0) > 0:
        categories.append({
            "id": "other", "label": "その他", "emoji": "📰",
            "articleCount": category_counts["other"],
        })

    # 日付範囲
    all_dates = [d["date"] for d in dates_meta if d["status"] == "ok"]
    date_from = min(all_dates) if all_dates else ""
    date_to = max(all_dates) if all_dates else ""

    # GitHub Trending RSS から今日分を取得（dailyのみ・毎日25件）
    today_str = datetime.now(JST).strftime("%Y-%m-%d")
    today_trending = fetch_github_trending(limit=25)
    existing_trending = existing_data.get("trending", [])
    all_trending = build_trending_output(today_trending, existing_trending, today_str)

    # addedAt 固定化 + 最新配信バッチ判定
    # 既出URLは前回の addedAt を引き継ぎ（＝初回登場時刻で固定）、
    # 今回初登場のURLだけ NOW を持つ。NEW判定はこの「今回バッチ」を基準にする。
    new_count = apply_existing_added_at(all_articles, existing_added_at)

    # latestBatchAt = 今回の配信バッチ時刻。
    # 今回新規が1件でもあれば NOW、無ければ前回値を維持（NEW表示を消さない）。
    if new_count > 0:
        latest_batch_at = NOW.isoformat()
    else:
        latest_batch_at = existing_data.get("latestBatchAt", "")
    print(f"🆕 今回新規記事: {new_count}件 / latestBatchAt={latest_batch_at}")

    output = {
        "generatedAt": datetime.now(JST).isoformat(),
        "latestBatchAt": latest_batch_at,
        "batchNewCount": new_count,
        "totalArticles": len(all_articles),
        "officialCount": sum(1 for a in all_articles if a.get("isOfficial")),
        "trendingCount": len(all_trending),
        "dateRange": {"from": date_from, "to": date_to},
        "dates": sorted(dates_meta, key=lambda x: x["date"], reverse=True),
        "categories": categories,
        "articles": all_articles,
        "trending": all_trending,
    }

    # サムネイル付与（既存キャッシュ引き継ぎ + 新規のみ並列OGP取得）
    # 新規OGP取得はThreadPoolで並列化し、サムネを必ず全件埋める。
    # 一度取得したサムネはarticles.json経由でキャッシュされ、次回は引き継がれる。
    # 全体に時間上限(OGP_BUDGET_SEC, 既定600秒)を設け、超過分のみサムネ無しで残す。
    # OGP_BUDGET_SEC=0 で新規取得を完全停止（既存キャッシュのみ）。
    ogp_budget = float(os.environ.get("OGP_BUDGET_SEC", "600"))
    ogp_workers = int(os.environ.get("OGP_WORKERS", "20"))
    thumb_ok = 0
    thumb_new = 0
    thumb_skipped = 0

    # キャッシュヒット分を先に適用し、新規取得が必要な記事を集める
    pending = []
    for a in all_articles:
        url = a.get("url", "")
        if url and url in existing_thumbnails:
            a["thumbnail"] = existing_thumbnails[url]
            thumb_ok += 1
        elif url.startswith("http"):
            pending.append(a)

    if pending and ogp_budget > 0:
        ogp_start = time.monotonic()
        with ThreadPoolExecutor(max_workers=ogp_workers) as executor:
            future_to_article = {
                executor.submit(get_ogp_image, a["url"]): a for a in pending
            }
            for future in as_completed(future_to_article):
                if (time.monotonic() - ogp_start) > ogp_budget:
                    for f in future_to_article:
                        f.cancel()
                    break
                a = future_to_article[future]
                try:
                    thumb = future.result()
                except Exception:
                    thumb = None
                if thumb:
                    a["thumbnail"] = thumb
                    thumb_new += 1
        thumb_skipped = len(pending) - thumb_new
    else:
        thumb_skipped = len(pending)

    print(f"🖼️  サムネイル: 引き継ぎ{thumb_ok}件 / 新規取得{thumb_new}件 / 未取得{thumb_skipped}件")

    # 記事数の激減ガード（OGPタイムアウト等で生成が途中失敗した時の自己防衛）
    # 既存より大幅に減っていたら警告。FAIL_ON_SHRINK=1 で中断（古いjsonを上書きしない）。
    prev_count = len(existing_data.get("articles", [])) if existing_data else 0
    new_count = len(all_articles)
    if prev_count > 0 and new_count < prev_count * 0.7:
        msg = (
            f"⚠️ 記事数が激減しています: {prev_count} → {new_count}件 "
            f"(前回比 {round(new_count / prev_count * 100)}%)。"
            "OGP取得タイムアウトや収集失敗の可能性があります。AGENTS.md参照。"
        )
        print(msg)
        if os.environ.get("FAIL_ON_SHRINK") == "1":
            print(f"❌ 記事数激減のため中断（FAIL_ON_SHRINK=1）: {msg}")
            # Workflow 側が通常の実行エラーと区別して ::error:: を出すための専用終了コード。
            raise SystemExit(42)

    # JSON出力
    OUTPUT_FILE.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    # 監査レポート出力
    audit_lines.append(f"\n合計: {len(all_articles)}記事 / {len(dates_meta)}日分")
    audit_lines.append(f"PICK記事: {sum(1 for a in all_articles if a['isPick'])}件")
    AUDIT_FILE.write_text("\n".join(audit_lines), encoding="utf-8")

    print(f"✅ articles.json 生成完了: {len(all_articles)}記事 / {len(dates_meta)}日分")
    print(f"📋 監査レポート: {AUDIT_FILE}")

    # SEO基礎工事（robots.txt / sitemap.xml / 構造化データ）を自動生成
    generate_seo_assets(all_articles)

    # about.html の実測値ブロックを更新（「全自動」を謳うページの数字が
    # 手動更新では自己矛盾になるため、記事収集のたびに毎回上書きする）
    update_about_stats(output, dates_meta)

    # トップページの2か所にある統計も、同じ実測値・固定値から毎回生成する。
    update_top_stats(output, dates_meta)

    # news / official のページ説明にある掲載件数も、articles 配列の実値から更新する。
    update_listing_page_stats(output)


def _format_stat_value(value: str, unit: str = "") -> str:
    """統計値と単位を、各統計ブロックで共通のHTMLへ整形する。"""
    return f"{value}<small>{unit}</small>" if unit else value


def _stats_context(meta: dict, dates_meta: list[dict]) -> tuple[int, int, int, str]:
    """動的統計値と正順の期間文字列を返す。"""
    total = int(meta.get("totalArticles", 0) or 0)
    official = int(meta.get("officialCount", 0) or 0)
    dates = meta.get("dates")
    if not isinstance(dates, list):
        dates = dates_meta
    days = len(dates)

    # dateRange.from/to が真実源。無い場合だけ日付群の min/max へ縮退する。
    all_dates = [d.get("date", "") for d in dates if isinstance(d, dict) and d.get("date")]
    fallback_from = min(all_dates) if all_dates else ""
    fallback_to = max(all_dates) if all_dates else ""
    date_range = meta.get("dateRange")
    if not isinstance(date_range, dict):
        date_range = {}
    date_from = date_range.get("from") or fallback_from
    date_to = date_range.get("to") or fallback_to

    def _short(d: str, with_year: bool) -> str:
        try:
            y, m, dd = d.split("-")
            return f"{y}/{int(m)}/{int(dd)}" if with_year else f"{int(m)}/{int(dd)}"
        except (AttributeError, ValueError):
            return d

    period = (
        f"{_short(date_from, True)}〜{_short(date_to, False)}"
        if date_from and date_to
        else ""
    )
    return total, official, days, period


def _replace_exact_marker_block(
    html: str, marker: str, content: str, target_file_name: str
) -> str:
    """指定マーカーが開始・終了とも各1個のときだけ内側を置換する。"""
    start_marker = f"<!-- {marker}:start -->"
    end_marker = f"<!-- {marker}:end -->"
    start_count = html.count(start_marker)
    end_count = html.count(end_marker)
    if start_count != 1 or end_count != 1:
        raise RuntimeError(
            f"{target_file_name} の {marker} マーカー数が不正です "
            f"(start={start_count}, end={end_count})。開始・終了を各1個にしてください。"
        )

    start = html.index(start_marker) + len(start_marker)
    end = html.index(end_marker)
    if end < start:
        raise RuntimeError(
            f"{target_file_name} の {marker} マーカーの順序が不正です。"
        )
    return html[:start] + "\n" + content + "\n" + html[end:]


def update_top_stats(meta: dict, dates_meta: list[dict]) -> None:
    """index.html の指標バーとサイト説明バーを厳格に更新する。"""
    if not INDEX_FILE.exists():
        raise RuntimeError("index.html が無いためトップ統計を更新できません。")

    total, official, days, period = _stats_context(meta, dates_meta)
    # 「うち公式リリース」は TOP では出さない（2026-11-29。リリースノートを TOP の導線から外したため）。
    # 指標の数を変えたら style.css の .top-stats-row の列数（repeat(6, …)）もそろえる。
    # about.html の数字は update_about_stats が別に作り、そちらには残している。
    dynamic = (
        {"value": f"{total:,}", "unit": "本", "label": "累計記事数", "detail": ""},
        {"value": str(days), "unit": "日分", "label": "カバー期間", "detail": period},
    )
    stats = dynamic + TOP_STATS_FIXED

    bar_lines = []
    for index, stat in enumerate(stats):
        value_html = _format_stat_value(stat["value"], stat.get("unit", ""))
        detail = stat.get("detail", "")
        bar_detail = f"<br>{detail}" if detail and index >= len(dynamic) else ""
        bar_lines.append(
            f'        <div class="top-stat"><strong>{value_html}</strong>'
            f'<span>{stat["label"]}{bar_detail}</span></div>'
        )

    # サイト説明バーの記事数。ここを固定値のままにすると指標バーと値が食い違う。
    info_line = f"        <dd>{total:,}本</dd>"
    # 一部だけ更新された状態を作らないため、全ブロックを検証・置換してから1回だけ書く。
    html = INDEX_FILE.read_text(encoding="utf-8")
    updated = _replace_exact_marker_block(
        html, "TOP_STATS_BAR", "\n".join(bar_lines), "index.html"
    )
    updated = _replace_exact_marker_block(
        updated, "TOP_STATS_COUNT", info_line, "index.html"
    )
    INDEX_FILE.write_text(updated, encoding="utf-8")
    print(f"✅ index.html の数字を更新: {total:,}本 / {official:,}本 / {days}日分")


def update_listing_page_stats(meta: dict) -> None:
    """news.html / official.html の掲載件数を articles 配列の実値で更新する。"""
    articles = meta.get("articles")
    if not isinstance(articles, list):
        raise RuntimeError("articles が配列ではないため一覧ページの件数を更新できません。")
    if not articles:
        raise RuntimeError("articles が空のため一覧ページの件数を更新できません。")
    if not NEWS_FILE.exists() or not OFFICIAL_FILE.exists():
        missing = [
            path.name for path in (NEWS_FILE, OFFICIAL_FILE) if not path.exists()
        ]
        raise RuntimeError(
            f"一覧ページが無いため掲載件数を更新できません: {', '.join(missing)}"
        )

    # app.js の isValidArticle を通り、実際に描画される記事だけを数える。
    valid_articles = [
        article
        for article in articles
        if ARTICLE_URL_PATTERN.search(str(article.get("url") or ""))
    ]
    official_count = sum(
        1 for article in valid_articles if article.get("isOfficial")
    )
    news_count = sum(
        1 for article in valid_articles if not article.get("isOfficial")
    )
    news_content = (
        "          <p>AI Navigator は、生成AI・LLM・業務自動化に関する記事を毎日自動で収集し、"
        f"AIが要約・分類して一覧にしているページです。現在 <strong>{news_count:,}本</strong> を掲載しています。</p>"
    )
    official_content = (
        "          <p>AI開発ツール・SDKの<strong>公式リリースノートだけ</strong>を集めたページです。"
        f"現在 <strong>{official_count:,}本</strong> を掲載しています。</p>"
    )

    # 両ページのマーカーを検証・置換してから書き出し、片方だけ古い状態を避ける。
    news_html = NEWS_FILE.read_text(encoding="utf-8")
    official_html = OFFICIAL_FILE.read_text(encoding="utf-8")
    updated_news = _replace_exact_marker_block(
        news_html, "NEWS_ARTICLE_COUNT", news_content, "news.html"
    )
    updated_official = _replace_exact_marker_block(
        official_html,
        "OFFICIAL_ARTICLE_COUNT",
        official_content,
        "official.html",
    )
    NEWS_FILE.write_text(updated_news, encoding="utf-8")
    OFFICIAL_FILE.write_text(updated_official, encoding="utf-8")
    print(
        "✅ 一覧ページの件数を更新: "
        f"news.html {news_count:,}本 / official.html {official_count:,}本"
    )


def update_about_stats(meta: dict, dates_meta: list[dict]) -> None:
    """about.html の ABOUT_STATS マーカー間を最新の実測値で置き換える。

    数字はこのサイトの「全自動で動いている」という主張の裏付けなので、
    古い値が残ると主張そのものが嘘になる。マーカーが見つからない場合は
    黙って素通りせずFail loudさせる（静かに古い数字が残る方が有害）。
    """
    if not ABOUT_FILE.exists():
        print("⚠️ about.html が無いのでスキップ")
        return

    html = ABOUT_FILE.read_text(encoding="utf-8")
    start_marker = "<!-- ABOUT_STATS:start"
    end_marker = "<!-- ABOUT_STATS:end -->"
    start = html.find(start_marker)
    end = html.find(end_marker)
    if start == -1 or end == -1:
        raise RuntimeError(
            "about.html の ABOUT_STATS マーカーが見つかりません。"
            "マーカーを消すと数字が更新されず、実測値という主張が嘘になります。"
        )
    # マーカー行自体は残し、その内側だけ差し替える
    start_line_end = html.find("-->", start) + len("-->")

    total, official, days, period = _stats_context(meta, dates_meta)
    dynamic = (
        {"value": f"{total:,}", "unit": "本", "label": "累計記事数", "detail": ""},
        {"value": f"{official:,}", "unit": "本", "label": "うち公式リリース", "detail": ""},
        {
            "value": str(days),
            "unit": "日分",
            "label": "カバー期間",
            "detail": f"({period})" if period else "",
        },
    )
    card_lines = ['      <div class="stat-grid">']
    for stat in dynamic + TOP_STATS_FIXED:
        value_html = _format_stat_value(stat["value"], stat.get("unit", ""))
        label = stat.get("about_label", stat["label"])
        detail = f'<br>{stat["detail"]}' if stat.get("detail") else ""
        card_lines.extend((
            '        <div class="stat-card">',
            f'          <div class="stat-value">{value_html}</div>',
            f'          <div class="stat-label">{label}{detail}</div>',
            '        </div>',
        ))
    card_lines.append("      </div>")
    cards = "\n" + "\n".join(card_lines) + "\n      "

    ABOUT_FILE.write_text(html[:start_line_end] + cards + html[end:], encoding="utf-8")
    print(f"✅ about.html の数字を更新: {total:,}本 / {official:,}本 / {days}日分")


class _GuideMetaParser(HTMLParser):
    """guide/*.html から canonical と記事日付だけを拾う。"""

    def __init__(self) -> None:
        super().__init__()
        self.canonical: str | None = None
        self.modified: str | None = None
        self.published: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key.lower(): (value or "") for key, value in attrs}
        if tag == "link":
            rel = attr.get("rel", "").lower().split()
            if "canonical" in rel and self.canonical is None:
                self.canonical = attr.get("href", "").strip()
            return
        if tag != "meta":
            return
        prop = attr.get("property", "").strip().lower()
        content = attr.get("content", "").strip()
        if prop == "article:modified_time" and self.modified is None:
            self.modified = content
        elif prop == "article:published_time" and self.published is None:
            self.published = content


def _read_guide_meta(html: str) -> tuple[str | None, str | None, str | None]:
    parser = _GuideMetaParser()
    parser.feed(html)
    parser.close()
    return parser.canonical, parser.modified, parser.published


def _guide_day(value: str) -> str | None:
    """meta の content から YYYY-MM-DD を取り出す。時刻やタイムゾーンは日に換算しない。"""
    match = _GUIDE_DAY.match(value.strip())
    if not match:
        return None
    day = match.group(1)
    try:
        date.fromisoformat(day)
    except ValueError:
        return None
    return day


def _warn_guide_skip(filename: str, reason: str) -> None:
    print(f"⚠️ 悩みごとページをsitemapから除外: {filename} — {reason}")


def _guide_lastmod(modified: str | None, published: str | None) -> tuple[str | None, str | None]:
    """更新日を返す。modified が無いときだけ published を使う。壊れた日付はフォールバックしない。"""
    if modified is not None:
        day = _guide_day(modified)
        if day:
            return day, None
        return None, f"article:modified_time の日付を読めません: {modified!r}"
    if published is not None:
        day = _guide_day(published)
        if day:
            return day, None
        return None, f"article:published_time の日付を読めません: {published!r}"
    return None, "article:modified_time も article:published_time もありません"


def _guide_sitemap_entries(guide_dir: Path) -> list[str]:
    """guide/*.html を sitemap の <url> にする。_ で始まるファイルと不正なページは入れない。"""
    if not guide_dir.is_dir():
        return []
    try:
        paths = sorted(guide_dir.glob("*.html"), key=lambda path: path.name)
    except OSError as exc:
        print(f"⚠️ guide/ を読めないため悩みごとページをsitemapに入れません: {exc}")
        return []

    entries: list[str] = []
    for path in paths:
        # _ で始まる下書きは sitemap に入れない。ひな形の実体は docs/guide-page-template.html。
        if path.name.startswith("_") or not path.is_file():
            continue
        slug = path.stem
        if not slug:
            _warn_guide_skip(path.name, "ファイル名からslugを作れません")
            continue
        loc = f"{BASE_URL}/guide/{slug}"
        try:
            html = path.read_text(encoding="utf-8")
            canonical, modified, published = _read_guide_meta(html)
        except Exception as exc:
            _warn_guide_skip(path.name, f"読めません ({type(exc).__name__}: {exc})")
            continue
        if not canonical:
            _warn_guide_skip(path.name, "canonicalがありません")
            continue
        if canonical != loc:
            _warn_guide_skip(
                path.name,
                f"canonicalが公開URLと一致しません（ページ: {canonical} / sitemap: {loc}）",
            )
            continue
        lastmod, date_problem = _guide_lastmod(modified, published)
        if date_problem or not lastmod:
            _warn_guide_skip(path.name, date_problem or "更新日がありません")
            continue
        entries.append(
            "  <url>\n"
            f"    <loc>{xml_escape(loc)}</loc>\n"
            f"    <lastmod>{xml_escape(lastmod)}</lastmod>\n"
            "    <changefreq>monthly</changefreq>\n"
            "    <priority>0.6</priority>\n"
            "  </url>"
        )
    return entries


def generate_sitemap(editions_path: Path | None = None, guide_dir: Path | None = None) -> None:
    """Generate the sitemap for fixed pages, morning editions, and handwritten guide pages."""
    today = datetime.now(JST)
    lastmod = today.strftime("%Y-%m-%d")
    editions_path = editions_path or (Path(__file__).parent / "daily" / "editions.json")
    if guide_dir is None:
        guide_dir = GUIDE_DIR
    edition_urls = []
    if editions_path.exists():
        try:
            editions = json.loads(editions_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"朝刊一覧を読めません: {editions_path}") from exc
        for row in editions:
            issue_date = str(row.get("date", ""))
            issue_type = str(row.get("edition", ""))
            if issue_type not in {"am", "pm"} or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", issue_date):
                continue
            try:
                date.fromisoformat(issue_date)
            except ValueError:
                continue
            # Cloudflare Pages redirects .html to extensionless paths; list the canonical URL.
            edition_urls.append(f"  <url>\n    <loc>{BASE_URL}/daily/{issue_date}-{issue_type}</loc>\n    <lastmod>{issue_date}</lastmod>\n    <changefreq>never</changefreq>\n    <priority>0.7</priority>\n  </url>")

    # 手書きページの lastmod はビルド日ではなく、各HTMLの article:modified_time
    # （無ければ article:published_time）。guide/ が無い・不正でもここでは落とさない。
    # _ で始まるファイル（ひな形）は入れない。canonical は拡張子なしの公開URLと完全一致が必要。
    guide_urls = _guide_sitemap_entries(guide_dir)
    if guide_urls:
        print(f"✅ 悩みごとページをsitemapに追加: {len(guide_urls)}件")

    # --- sitemap.xml (fixed pages plus morning editions; no .html URLs) ---
    # about は毎日更新されないので changefreq を monthly にする。
    # 悩みごとページも毎日は更新されないので monthly / 0.6（about と同じ）。
    #
    # 【重要】拡張子 .html を付けないこと。
    # Cloudflare Pages は /news.html へのアクセスを /news へ 308 リダイレクトする。
    # sitemap が .html 付きURLを載せると「sitemapのURLが正規URLでない」状態になり、
    # Google はインデックスを保留する（2026-08-05、isPending が44日継続した実例）。
    # guide/<slug>.html も同様に https://ai-navigator.dev/guide/<slug> を載せる。
    listed_urls = edition_urls + guide_urls
    sitemap = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>{BASE_URL}/</loc>
    <lastmod>{lastmod}</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>{BASE_URL}/news</loc>
    <lastmod>{lastmod}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.9</priority>
  </url>
  <url>
    <loc>{BASE_URL}/official</loc>
    <lastmod>{lastmod}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>{BASE_URL}/about</loc>
    <lastmod>{lastmod}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.6</priority>
  </url>
  <url>
    <loc>{BASE_URL}/privacy</loc>
    <lastmod>{lastmod}</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.3</priority>
  </url>
  <url>
    <loc>{BASE_URL}/daily/</loc>
    <lastmod>{lastmod}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.8</priority>
  </url>
{chr(10).join(listed_urls)}
</urlset>"""
    SITEMAP_FILE.write_text(sitemap, encoding="utf-8")


def generate_seo_assets(all_articles: list[dict]) -> None:
    """robots.txt・sitemap.xml を生成し、index.html に WebSite/CollectionPage の
    JSON-LD を埋め込む。記事収集のたびに毎回上書きされるため運用は完全自動。"""
    today = datetime.now(JST)
    # --- robots.txt（全許可＋サイトマップ案内）---
    ROBOTS_FILE.write_text(
        f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}/sitemap.xml\n",
        encoding="utf-8",
    )
    generate_sitemap()

    # --- 構造化データ（JSON-LD）を index.html に埋め込み ---
    # 個別記事URLが無いため NewsArticle ではなく WebSite + CollectionPage(ItemList)
    non_official = [a for a in all_articles if not a.get("isOfficial")]
    # 配列順は日付降順とは限らないため max() で最新日を確定する
    latest_date = max((a.get("date", "") for a in non_official), default="")
    latest = [a for a in non_official if a.get("date") == latest_date][:30]

    website_schema = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "AI Navigator",
        "description": "中小企業の経営者・現場担当者向けAIビジネスニュース。",
        "url": BASE_URL + "/",
        "inLanguage": "ja",
    }
    collection_schema = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": f"AI Navigator — {latest_date} のAIニュース",
        "description": "AIビジネスニュースを毎日自動収集・要約配信。",
        "url": BASE_URL + "/",
        "dateModified": today.isoformat(),
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": i,
                    "name": a.get("title", ""),
                    "url": a.get("url", BASE_URL),
                }
                for i, a in enumerate(latest, 1)
            ],
        },
    }
    json_ld = (
        '<script type="application/ld+json">\n'
        + json.dumps(website_schema, ensure_ascii=False)
        + "\n</script>\n"
        + '<script type="application/ld+json">\n'
        + json.dumps(collection_schema, ensure_ascii=False)
        + "\n</script>"
    )

    # マーカーで挟んだ区間を毎回置換する（冪等：何度実行してもマーカーが残る）
    block = (
        "<!-- JSON_LD:start -->\n" + json_ld + "\n<!-- JSON_LD:end -->"
    )
    if INDEX_FILE.exists():
        html = INDEX_FILE.read_text(encoding="utf-8")
        pattern = re.compile(
            r"<!-- JSON_LD:start -->.*?<!-- JSON_LD:end -->", re.DOTALL
        )
        if pattern.search(html):
            INDEX_FILE.write_text(pattern.sub(lambda _: block, html), encoding="utf-8")
        else:
            print("⚠️ index.html に JSON_LD マーカーが無いためJSON-LD未挿入")

    print("✅ SEO生成完了: robots.txt / sitemap.xml / JSON-LD")


def parse_trending(filepath: Path, date_str: str) -> list[dict]:
    """テックニュースMDのGitHub TrendingセクションからリポジトリリストをパースしてJSON化する"""
    content = filepath.read_text(encoding="utf-8")
    lines = content.split("\n")
    repos = []
    in_trending = False
    repo_num = 0

    i = 0
    while i < len(lines):
        stripped = lines[i].strip()

        # Trendingセクション開始
        if re.match(r"^##\s+.*Trending", stripped):
            in_trending = True
            i += 1
            continue

        # 別セクション開始でTrending終了
        if in_trending and re.match(r"^##\s+", stripped) and "Trending" not in stripped:
            break

        # リポジトリ行: - [owner/repo](url)
        if in_trending:
            repo_match = re.match(r"^-\s+\[([^\]]+)\]\((https://github\.com/[^)]+)\)", stripped)
            if repo_match:
                repo_name = repo_match.group(1)
                repo_url = repo_match.group(2)
                description = ""
                # 次行が説明文
                if i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    if next_line and not next_line.startswith("-") and not next_line.startswith("#"):
                        description = next_line
                        i += 1
                repo_num += 1
                repos.append({
                    "id": f"{date_str}_trending_{repo_num}",
                    "date": date_str,
                    "title": repo_name,
                    "url": repo_url,
                    "source": "GitHub Trending",
                    "category": "trending",
                    "summary": description,
                    "isTrending": True,
                    "isPick": False,
                    "pickPriority": None,
                    "isOfficial": False,
                    "rankingTier": 3,
                    "rankingScore": 0,
                })
        i += 1

    return repos


TRENDING_DISPLAY_COUNT = 10
TRENDING_MIN_ADOPT = 5


def github_repo_key(value: str) -> str:
    """GitHub URLまたはfull_nameを小文字のowner/repoキーへ正規化する。"""
    raw = str(value or "").strip()
    match = re.match(r"https://github\.com/([^/]+/[^/?#]+)", raw, flags=re.IGNORECASE)
    full_name = match.group(1) if match else raw
    parts = [part for part in full_name.strip("/").split("/") if part]
    if len(parts) != 2:
        return ""
    return "/".join(parts).lower()


def build_trending_cache(repos: list[dict]) -> dict[str, dict]:
    """既存Trendingを正規化したowner/repoキーでキャッシュする。"""
    cache = {}
    for repo in repos:
        key = github_repo_key(repo.get("url", "") or repo.get("title", ""))
        if key:
            # 入力は新しい順なので、同じリポジトリの最初（最新）を優先する。
            cache.setdefault(key, repo)
    return cache


def has_japanese_summary(repo: dict) -> bool:
    """画面表示可能な日本語要約（最大5行）があるか判定する。"""
    summary = str(repo.get("summary", "")).strip()
    return bool(summary) and len(summary.splitlines()) <= 5 and bool(
        re.search(r"[ぁ-んァ-ヶ一-龠々ー]", summary)
    )


TRENDING_AUDIENCES = {"ready", "install", "developer"}


def has_trending_reader_fields(repo: dict) -> bool:
    """新しいTOP表示に必要な、型が正しい説明フィールドが揃っているか判定する。"""
    audience = repo.get("audience")
    return (
        isinstance(repo.get("jaName"), str)
        and bool(repo["jaName"].strip())
        and isinstance(repo.get("workUse"), str)
        and isinstance(audience, str)
        and audience in TRENDING_AUDIENCES
        and type(repo.get("aiRelated")) is bool
        and (bool(repo["workUse"].strip()) or repo["aiRelated"] is False)
    )


def has_trending_display_content(repo: dict) -> bool:
    """TOPで表示できる日本語名または日本語要約があるか判定する。"""
    return any(
        isinstance(repo.get(field), str) and bool(repo[field].strip())
        for field in ("summary", "jaName")
    )


def parse_trending_enrichment_response(text: str, targets: list[dict]) -> int:
    """GeminiのJSON結果を反映し、旧番号付き要約も安全に受け付ける。"""
    candidate = str(text or "").strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, re.IGNORECASE | re.DOTALL)
    if fenced:
        candidate = fenced.group(1).strip()

    try:
        rows = json.loads(candidate)
    except (TypeError, json.JSONDecodeError):
        rows = None

    if isinstance(rows, dict):
        rows = rows.get("items")
    if not isinstance(rows, list):
        # JSONが壊れた場合も、旧形式の番号付き要約は従来どおり残す。
        for line in str(text or "").strip().splitlines():
            match = re.match(r"^(\d+)\.\s+(.+)", line.strip())
            if not match:
                continue
            index = int(match.group(1)) - 1
            if 0 <= index < len(targets):
                if not has_japanese_summary(targets[index]):
                    targets[index]["summary"] = match.group(2).strip()
        return 0

    enriched = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        index = row.get("index")
        if type(index) is not int or not 1 <= index <= len(targets):
            continue
        summary = row.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            continue

        repo = targets[index - 1]
        if not has_japanese_summary(repo):
            repo["summary"] = summary.strip()
        reader_fields = {
            "jaName": row.get("jaName"),
            "workUse": row.get("workUse"),
            "audience": row.get("audience"),
            "aiRelated": row.get("aiRelated"),
        }
        if (
            isinstance(reader_fields["jaName"], str)
            and reader_fields["jaName"].strip()
            and isinstance(reader_fields["workUse"], str)
            and isinstance(reader_fields["audience"], str)
            and reader_fields["audience"] in TRENDING_AUDIENCES
            and type(reader_fields["aiRelated"]) is bool
            and (reader_fields["workUse"].strip() or reader_fields["aiRelated"] is False)
        ):
            repo.update(reader_fields)
            enriched += 1
        else:
            # 採用しなかった行を残し、どの項目が不正だったか後から追えるようにする。
            rejected = {k: str(v)[:40] for k, v in reader_fields.items()}
            print(f"⚠️  読者向け情報を不採用: {repo.get('title', '')} {rejected}")
    return enriched


def merge_trending_history(
    today_repos: list[dict], existing_repos: list[dict], today: str
) -> list[dict]:
    """今日のスナップショットを先頭にし、過去履歴を重複なく引き継ぐ。

    同じ日の再実行では、前回実行分の日数を引き継ぎ、今回外れた項目も履歴に残す。
    （以前は同日分を丸ごと捨てていたため、朝の実行で今日付けに移った前日分が
    夜の実行で消え、日数も1にリセットされていた）
    """
    latest_by_key: dict[str, dict] = {}
    for repo in existing_repos:
        key = github_repo_key(repo.get("url", "") or repo.get("title", ""))
        if key:
            # 入力は新しい順なので、同じリポジトリの最初（最新）を優先する。
            latest_by_key.setdefault(key, repo)
    snapshot = latest_trending_snapshot(existing_repos)
    latest_date = snapshot[0].get("date") if snapshot else None

    today_keys = set()
    for repo in today_repos:
        key = github_repo_key(repo.get("url", "") or repo.get("title", ""))
        previous = latest_by_key.get(key) if key else None
        repo["trendingDays"] = next_trending_days(previous, today, latest_date)
        if key:
            today_keys.add(key)

    return today_repos + [
        repo for repo in existing_repos
        if github_repo_key(repo.get("url", "") or repo.get("title", "")) not in today_keys
    ]


def next_trending_days(previous: dict | None, today: str, latest_date: str | None) -> int:
    """直近スナップショットから続けて話題になっている日数を数える。

    連続かどうかは「直近スナップショット（既存の最新日付）に居たか」で判定し、
    日数は暦日の差だけ加える。RSSは2日おきにしか更新されないことがあるため、
    暦日の「昨日」で判定すると続いている項目まで1に戻ってしまう。
    """
    if previous is None or previous.get("date") != latest_date:
        return 1
    days = previous.get("trendingDays")
    days = days if type(days) is int and days >= 1 else 1
    try:
        elapsed = (
            datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(latest_date, "%Y-%m-%d")
        ).days
    except (TypeError, ValueError):
        return 1
    return days + elapsed if elapsed >= 0 else 1


def latest_trending_snapshot(existing_repos: list[dict]) -> list[dict]:
    """既存Trendingのうち、最新の日付を持つ項目（直近スナップショット）を返す。"""
    dates = [repo.get("date") for repo in existing_repos if isinstance(repo.get("date"), str)]
    if not dates:
        return []
    latest = max(dates)
    return [repo for repo in existing_repos if repo.get("date") == latest]


def is_trending_snapshot_unchanged(today_repos: list[dict], existing_repos: list[dict]) -> bool:
    """今回取得した候補が、すべて直近スナップショットに含まれていればRSS未更新とみなす。

    順序は見ない（同じ集合なら読者に出す内容は変わらない）。直近スナップショットには
    同日の再実行で残した項目も含まれるため、完全一致ではなく包含で判定する。
    取得件数が減っただけ（片方のフィードの取得失敗など）も未更新として扱う。
    """
    today_keys = {
        github_repo_key(repo.get("url", "") or repo.get("title", "")) for repo in today_repos
    } - {""}
    if not today_keys:
        return False
    latest_keys = {
        github_repo_key(repo.get("url", "") or repo.get("title", ""))
        for repo in latest_trending_snapshot(existing_repos)
    }
    return today_keys <= latest_keys


def build_trending_output(
    today_trending: list[dict], existing_trending: list[dict], today_str: str
) -> list[dict]:
    """今回取得した候補と既存Trendingから、articles.json に書くTrendingを作る。"""
    if len(today_trending) < TRENDING_MIN_ADOPT:
        # 候補が5件未満なら詳細補完を省き、選択関数に前回値の維持を任せる。
        all_trending, snapshot_status = select_trending_snapshot(
            today_trending, existing_trending, today_str
        )
        print(f"⚠️  GitHub Trending: {snapshot_status}")
        return all_trending

    if is_trending_snapshot_unchanged(today_trending, existing_trending):
        # RSSが前回から更新されていない実行では、日付と連続日数を動かさない。
        # 読者向け項目が欠けた項目だけは、ここで補完を再試行する。
        translate_trending_descriptions(latest_trending_snapshot(existing_trending))
        print(f"⏸️  Trending RSS未更新のため前回スナップショットを維持 ({len(existing_trending)}件)")
        return existing_trending

    # GitHub APIキャッシュ（owner/repo→repo）を作成してレート制限と
    # Geminiの再呼び出しを避ける。当日分も含む既存値全体が対象。
    existing_trending_cache = build_trending_cache(existing_trending)

    # GitHub APIで今日分の詳細情報を補完（stars・language・description・summary）
    enrich_trending_with_github_api(today_trending, existing_trending_cache)

    # AI無関係・説明なしの項目が混ざるため、取得した候補をまとめて翻訳する。
    # 25件から表示条件を満たす10件を確保する。
    translate_trending_descriptions(today_trending)

    all_trending, snapshot_status = select_trending_snapshot(
        today_trending, existing_trending, today_str
    )
    print(f"📊 Trending合計: {len(all_trending)}件 ({snapshot_status})")
    return all_trending


def select_trending_snapshot(
    today_repos: list[dict], existing_repos: list[dict], today: str
) -> tuple[list[dict], str]:
    """要約の成否に応じて新規・前回正常値・初回縮退値を選ぶ。"""
    current_displayable = [
        repo for repo in today_repos
        if repo.get("aiRelated") is not False and has_trending_display_content(repo)
    ]
    if len(current_displayable) < TRENDING_MIN_ADOPT and existing_repos:
        return (
            existing_repos,
            f"表示可能{len(current_displayable)}件 (<{TRENDING_MIN_ADOPT})・前回値を維持",
        )

    merged = merge_trending_history(today_repos, existing_repos, today)
    if len(current_displayable) >= TRENDING_MIN_ADOPT:
        adopted = min(len(current_displayable), TRENDING_DISPLAY_COUNT)
        return merged, f"新{adopted}件を採用"

    # 初回など正常値がまだ無い場合は、フロント側が空要約を
    # 「要約を準備中です」に置き換える。
    return merged, "正常値なし・準備中表示へ縮退"


def fetch_github_trending(limit: int = 25) -> list[dict]:
    """GitHub Trending の daily / weekly RSS を重複除去して取得する。"""
    feed_urls = [
        "https://mshibanami.github.io/GitHubTrendingRSS/daily/all.xml",
        "https://mshibanami.github.io/GitHubTrendingRSS/weekly/all.xml",
    ]
    today = datetime.now(JST).strftime("%Y-%m-%d")
    repos = []
    seen_names = set()

    def parse_feed(feed_url: str) -> list[tuple[str, str]]:
        """フィードからリポジトリの (full_name, url) リストを返す"""
        req = urllib.request.Request(feed_url, headers={"User-Agent": "ai-navigator/1.0"})
        with urllib.request.urlopen(req, timeout=15) as res:
            raw = res.read()
        root = ET.fromstring(raw)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall("atom:entry", ns) or root.findall(".//item")
        result = []
        for entry in entries:
            title_el = entry.find("atom:title", ns)
            if title_el is None:
                title_el = entry.find("title")
            link_el = entry.find("atom:link", ns)
            if link_el is None:
                link_el = entry.find("link")
            title = title_el.text.strip() if title_el is not None and title_el.text else ""
            if link_el is not None:
                url = link_el.get("href") or (link_el.text or "").strip()
            else:
                url = ""
            if not url.startswith("https://github.com/"):
                continue
            m = re.match(r"https://github\.com/([^/]+/[^/?#]+)", url)
            if not m:
                continue
            full_name = m.group(1).rstrip("/")
            result.append((full_name, f"https://github.com/{full_name}"))
        return result

    for feed_url in feed_urls:
        feed_name = feed_url.split("/")[-2]
        try:
            items = parse_feed(feed_url)
            added = 0
            for full_name, url in items:
                key = github_repo_key(full_name)
                if not key or key in seen_names:
                    continue
                seen_names.add(key)
                idx = len(repos) + 1
                repos.append({
                    "id": f"{today}_trending_{idx}",
                    "date": today,
                    "title": full_name,
                    "url": url,
                    "source": "GitHub Trending",
                    "category": "trending",
                    "summary": "",
                    "isTrending": True,
                    "isPick": False,
                    "pickPriority": None,
                    "isOfficial": False,
                    "rankingTier": 3,
                    "rankingScore": 0,
                })
                added += 1
                if len(repos) >= limit:
                    break
            print(f"📡 RSS取得: +{added}件 ({feed_name})")
        except Exception as e:
            print(f"⚠️  RSS取得失敗 ({feed_name}): {e}")

        if len(repos) >= limit:
            break

    print(f"📡 GitHub Trending 合計: {len(repos)}件")
    return repos


def enrich_trending_with_github_api(repos: list[dict], existing_cache: dict | None = None) -> None:
    """GitHub APIでリポジトリ詳細（stars・language・description）を補完する"""
    token = os.environ.get("GITHUB_TOKEN", "")
    headers = {"User-Agent": "ai-navigator/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    enriched = 0
    cached = 0
    for repo in repos:
        m = re.match(r"https://github\.com/([^/]+/[^/?#]+)", repo.get("url", ""))
        if not m:
            continue
        full_name = m.group(1).rstrip("/")
        cache_key = github_repo_key(full_name)

        # 既存キャッシュがあれば再利用（ローカルのレート制限対策）
        if existing_cache and cache_key in existing_cache:
            cached_repo = existing_cache[cache_key]
            repo["stars"] = cached_repo.get("stars")
            repo["forks"] = cached_repo.get("forks")
            repo["language"] = cached_repo.get("language", "")
            repo["githubDescription"] = cached_repo.get("githubDescription", "")
            repo["summary"] = cached_repo.get("summary", "")
            for field in ("jaName", "workUse", "audience", "aiRelated"):
                if field in cached_repo:
                    repo[field] = cached_repo[field]
            cached += 1
            if repo.get("githubDescription") and repo.get("stars") is not None:
                continue

        api_url = f"https://api.github.com/repos/{full_name}"
        try:
            req = urllib.request.Request(api_url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as res:
                data = json.loads(res.read())
            repo["stars"] = data.get("stargazers_count", 0)
            repo["forks"] = data.get("forks_count", 0)
            repo["language"] = data.get("language") or ""
            repo["githubDescription"] = data.get("description") or ""
            enriched += 1
        except Exception:
            pass

    print(f"🐙 GitHub API: 新規{enriched}件 / キャッシュ{cached}件 補完")


def translate_trending_descriptions(repos: list[dict]) -> None:
    """Gemini APIでGitHub Trendingの英語説明を日本語で要約する。"""
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        print("⚠️  GEMINI_API_KEY未設定 - 翻訳スキップ")
        return

    # 説明対象（githubDescriptionがあり、summaryか読者向け項目が不足）
    targets = [
        r for r in repos
        if r.get("githubDescription")
        and (not has_japanese_summary(r) or not has_trending_reader_fields(r))
    ]
    if not targets:
        print("🌐 翻訳対象なし（全件キャッシュ済み）")
        return

    enriched = request_trending_enrichment(targets, api_key)
    translated = sum(1 for r in targets if has_japanese_summary(r))
    print(f"🌐 Gemini翻訳: {translated}/{len(targets)}件・読者向け情報{enriched}件")

    # 一括応答では一部の行だけ欠けたり不正になったりする（2026-10-03 obra/superpowers）。
    # 欠けた項目だけを1回だけ再依頼する。
    missing = [
        r for r in targets
        if not has_japanese_summary(r) or not has_trending_reader_fields(r)
    ]
    if not missing:
        return
    print(f"🔁 Gemini再試行: {len(missing)}件 ({', '.join(r['title'] for r in missing)})")
    retried = request_trending_enrichment(missing, api_key)
    still_missing = [
        r["title"] for r in missing
        if not has_japanese_summary(r) or not has_trending_reader_fields(r)
    ]
    print(f"🌐 Gemini再試行: 読者向け情報{retried}件・未補完{len(still_missing)}件"
          + (f" ({', '.join(still_missing)})" if still_missing else ""))


def request_trending_enrichment(targets: list[dict], api_key: str) -> int:
    """Geminiに1回だけ問い合わせ、要約と読者向け項目を反映した件数を返す。"""
    # 一括生成プロンプト（入力はGitHub APIのdescriptionのみ）
    lines = "\n".join(
        f"{i+1}. [{r['title']}] {r['githubDescription']}"
        + (f"\n   既存summary（変更しない）: {r['summary']}" if has_japanese_summary(r) else "")
        for i, r in enumerate(targets)
    )
    prompt = f"""以下はGitHubリポジトリの名前と説明です。
各リポジトリについて、非エンジニアにも分かる日本語の要約と、指定フィールドを作ってください。

## ルール
- summary は「何をするツールか」を2文・60〜100字で説明する
- workUse は「中小企業の現場で、誰が・どんな場面で使うか」を具体的な場面で1〜2文・40〜80字で説明する
- 誇張しない
- 入力から分からないことは書かない
- summary にリポジトリ名を含めない
- 入力に既存summaryがある場合は、その文面を変更せずsummaryに使う
- jaName は15字前後の日本語の短い名前にする
- workUse は仕事での使い道を具体的に1文で書く。説明から判断できなければ空文字にする
- audience は ready（ブラウザ等ですぐ使える）、install（インストールして使う）、developer（主に開発者向け）のいずれか
- aiRelated はAIまたは自動化に直接関係する場合だけ true。関係がなければ false
- 出力はJSON配列のみ。各要素は index, summary, jaName, workUse, audience, aiRelated を持つ
- index は入力の番号（1始まり）。JSON以外の文章やMarkdownコードフェンスは付けない
- 形式例: [{{"index":1,"summary":"要約","jaName":"AIエージェント管理アプリ","workUse":"複数の業務AIを一か所で管理できる。","audience":"install","aiRelated":true}}]

{lines}"""

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent?key={api_key}"
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as res:
            result = json.loads(res.read())
        text = result["candidates"][0]["content"]["parts"][0]["text"]
        return parse_trending_enrichment_response(text, targets)
    except Exception as e:
        print(f"⚠️  Gemini翻訳失敗: {e}")
        return 0


def get_ogp_image(url: str) -> str | None:
    """URLからOGP画像URLを取得する（GitHubはOGP APIを直接利用）"""
    # GitHub releases/repo URL → opengraph.githubassets.com で直接取得
    gh_match = re.match(r"https://github\.com/([^/]+/[^/?#]+)", url)
    if gh_match:
        full_name = gh_match.group(1)
        return f"https://opengraph.githubassets.com/1/{full_name}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as res:
            html = res.read().decode("utf-8", errors="ignore")
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', html)
        return m.group(1) if m else None
    except Exception:
        return None


def get_day_of_week(date_str: str) -> str:
    """YYYY-MM-DD から曜日（MON/TUE/.../SUN）を返す"""
    days = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return days[dt.weekday()]
    except Exception:
        return ""


def extract_daily_summary(filepath: Path) -> str:
    """テックニュースMDから今日のサマリーテキストを抽出"""
    content = filepath.read_text(encoding="utf-8")
    match = re.search(
        r"##\s*(?:📌\s*)?今日のサマリー\s*\n(.*?)(?=\n##|\Z)",
        content,
        re.DOTALL
    )
    if match:
        text = match.group(1).strip()
        # 最初の段落のみ（改行2つで切る）
        first_para = text.split("\n\n")[0].strip()
        return first_para
    return ""


if __name__ == "__main__":
    main()

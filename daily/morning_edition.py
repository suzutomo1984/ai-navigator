#!/usr/bin/env python3
"""Generate a source-checked morning edition from an articles.json snapshot."""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DAILY = Path(__file__).resolve().parent
RANKER = DAILY / "rank_with_jev.mjs"
MODEL = "gemini-3-flash-preview"
JST = ZoneInfo("Asia/Tokyo")
# 字数は目安。再生成を2回試したあとも少し外れているだけなら警告して朝刊を出す。
# 空や極端な短さ・長さだけ失敗にする（2026-10-10の要点343字、2026-10-24の一言29字・深掘り755字）。
# 許容の下限は目安下限の8割、上限は目安上限の1.5倍。
LEAD_TARGET_MIN = 15
LEAD_TARGET_MAX = 25
SUMMARY_TARGET_MIN = 350
SUMMARY_TARGET_MAX = 450
DEEP_TARGET_MIN = 800
DEEP_TARGET_MAX = 1200
LENGTH_REGENERATIONS = 2
# 照合で必須欄が欠ける失敗も、字数と同じくその場では止めない。
# 落ちた理由をログに出し、2回まで作り直す。それでも揃わなければ
# クロールした本文の抜粋で出す（2026-11-24は理由が残らず止まっていた）。
CLAIM_REGENERATIONS = 2
LEAD_EXTREME_MAX = LEAD_TARGET_MAX * 3 // 2  # 37
SUMMARY_EXTREME_MAX = SUMMARY_TARGET_MAX * 3 // 2  # 675
DEEP_EXTREME_MAX = DEEP_TARGET_MAX * 3 // 2  # 1800
_SENTENCE_PIECE = re.compile(r"[^。！？!?]+[。！？!?]?")
GTM_HEAD = '''  <!-- Google Tag Manager -->
  <script>(function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':
  new Date().getTime(),event:'gtm.js'});var f=d.getElementsByTagName(s)[0],
  j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
  'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
  })(window,document,'script','dataLayer','GTM-NNQDZVDZ');</script>
  <!-- End Google Tag Manager -->
  <script>
    // GTM移行後もJS側の gtag(...) 呼び出しを生かすためのスタブ。
    // 実体は dataLayer.push なので、GTM がそのまま受け取る。
    // ⚠️ これを消すと app.js の typeof ガードが false になり
    //    select_content / select_item が静かに停止する（JSエラーは出ない）。
    window.dataLayer = window.dataLayer || [];
    function gtag(){dataLayer.push(arguments);}
  </script>'''
GTM_NOSCRIPT = '''  <!-- Google Tag Manager (noscript) -->
  <noscript><iframe src="https://www.googletagmanager.com/ns.html?id=GTM-NNQDZVDZ"
  height="0" width="0" style="display:none;visibility:hidden"></iframe></noscript>
  <!-- End Google Tag Manager (noscript) -->'''
SITE_ORIGIN = "https://ai-navigator.dev"
# SNS のカードの画像（TOP・記事と同じサイト共通の画像。絶対 URL）。
OGP_IMAGE = f"{SITE_ORIGIN}/ogp.png"
# 旧ドメイン(ai-news-eev.pages.dev)からの来訪を独自ドメインへ転送する（TOP・記事と同じ書き方）。
# pages.dev は 301 を設定できないので、クライアント側で転送する。GTM より前に置く。
OLD_HOST_REDIRECT = (
    '<script>(function(){if(location.hostname==="ai-news-eev.pages.dev")'
    '{location.replace("https://ai-navigator.dev"+location.pathname+location.search+location.hash);}})();</script>'
)
# 号のページの head に入れる canonical・説明文・旧ドメイン転送のひとかたまり（2026-12-12 SEO 診断の 1週目）。
# 過去の号にも sync_issue_navigation が1回だけ足し、2回目以降は同じ中身で置き換える。
ISSUE_SEO_MARKERS = re.compile(r"<!-- ISSUE_SEO:start -->.*?<!-- ISSUE_SEO:end -->", re.DOTALL)
ISSUE_DESCRIPTION_LIMIT = 120
LATIN_TERM = re.compile(r"(?<![A-Za-z])[A-Z][A-Za-z0-9.+#_-]*(?:\s+[A-Z][A-Za-z0-9.+#_-]*)*")
# 空白は単位の直前だけ含める。「3.5 を」の末尾空白まで用語にすると、
# 本文の「3.5を」と一致せず、その文が落ちる。
NUMBER_TERM = re.compile(
    r"\d[\d,]*(?:\.\d+)?(?:\s?(?:時間|ドル|%|％|円|件|本|人|個|倍|年|月|日|分|秒))?"
)
_LATIN_TOKEN = re.compile(r"^[A-Za-z][A-Za-z0-9.+#_-]*$")
_DASHES = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2212\ufe58\ufe63\uff0d]")


def fail(message: str) -> "NoReturn":
    print(message.replace("\n", " "), file=sys.stderr)
    raise SystemExit(1)


def filter_candidates(articles: list[dict], target: date, edition: str) -> list[dict]:
    """Keep URL-bearing items added in the requested JST batch and dated within 3 days."""
    candidates = []
    for article in articles:
        added = article.get("addedAt")
        try:
            added_dt = datetime.fromisoformat(str(added).replace("Z", "+00:00"))
            if added_dt.tzinfo is None:
                added_dt = added_dt.replace(tzinfo=JST)
            added_day = added_dt.astimezone(JST).date()
        except (TypeError, ValueError):
            continue
        if added_day != target:
            continue
        hour = added_dt.astimezone(JST).hour
        if (edition == "am" and hour >= 12) or (edition == "pm" and hour < 12):
            continue
        url = str(article.get("url") or "")
        if urlparse(url).scheme not in {"http", "https"} or not urlparse(url).netloc:
            continue
        try:
            published = date.fromisoformat(str(article.get("date", ""))[:10])
        except ValueError:
            continue
        age = (target - published).days
        if not 0 <= age <= 3:
            continue
        candidates.append(article)
    return candidates


def score_candidate(actionable: float, plain: float, needs_coding: float, is_promo: float) -> float:
    return (0.4 * actionable + 0.25 * plain + 0.35 * (1 - needs_coding)) * (1 - 0.5 * is_promo)


def run_jev(candidates: list[dict]) -> list[dict]:
    if not candidates:
        fail("朝刊候補が0件です")
    with tempfile.TemporaryDirectory(prefix="morning-edition-") as temp:
        in_path = Path(temp) / "candidates.json"
        out_path = Path(temp) / "ranked.json"
        in_path.write_text(json.dumps(candidates, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run(
            ["node", str(RANKER), str(in_path), str(out_path)],
            cwd=ROOT, capture_output=True, text=True, timeout=600,
        )
        if result.returncode != 0:
            fail("Jev選定に失敗しました: " + (result.stderr.strip() or result.stdout.strip() or "node error"))
        try:
            ranked = json.loads(out_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            fail(f"Jev選定結果を読めません: {exc}")
    if ranked.get("failed_batches"):
        fail("Jev選定に失敗しました: 1つ以上の評価バッチが失敗")
    return ranked["results"]


def crawl_body(article: dict) -> tuple[str, str]:
    url = article["url"]
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0 AI-Navigator-MorningEdition/1.0"}, timeout=25)
    if response.ok:
        soup = BeautifulSoup(response.text, "html.parser")
        for node in soup.select("script,style,noscript,header,footer,nav,aside,form,svg"):
            node.decompose()
        nodes = soup.select("article, main, [itemprop='articleBody'], .article-body, .entry-content, .post-content")
        text = max((node.get_text(" ", strip=True) for node in nodes), key=len, default=soup.get_text(" ", strip=True))
        text = re.sub(r"\s+", " ", text).strip()[:14000]
        if len(text) >= 300:
            return text, "article page"
    if "note.com/" in url:
        note_key = url.rstrip("/").split("/")[-1].removeprefix("n/")
        note = requests.get(f"https://note.com/api/v3/notes/{note_key}", timeout=25)
        note.raise_for_status()
        payload = note.json().get("data") or {}
        body = BeautifulSoup(payload.get("body") or "", "html.parser")
        text = re.sub(r"\s+", " ", body.get_text(" ", strip=True)).strip()[:14000]
        if len(text) >= 300:
            return text, "note public API body"
        if payload.get("can_read") is False:
            raise ValueError(f"有料記事のため本文を取得できません ({article.get('id', 'unknown')})")
    response.raise_for_status()
    raise ValueError(f"記事本文を取得できません ({article.get('id', 'unknown')})")


def collect_readable_bodies(ranked_on_topic: list[dict], needed: int = 5) -> tuple[list[dict], list[str], list[dict], list[dict]]:
    """順位順に本文を読み、必要な本数まで集める。1本の失敗では止めない。"""
    readable: list[dict] = []
    bodies: list[str] = []
    crawl: list[dict] = []
    skipped: list[dict] = []
    for article in ranked_on_topic:
        if len(readable) >= needed:
            break
        try:
            body, method = crawl_body(article)
        except (requests.RequestException, ValueError, KeyError) as exc:
            skipped.append({"id": article.get("id"), "url": article.get("url"), "error": type(exc).__name__})
            print(f"記事本文をスキップ: {article.get('id')} ({type(exc).__name__})", file=sys.stderr)
            continue
        readable.append(article)
        bodies.append(body)
        crawl.append({
            "index": len(readable),
            "id": article.get("id"),
            "url": article.get("url"),
            "chars": len(body),
            "method": method,
        })
    return readable, bodies, crawl, skipped


def edition_selection(ranked_on_topic: list[dict], body_articles: list[dict], limit: int = 10) -> list[dict]:
    """掲載は Jev 順を保つ。本文の根拠が上位10本の外なら、その記事を掲載に含める。"""
    selected = list(ranked_on_topic[:limit])
    selected_keys = {str(article.get("id") or article.get("url")) for article in selected}
    missing = [article for article in body_articles if str(article.get("id") or article.get("url")) not in selected_keys]
    if not missing:
        return selected
    merged: list[dict] = []
    seen: set[str] = set()
    for article in body_articles + selected:
        key = str(article.get("id") or article.get("url"))
        if key in seen:
            continue
        seen.add(key)
        merged.append(article)
        if len(merged) >= limit:
            break
    return merged


def parse_gemini_json(text: object) -> dict:
    """Geminiの返答からJSONオブジェクトを取り出す。

    コードフェンスや前後の説明文が付いていても読む。2026-10-15はここが
    JSONDecodeError になり、朝刊全体が止まっていた。
    """
    if not isinstance(text, str):
        raise json.JSONDecodeError("Geminiの返答が文字列ではありません", "", 0)
    raw = text.strip().lstrip("\ufeff")
    candidates: list[str] = []

    def add(candidate: object) -> None:
        if not isinstance(candidate, str):
            return
        cleaned = candidate.strip()
        if cleaned and cleaned not in candidates:
            candidates.append(cleaned)

    add(raw)
    add(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE))
    for match in re.finditer(r"```(?:json)?\s*(.*?)```", raw, flags=re.IGNORECASE | re.DOTALL):
        add(match.group(1))

    decoder = json.JSONDecoder()
    errors: list[json.JSONDecodeError] = []

    def parse_one(candidate: str) -> dict | None:
        try:
            value, _ = decoder.raw_decode(candidate)
        except json.JSONDecodeError as exc:
            errors.append(exc)
        else:
            if isinstance(value, dict):
                return value
            errors.append(json.JSONDecodeError("JSONの最上位がオブジェクトではありません", candidate, 0))
            return None
        start = candidate.find("{")
        if start > 0:
            try:
                value, _ = decoder.raw_decode(candidate[start:])
            except json.JSONDecodeError as exc:
                errors.append(exc)
            else:
                if isinstance(value, dict):
                    return value
                errors.append(json.JSONDecodeError("JSONの最上位がオブジェクトではありません", candidate[start:], 0))
        return None

    for candidate in candidates:
        parsed = parse_one(candidate)
        if parsed is not None:
            return parsed
    if errors:
        raise errors[-1]
    raise json.JSONDecodeError("JSONを解釈できません", raw, 0)


def generate_copy(selected: list[dict], bodies: list[str], refinement: str = "") -> dict:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        fail("GEMINI_API_KEY が設定されていません")
    prompt = """あなたは中小企業の非エンジニア実務者向け朝刊の編集者です。渡した上位5本の記事の本文・題名・媒体名だけを根拠に文章を作成してください。
最重要: 渡した本文・題名・媒体名の範囲を超えて書くな。外部知識、推測、一般論、因果関係、予測、助言を追加しない。
JSONのみ。各文章を文単位に分け、各文に根拠記事番号 sources と、本文から逐語で抜いた固有名詞・数値の evidence_terms を付ける。
形式: {"lead_line":{"text":"15〜25字","sources":[1],"evidence_terms":[]},"summary":[{"text":"...","sources":[1],"evidence_terms":[]}],"deep_topics":[{"heading":"◆...","sentences":[{"text":"...","sources":[1],"evidence_terms":[]}]}]}
sourcesは1から5の整数の配列だけを使う。0や文字列は不可。根拠語は本文・題名・媒体名と完全一致する表記にする。数値の桁区切りや空白を足さない。
文字数はPythonのlen相当で数える。要点は350〜450字（7〜9文、各文45〜60字を目安）。「ここまで読めば今日はOK。」はHTML側で加える固定文なので要点には含めない。深掘りは3トピック、合計800〜1200字（各トピック4〜5文を目安）。短すぎないよう文字数を満たすこと。
"""
    body = "\n\n".join(
        f"【記事{i}】\n題名: {a.get('title','')}\n媒体: {a.get('source','')}\n本文:\n{text}"
        for i, (a, text) in enumerate(zip(selected[:5], bodies), 1)
    )
    payload = {"contents": [{"parts": [{"text": prompt + ("\n\n修正指示: " + refinement if refinement else "") + "\n\n" + body}]}],
               "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
    parse_failures = 0
    timeout_failures = 0
    for _ in range(5):
        try:
            response = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={key}",
                json=payload, timeout=300,
            )
        except requests.Timeout:
            timeout_failures += 1
            if timeout_failures > 1:
                raise
            continue
        response.raise_for_status()
        try:
            text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
            return parse_gemini_json(text)
        except (KeyError, TypeError, IndexError, json.JSONDecodeError) as exc:
            parse_failures += 1
            if parse_failures >= 3:
                raise
            print(
                f"Geminiの返答をJSONとして読めなかったため再試行します: {type(exc).__name__}: {str(exc)[:120]}",
                file=sys.stderr,
            )
    fail("Gemini文章生成の返答を解釈できませんでした")


class IncompleteEdition(ValueError):
    """照合後に今日の一言・要点・深掘り3本が揃わなかった。"""

    def __init__(self, copy: dict, claim_check: dict):
        self.copy = copy
        self.claim_check = claim_check
        super().__init__(f"照合後に必須の朝刊文章が残りませんでした（{_missing_sections(copy)}）")


def _missing_sections(copy: dict) -> str:
    missing = []
    if not copy.get("lead_line"):
        missing.append("今日の一言")
    if not copy.get("summary"):
        missing.append("要点")
    count = len(copy.get("deep_topics") or [])
    if count != 3:
        missing.append(f"深掘り{count}本")
    return "、".join(missing) or "必須欄"


def _scan_text(text: str) -> str:
    return _DASHES.sub("-", unicodedata.normalize("NFKC", str(text)))


def _normalize_match_text(text: str) -> str:
    """表記ゆれを揃えてから部分一致する。意味の違う単位は残す。"""
    text = _scan_text(text).casefold()
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = re.sub(r"\s+", "", text)
    return text


def _term_found(term: str, normalized_source: str) -> bool:
    raw = str(term).strip()
    if not raw:
        return False
    if _normalize_match_text(raw) in normalized_source:
        return True
    pieces = [piece for piece in re.split(r"\s+", raw) if piece]
    # 「OpenAI ChatGPT」のように並んだ英字名は、隣接していなくても各語があれば通す。
    # 「100 円」は空白を除いた全体で見る。円だけが本文にあれば通る、にはしない。
    if len(pieces) > 1 and all(_LATIN_TOKEN.match(piece) for piece in pieces):
        return all(_normalize_match_text(piece) in normalized_source for piece in pieces)
    return False


def _source_number_ok(number: object) -> bool:
    # True は 1 として従来どおり通す。False は 0 なので落とす。
    if isinstance(number, bool):
        return number is True
    return isinstance(number, int) and 1 <= number <= 5


def _coerce_sources(sources: object) -> tuple[list | None, str | None]:
    """sources を整数の配列に揃える。揃えられないときは文を落とす理由を返す。"""
    if isinstance(sources, bool):
        values: list = [sources]
    elif isinstance(sources, int):
        values = [sources]
    elif isinstance(sources, float) and sources.is_integer():
        values = [int(sources)]
    elif isinstance(sources, str):
        values = [sources]
    elif isinstance(sources, list):
        values = list(sources)
    else:
        return None, "根拠記事番号がありません"
    if not values:
        return None, "根拠記事番号がありません"
    coerced: list = []
    for item in values:
        if isinstance(item, bool):
            coerced.append(item)
            continue
        if isinstance(item, int):
            coerced.append(item)
            continue
        if isinstance(item, float) and item.is_integer():
            coerced.append(int(item))
            continue
        if isinstance(item, str):
            folded = unicodedata.normalize("NFKC", item).strip()
            if re.fullmatch(r"[0-9]+", folded):
                coerced.append(int(folded))
                continue
        return None, "根拠記事番号が1〜5の整数ではありません"
    if not all(_source_number_ok(number) for number in coerced):
        shown = ",".join(str(number) for number in coerced)
        return coerced, f"根拠記事番号が1〜5ではありません: {shown}"
    return coerced, None


def _evidence_terms(evidence: object) -> list[str]:
    if isinstance(evidence, str):
        evidence = [evidence]
    if not isinstance(evidence, list):
        return []
    return [item.strip() for item in evidence if isinstance(item, str) and item.strip()]


def _sentence(
    text: str,
    sources: object,
    evidence_terms: object,
    normalized_source: str,
) -> tuple[bool, list[dict], str]:
    scan = _scan_text(text)
    terms = set(_evidence_terms(evidence_terms))
    terms.update(LATIN_TERM.findall(scan))
    terms.update(NUMBER_TERM.findall(scan))
    checks = [
        {"term": term, "found": _term_found(term, normalized_source)}
        for term in sorted(terms)
        if str(term).strip()
    ]
    missing = [item["term"] for item in checks if not item["found"]]
    _coerced, source_error = _coerce_sources(sources)
    reasons = []
    if source_error:
        reasons.append(source_error)
    if missing:
        shown = "、".join(str(term) for term in missing[:8])
        reasons.append(f"本文に無い語: {shown}")
    if reasons:
        return False, checks, "。".join(reasons)
    return True, checks, ""


def _log_dropped(dropped: list[dict]) -> None:
    for item in dropped:
        text = str(item.get("text") or "").replace("\n", " ")
        short = text if len(text) <= 40 else text[:40] + "…"
        reason = item.get("reason") or "照合できません"
        print(f"照合で除外: {item.get('section')}: {reason} 「{short}」", file=sys.stderr)


def _verification_corpus(bodies: list[str], articles: list[dict] | None) -> str:
    parts: list[str] = []
    for article in articles or []:
        if not isinstance(article, dict):
            continue
        for key in ("title", "source"):
            value = str(article.get(key) or "").strip()
            if value:
                parts.append(value)
    parts.extend(str(body or "") for body in bodies)
    return "\n".join(parts)


def _sentence_items(value: object) -> list:
    if isinstance(value, dict):
        return [value]
    if isinstance(value, str):
        return [{"text": value}]
    if isinstance(value, list):
        return value
    return []


def _topic_sentence_items(topic: dict) -> list:
    raw = topic.get("sentences")
    if isinstance(raw, list):
        return raw
    # sentences が無く、トピック直下に text がある形でも1文として照合する。
    if isinstance(topic.get("text"), str):
        return [{
            "text": topic.get("text"),
            "sources": topic.get("sources", []),
            "evidence_terms": topic.get("evidence_terms", []),
        }]
    return []


def _sentences_for_source_index(sentences: list) -> list:
    rows = []
    for sentence in sentences:
        if not isinstance(sentence, dict):
            rows.append(sentence)
            continue
        row = dict(sentence)
        coerced, _error = _coerce_sources(row.get("sources"))
        if coerced:
            row["sources"] = coerced
        rows.append(row)
    return rows


def verify_and_filter(
    content: dict,
    bodies: list[str],
    articles: list[dict] | None = None,
) -> tuple[dict, dict]:
    if not isinstance(content, dict):
        content = {}
    normalized_source = _normalize_match_text(_verification_corpus(bodies, articles))
    dropped: list[dict] = []
    checked: list[dict] = []

    def retain(item: object, label: str) -> str:
        if not isinstance(item, dict):
            text = item.strip() if isinstance(item, str) else ""
            reason = "文の形式がオブジェクトではありません"
            checked.append({"section": label, "text": text, "terms": [], "verified": False})
            dropped.append({"section": label, "text": text, "unsupported_terms": [], "reason": reason})
            return ""
        text = str(item.get("text") or "").strip()
        if not text:
            reason = "文章が空です"
            checked.append({"section": label, "text": text, "terms": [], "verified": False})
            dropped.append({"section": label, "text": text, "unsupported_terms": [], "reason": reason})
            return ""
        ok, terms, reason = _sentence(text, item.get("sources", []), item.get("evidence_terms", []), normalized_source)
        checked.append({"section": label, "text": text, "terms": terms, "verified": ok})
        if not ok:
            dropped.append({
                "section": label,
                "text": text,
                "unsupported_terms": [term["term"] for term in terms if not term["found"]],
                "reason": reason,
            })
            return ""
        return text

    lead_in = content.get("lead_line", {})
    if isinstance(lead_in, str):
        lead_in = {"text": lead_in}
    elif not isinstance(lead_in, dict):
        lead_in = {}
    lead = retain(lead_in, "lead_line")
    summary = [sentence for sentence in (retain(item, "summary") for item in _sentence_items(content.get("summary", []))) if sentence]
    topics_in = content.get("deep_topics") or []
    if isinstance(topics_in, dict):
        topics_in = [topics_in]
    if not isinstance(topics_in, list):
        topics_in = []
    topics = []
    for index, topic in enumerate(topics_in, 1):
        if not isinstance(topic, dict):
            retain(topic, f"deep_topics[{index}]")
            continue
        raw_sentences = _topic_sentence_items(topic)
        sentences = [sentence for sentence in (retain(item, f"deep_topics[{index}]") for item in raw_sentences) if sentence]
        if not sentences:
            continue
        row = {"heading": topic.get("heading", ""), "text": "".join(sentences)}
        source_index = topic_source_index(_sentences_for_source_index(raw_sentences))
        if source_index is not None:
            row["source_index"] = source_index
        topics.append(row)
    result = {"lead_line": lead, "summary": "".join(summary), "deep_topics": topics}
    report = {
        "model": MODEL,
        "checked_sentence_count": len(checked),
        "dropped_sentences": dropped,
        "checks": checked,
    }
    if lead and summary and len(topics) > 3:
        report["verification_warnings"] = [f"深掘りが{len(topics)}本あったため、先の3本だけ採用します"]
        result["deep_topics"] = topics[:3]
    _log_dropped(dropped)
    if not result["lead_line"] or not result["summary"] or len(result["deep_topics"]) != 3:
        raise IncompleteEdition(result, report)
    return result, report


def topic_source_index(sentences: object) -> int | None:
    """深掘りの全文が同じ記事番号1つだけを指すとき、その番号を返す。

    番号は Gemini に渡した本文の順（【記事1】から）。文ごとに記事が違う、
    1文が複数記事、番号が無い・不正なときは None。推測で1本に寄せない。
    落ちた文も含めて見る。残った文だけを見ると、見出しが複数記事のまま
    1本に紐づくことがある。
    """
    if not isinstance(sentences, list) or not sentences:
        return None
    chosen: int | None = None
    for sentence in sentences:
        if not isinstance(sentence, dict):
            return None
        raw = sentence.get("sources")
        if not isinstance(raw, list) or not raw:
            return None
        numbers: set[int] = set()
        for item in raw:
            if isinstance(item, bool) or not isinstance(item, int):
                return None
            numbers.add(item)
        if len(numbers) != 1:
            return None
        number = next(iter(numbers))
        if not 1 <= number <= 5:
            return None
        if chosen is None:
            chosen = number
        elif chosen != number:
            return None
    return chosen


def bind_topic_source_urls(topics: list[dict], articles: list[dict]) -> None:
    """source_index を、本文を渡した記事リストの URL に置き換える。

    掲載の「選んだ記事」の並びでは引かない。その並びは本文取得に失敗した記事を
    挟むことがあり、【記事N】と一致しない。
    """
    for topic in topics:
        if not isinstance(topic, dict):
            continue
        index = topic.get("source_index")
        url = ""
        if isinstance(index, int) and not isinstance(index, bool) and 1 <= index <= len(articles):
            url = str(articles[index - 1].get("url") or "").strip()
        if url:
            topic["source_url"] = url
        else:
            topic.pop("source_url", None)


def length_issues(content: dict) -> dict[str, str]:
    lead_len = len(content["lead_line"])
    summary_len = len(content["summary"])
    deep_len = sum(len(topic["text"]) for topic in content["deep_topics"])
    issues: dict[str, str] = {}
    if not LEAD_TARGET_MIN <= lead_len <= LEAD_TARGET_MAX:
        issues["lead_line"] = f"今日の一言は{lead_len}字（{LEAD_TARGET_MIN}〜{LEAD_TARGET_MAX}字に調整）"
    if not SUMMARY_TARGET_MIN <= summary_len <= SUMMARY_TARGET_MAX:
        issues["summary"] = f"要点は{summary_len}字（{SUMMARY_TARGET_MIN}〜{SUMMARY_TARGET_MAX}字に調整）"
    if not DEEP_TARGET_MIN <= deep_len <= DEEP_TARGET_MAX:
        issues["deep"] = f"深掘りは{deep_len}字（{DEEP_TARGET_MIN}〜{DEEP_TARGET_MAX}字に調整）"
    return issues


def copy_length_problem(content: dict) -> str | None:
    issues = list(length_issues(content).values())
    return "。".join(issues) if issues else None


def summary_soft_floor() -> int:
    """空・極端に短い要点と、目安を少し下回るだけの要点の境目。下限の8割。"""
    return SUMMARY_TARGET_MIN * 4 // 5


def lead_soft_floor() -> int:
    """空・極端に短い今日の一言と、目安を少し下回るだけの境目。下限の8割。"""
    return LEAD_TARGET_MIN * 4 // 5


def deep_soft_floor() -> int:
    """空・極端に短い深掘りと、目安を少し下回るだけの境目。下限の8割。"""
    return DEEP_TARGET_MIN * 4 // 5


def _trim_summary_at_sentence(text: str, limit: int) -> str:
    pieces = [piece for piece in _SENTENCE_PIECE.findall(text) if piece]
    if len(pieces) <= 1:
        return ""
    kept = ""
    for piece in pieces:
        if len(kept) + len(piece) > limit:
            break
        kept += piece
    return kept


def soften_summary(summary: str) -> tuple[str, str | None]:
    """目安を外れた要点を、壊れていなければ朝刊に載せられる形にする。

    空、または下限の8割未満のときだけ ValueError。上限超過は、文の区切りで
    目安内に収まるときだけ丸める。それ以外の超過は極端でなければそのまま通す。
    """
    text = str(summary or "").strip()
    length = len(text)
    floor = summary_soft_floor()
    if length < floor:
        raise ValueError(f"要点は{length}字（{floor}字未満のため不採用）")
    if SUMMARY_TARGET_MIN <= length <= SUMMARY_TARGET_MAX:
        return text, None
    if length < SUMMARY_TARGET_MIN:
        return text, (
            f"要点は{length}字で目安{SUMMARY_TARGET_MIN}〜{SUMMARY_TARGET_MAX}字を下回っていますが、"
            f"下限の8割（{floor}字）以上のため採用します"
        )
    trimmed = _trim_summary_at_sentence(text, SUMMARY_TARGET_MAX)
    if trimmed and SUMMARY_TARGET_MIN <= len(trimmed) <= SUMMARY_TARGET_MAX:
        return trimmed, (
            f"要点は{length}字で上限{SUMMARY_TARGET_MAX}字を超えたため、文の区切りで{len(trimmed)}字に丸めました"
        )
    if length <= SUMMARY_EXTREME_MAX:
        return text, (
            f"要点は{length}字で目安{SUMMARY_TARGET_MIN}〜{SUMMARY_TARGET_MAX}字を超えていますが、"
            "極端ではないため採用します"
        )
    if trimmed and len(trimmed) >= floor and len(trimmed) < length:
        return trimmed, (
            f"要点は{length}字で上限を大きく超えたため、文の区切りで{len(trimmed)}字に丸めました"
        )
    return text, (
        f"要点は{length}字で目安{SUMMARY_TARGET_MIN}〜{SUMMARY_TARGET_MAX}字を大きく超えていますが、"
        "文の区切りで丸められないため採用します"
    )


def soften_lead(lead: str) -> tuple[str, str | None]:
    """目安を外れた今日の一言を、壊れていなければ朝刊に載せられる形にする。

    空、下限の8割未満、上限の1.5倍を超えるときは ValueError。
    その間で目安から外れているだけなら、切らずに警告つきで採用する。
    """
    text = str(lead or "").strip()
    length = len(text)
    floor = lead_soft_floor()
    if length < floor or length > LEAD_EXTREME_MAX:
        raise ValueError(f"今日の一言は{length}字（{floor}〜{LEAD_EXTREME_MAX}字の範囲外のため不採用）")
    if LEAD_TARGET_MIN <= length <= LEAD_TARGET_MAX:
        return text, None
    if length < LEAD_TARGET_MIN:
        return text, (
            f"今日の一言は{length}字で目安{LEAD_TARGET_MIN}〜{LEAD_TARGET_MAX}字を下回っていますが、"
            f"下限の8割（{floor}字）以上のため採用します"
        )
    return text, (
        f"今日の一言は{length}字で目安{LEAD_TARGET_MIN}〜{LEAD_TARGET_MAX}字を超えていますが、"
        "極端ではないため採用します"
    )


def _topic_sentences(text: str) -> list[str]:
    pieces = [piece for piece in _SENTENCE_PIECE.findall(text) if piece]
    if pieces:
        return pieces
    return [text] if text else []


def _trim_deep_to_limit(topics: list[dict], limit: int) -> list[dict] | None:
    """末尾の文から順に落として、合計が limit 以下になるまで短くする。

    各トピックは1文以上残す。空のトピックがある、または1文ずつでは
    limit 以下にできないときは None。
    """
    pieces: list[list[str]] = []
    for topic in topics:
        found = _topic_sentences(str(topic.get("text") or ""))
        if not found:
            return None
        pieces.append(found)
    original = sum(len("".join(parts)) for parts in pieces)
    if original <= limit:
        return None
    while sum(len("".join(parts)) for parts in pieces) > limit:
        donor = next((i for i in range(len(pieces) - 1, -1, -1) if len(pieces[i]) > 1), None)
        if donor is None:
            return None
        pieces[donor].pop()
    trimmed: list[dict] = []
    for topic, parts in zip(topics, pieces):
        row = dict(topic)
        row["text"] = "".join(parts)
        trimmed.append(row)
    return trimmed


def _deep_length(topics: list[dict]) -> int:
    return sum(len(str(topic.get("text") or "")) for topic in topics)


def soften_deep(topics: list[dict]) -> tuple[list[dict], str | None]:
    """目安を外れた深掘りを、壊れていなければ朝刊に載せられる形にする。

    空、下限の8割未満は ValueError。上限超過は、文の区切りで目安内に
    収まるときだけ丸める。上限の1.5倍以内なら警告して通す。それを超え、
    文の区切りでも収まらないときは ValueError。
    """
    rows = []
    for topic in topics:
        row = dict(topic)
        row["text"] = str(row.get("text") or "").strip()
        rows.append(row)
    length = _deep_length(rows)
    floor = deep_soft_floor()
    if length < floor:
        raise ValueError(f"深掘りは{length}字（{floor}字未満のため不採用）")
    if DEEP_TARGET_MIN <= length <= DEEP_TARGET_MAX:
        return rows, None
    if length < DEEP_TARGET_MIN:
        return rows, (
            f"深掘りは{length}字で目安{DEEP_TARGET_MIN}〜{DEEP_TARGET_MAX}字を下回っていますが、"
            f"下限の8割（{floor}字）以上のため採用します"
        )
    trimmed = _trim_deep_to_limit(rows, DEEP_TARGET_MAX)
    if trimmed:
        trimmed_len = _deep_length(trimmed)
        if DEEP_TARGET_MIN <= trimmed_len <= DEEP_TARGET_MAX:
            return trimmed, (
                f"深掘りは{length}字で上限{DEEP_TARGET_MAX}字を超えたため、文の区切りで{trimmed_len}字に丸めました"
            )
    if length <= DEEP_EXTREME_MAX:
        return rows, (
            f"深掘りは{length}字で目安{DEEP_TARGET_MIN}〜{DEEP_TARGET_MAX}字を超えていますが、"
            "極端ではないため採用します"
        )
    trimmed = _trim_deep_to_limit(rows, DEEP_EXTREME_MAX)
    if trimmed:
        trimmed_len = _deep_length(trimmed)
        if floor <= trimmed_len <= DEEP_EXTREME_MAX and trimmed_len < length:
            return trimmed, (
                f"深掘りは{length}字で上限を大きく超えたため、文の区切りで{trimmed_len}字に丸めました"
            )
    raise ValueError(f"深掘りは{length}字（{DEEP_EXTREME_MAX}字を超え、文の区切りで丸められないため不採用）")


def _soften_length_field(copy: dict, key: str) -> str | None:
    if key == "lead_line":
        text, warning = soften_lead(copy["lead_line"])
        copy["lead_line"] = text
        return warning
    if key == "summary":
        text, warning = soften_summary(copy["summary"])
        copy["summary"] = text
        return warning
    if key == "deep":
        topics, warning = soften_deep(copy["deep_topics"])
        copy["deep_topics"] = topics
        return warning
    raise ValueError(f"未知の文字数項目です: {key}")


def esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def issue_rows(editions: list[dict]) -> list[dict]:
    """Return unique, valid issues in newest-first order."""
    rows = {}
    for row in editions:
        issue_date = str(row.get("date", ""))
        issue_type = str(row.get("edition", ""))
        if issue_type not in {"am", "pm"}:
            continue
        try:
            date.fromisoformat(issue_date)
        except ValueError:
            continue
        rows[(issue_date, issue_type)] = row
    return sorted(rows.values(), key=lambda row: (row["date"], row["edition"]), reverse=True)


def issue_title(row: dict) -> str:
    day_names = "月火水木金土日"
    issue_day = date.fromisoformat(row["date"])
    label = "朝刊" if row["edition"] == "am" else "夕刊"
    return f"{issue_day.year}年{issue_day.month}月{issue_day.day}日（{day_names[issue_day.weekday()]}）{label}"


def render_issue_navigation(current: dict, editions: list[dict]) -> str:
    """Render previous and next issue links as crawlable static HTML."""
    rows = issue_rows(editions)
    keys = [(row["date"], row["edition"]) for row in rows]
    current_key = (current["date"], current["edition"])
    if current_key not in keys:
        return ""
    index = keys.index(current_key)
    previous = rows[index + 1] if index + 1 < len(rows) else None
    following = rows[index - 1] if index > 0 else None
    links = []
    if previous:
        links.append(f'<a class="issue-nav-link" href="{esc(previous["date"])}-{esc(previous["edition"])}.html"><span>← 前の号</span><small>{esc(issue_title(previous))}</small></a>')
    if following:
        links.append(f'<a class="issue-nav-link issue-nav-link--next" href="{esc(following["date"])}-{esc(following["edition"])}.html"><span>次の号 →</span><small>{esc(issue_title(following))}</small></a>')
    if not links:
        return ""
    return """<!-- EDITION_NAV:start -->
<style>.issue-nav{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:34px 0 10px;padding-top:18px;border-top:1px solid var(--rule)}.issue-nav-link{display:flex;flex-direction:column;gap:3px;padding:12px 14px;border:1px solid var(--rule);text-decoration:none;color:var(--ink)}.issue-nav-link span{font-weight:700;color:var(--brand-red)}.issue-nav-link small{font-size:11px;color:var(--ink-muted)}.issue-nav-link--next{text-align:right;grid-column:2}.issue-nav-link:hover{border-color:var(--brand-red)}@media(max-width:520px){.issue-nav{gap:8px}.issue-nav-link{padding:10px}.issue-nav-link small{font-size:10px}}</style>
<nav class="issue-nav" aria-label="号を移動">""" + "".join(links) + "</nav>\n<!-- EDITION_NAV:end -->"


def sync_issue_navigation(editions: list[dict], output_dir: Path) -> None:
    """Refresh navigation and add GTM to every already-generated issue page."""
    markers = re.compile(r"<!-- EDITION_NAV:start -->.*?<!-- EDITION_NAV:end -->", re.DOTALL)
    for row in issue_rows(editions):
        page_path = output_dir / f'{row["date"]}-{row["edition"]}.html'
        if not page_path.is_file():
            continue
        page = page_path.read_text(encoding="utf-8")
        navigation = render_issue_navigation(row, editions)
        if markers.search(page):
            updated = markers.sub(lambda _: navigation, page)
        elif navigation:
            footer = re.search(r"<footer\b", page, re.IGNORECASE)
            position = footer.start() if footer else page.lower().rfind("</body>")
            if position < 0:
                raise ValueError(f"号ナビゲーションを挿入できません: {page_path}")
            updated = page[:position] + navigation + page[position:]
        else:
            updated = page
        updated = ensure_issue_gtm(updated, page_path)
        updated = ensure_issue_seo_head(updated, row, page_path)
        if updated != page:
            page_path.write_text(updated, encoding="utf-8")


def issue_canonical(row: dict) -> str:
    """号の正規 URL。sitemap と Cloudflare の 308 の先に合わせて拡張子を付けない。"""
    return f'{SITE_ORIGIN}/daily/{row["date"]}-{row["edition"]}'


def _one_line(value: object) -> str:
    return " ".join(str(value or "").split())


def issue_description(row: dict) -> str:
    """号の説明文。号の日付・一言（leadLine）・要点の抜粋（summaryExcerpt）から作り、文の切れ目で丸める。"""
    parts = [issue_title(row)]
    for value in (row.get("leadLine"), row.get("summaryExcerpt")):
        text = _one_line(value)
        if text:
            parts.append(text)
    if len(parts) == 1:
        parts.append("生成AI・業務効率化のニュースから、仕事に役立つ話題を選んでまとめた号です")
    text = ""
    for part in parts:
        if text and not text.endswith(("。", "！", "？", "!", "?")):
            text += "。"
        text += part
    if len(text) <= ISSUE_DESCRIPTION_LIMIT:
        return text
    kept = ""
    for piece in _SENTENCE_PIECE.findall(text):
        if len(kept) + len(piece) > ISSUE_DESCRIPTION_LIMIT:
            break
        kept += piece
    if len(kept) >= ISSUE_DESCRIPTION_LIMIT // 2:
        return kept
    return text[: ISSUE_DESCRIPTION_LIMIT - 1] + "…"


def issue_seo_head(row: dict) -> str:
    """号の head に入れるひとかたまり（旧ドメイン転送・説明文・canonical・SNS のカード）。

    SNS のカード（2026-12-12 SEO 診断の 2週目）は、X などで共有した時に画像と題が出るように入れる。
    og:url は canonical と、og:description は meta description と同じ文。画像はサイト共通の ogp.png。
    twitter は記事ページ（build_articles.py）と同じく card・title・description（号に固有の画像は無いので
    twitter:image は付けず、X は og:image を使う）。
    """
    title = f"{issue_title(row)}｜AI Navigator"
    description = esc(issue_description(row))
    canonical = esc(issue_canonical(row))
    return (
        "<!-- ISSUE_SEO:start -->"
        + OLD_HOST_REDIRECT
        + f'<meta name="description" content="{description}">'
        + f'<link rel="canonical" href="{canonical}">'
        + f'<meta property="og:title" content="{esc(title)}">'
        + f'<meta property="og:description" content="{description}">'
        + '<meta property="og:type" content="article">'
        + f'<meta property="og:url" content="{canonical}">'
        + f'<meta property="og:image" content="{OGP_IMAGE}">'
        + '<meta name="twitter:card" content="summary_large_image">'
        + f'<meta name="twitter:title" content="{esc(title)}">'
        + f'<meta name="twitter:description" content="{description}">'
        + "<!-- ISSUE_SEO:end -->"
    )


def ensure_issue_seo_head(page: str, row: dict, page_path: Path) -> str:
    """過去の号に canonical・説明文・旧ドメイン転送を足す。既にあれば同じ材料で置き換える（何度かけても同じ）。"""
    block = issue_seo_head(row)
    if ISSUE_SEO_MARKERS.search(page):
        return ISSUE_SEO_MARKERS.sub(lambda _: block, page, count=1)
    # 転送は GTM より前に効かせたいので、viewport の meta の直後（GTM より前）に入れる。
    viewport = re.search(r'<meta\b(?=[^>]*\bname\s*=\s*["\']viewport["\'])[^>]*>', page, re.IGNORECASE)
    if viewport:
        position = viewport.end()
    else:
        head_open = re.search(r"<head\b[^>]*>", page, re.IGNORECASE)
        if not head_open:
            raise ValueError(f"canonical を挿入できる head がありません: {page_path}")
        position = head_open.end()
    return page[:position] + block + page[position:]


def ensure_issue_gtm(page: str, page_path: Path) -> str:
    """Add the shared GTM snippets to an existing issue page once."""
    if "GTM-NNQDZVDZ" in page:
        return page

    color_scheme = re.search(
        r'<meta\b(?=[^>]*\bname\s*=\s*["\']color-scheme["\'])[^>]*>',
        page,
        re.IGNORECASE,
    )
    if color_scheme:
        head_position = color_scheme.end()
    else:
        head_close = re.search(r"</head\s*>", page, re.IGNORECASE)
        if not head_close:
            raise ValueError(f"GTMを挿入できるheadがありません: {page_path}")
        head_position = head_close.start()

    body_open = re.search(r"<body\b[^>]*>", page, re.IGNORECASE)
    if not body_open:
        raise ValueError(f"GTMを挿入できるbodyがありません: {page_path}")

    updated = page[:head_position] + GTM_HEAD + page[head_position:]
    body_open = re.search(r"<body\b[^>]*>", updated, re.IGNORECASE)
    assert body_open is not None
    body_position = body_open.end()
    return updated[:body_position] + GTM_NOSCRIPT + updated[body_position:]


def render_archive_html(editions: list[dict]) -> str:
    """Render the back-issue list as a static, newest-first page."""
    cards = []
    # 一覧は朝刊だけを載せる（2026-06 の夕刊ページは残すが一覧には出さない）。
    morning_rows = [row for row in issue_rows(editions) if row["edition"] == "am"]
    for index, row in enumerate(morning_rows):
        issue_type = "朝刊"
        title = issue_title(row)
        href = f'{esc(row["date"])}-{esc(row["edition"])}.html'
        lead = esc(row.get("leadLine") or title)
        excerpt = esc(row.get("summaryExcerpt", ""))
        badge = '<span class="archive-latest">最新号</span>' if index == 0 else ""
        latest_class = " archive-card--latest" if index == 0 else ""
        cards.append(f'<article class="archive-card{latest_class}"><div class="archive-meta">{badge}<span>{esc(title)}</span><span class="archive-kind">{issue_type}</span></div><h2><a href="{href}">{lead}</a></h2><p>{excerpt}</p><a class="archive-read" href="{href}">この号を読む →</a></article>')
    empty = '<p class="archive-empty">朝刊を準備しています。</p>' if not cards else ""
    return f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{OLD_HOST_REDIRECT}<meta name="color-scheme" content="light">{GTM_HEAD}<title>朝刊の一覧｜AI Navigator</title><meta name="description" content="AI Navigator の朝刊バックナンバー一覧。"><link rel="canonical" href="https://ai-navigator.dev/daily/"><link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;600;700&family=Noto+Serif+JP:wght@500;600;700;800&display=swap" rel="stylesheet"><link rel="stylesheet" href="../style.css"><style>
.daily-archive{{width:min(100% - 32px,760px);margin:0 auto;padding:78px 0 40px;color:var(--ink)}}.archive-masthead{{border-bottom:1px solid var(--ink);padding:12px 0;font-size:11px;letter-spacing:.12em}}.archive-heading{{padding:24px 0 8px}}.archive-heading p{{margin:0;color:var(--ink-muted);font-size:14px}}.archive-heading h1{{font:800 clamp(30px,7vw,42px)/1.3 "Noto Serif JP","Yu Mincho",serif;margin:0 0 8px}}.archive-list{{display:grid;gap:14px;margin-top:22px}}.archive-card{{padding:18px 20px;border:1px solid var(--rule);background:var(--paper)}}.archive-card--latest{{border-left:4px solid var(--brand-red);padding-left:17px}}.archive-meta{{display:flex;align-items:center;gap:9px;flex-wrap:wrap;font-size:12px;color:var(--ink-muted)}}.archive-latest{{padding:2px 8px;background:var(--brand-red);color:var(--paper);font-weight:700}}.archive-kind{{padding-left:9px;border-left:1px solid var(--rule-strong)}}.archive-card h2{{font:700 clamp(19px,4vw,25px)/1.5 "Noto Serif JP","Yu Mincho",serif;margin:8px 0}}.archive-card h2 a{{text-decoration:none}}.archive-card h2 a:hover,.archive-read:hover{{color:var(--brand-red)}}.archive-card p{{margin:0 0 12px;color:var(--ink-muted);font-size:14px;line-height:1.8}}.archive-read{{display:inline-flex;font-size:13px;font-weight:700;color:var(--brand-red);text-decoration:none}}.archive-empty{{padding:24px 0;color:var(--ink-muted)}}.archive-footer{{width:min(100% - 32px,760px);margin:10px auto 0;padding:18px 0 38px;border-top:1px solid var(--ink);font-size:12px;color:var(--ink-muted)}}.archive-footer-links{{display:flex;gap:16px;flex-wrap:wrap;margin-top:8px}}.archive-footer a{{color:inherit}}@media(max-width:768px){{.daily-archive{{padding-top:66px;padding-bottom:24px}}.archive-footer{{padding-bottom:calc(80px + env(safe-area-inset-bottom))}}.archive-card{{padding:15px}}.archive-card--latest{{padding-left:12px}}}}
</style></head><body>{GTM_NOSCRIPT}<header id="header"><a href="/" id="logo"><span id="logo-icon">Ai</span><span id="logo-group"><span id="logo-text">AI Navigator</span><span id="logo-tagline">AIを仕事で使いこなすための情報マガジン</span></span></a><nav id="tabbar"><a class="tab-btn" href="/">🏠 TOP</a><a class="tab-btn" href="/news">📰 AIニュース</a><a class="tab-btn active" href="/daily/">🌅 朝刊</a><a class="tab-btn" href="/articles/">📝 記事</a><a class="tab-btn" href="/about">🛠️ 作り方</a></nav><span class="daily-header-spacer"></span></header><nav id="bottom-nav"><a class="bnav-item" href="/"><span class="bnav-icon">🏠</span><span class="bnav-label">TOP</span></a><a class="bnav-item" href="/news"><span class="bnav-icon">📰</span><span class="bnav-label">ニュース</span></a><a class="bnav-item active" href="/daily/"><span class="bnav-icon">🌅</span><span class="bnav-label">朝刊</span></a><a class="bnav-item" href="/articles/"><span class="bnav-icon">📝</span><span class="bnav-label">記事</span></a><a class="bnav-item" href="/about"><span class="bnav-icon">🛠️</span><span class="bnav-label">作り方</span></a></nav><main class="daily-archive"><div class="archive-masthead">AI NAVIGATOR <span> / EDITION ARCHIVE</span></div><header class="archive-heading"><h1>朝刊の一覧</h1><p>新しい号から順に掲載しています。</p></header><section class="archive-list" aria-label="朝刊バックナンバー">{"".join(cards)}{empty}</section></main><footer class="archive-footer"><a href="/" class="footer-brand">AI Navigator</a><p>AIを仕事で使いこなすための情報マガジン</p><nav class="archive-footer-links"><a href="/">TOP</a><a href="/news">AIニュース</a><a href="/daily/">朝刊</a><a href="/articles/">記事</a><a href="/official">リリースノート</a><a href="/about">作り方</a><a href="/privacy">プライバシーポリシー</a><a href="/about#operator">運営者情報</a></nav></footer></body></html>'''


def topic_markup(topic: dict) -> str:
    """「読みたい人だけ」1本分。source_url があるときだけ見出しを別タブリンクにする。"""
    title = esc(topic.get("heading"))
    url = str(topic.get("source_url") or "").strip()
    if url:
        heading = f'<a class="topic-title" href="{esc(url)}" target="_blank" rel="noopener">{title}</a>'
    else:
        heading = title
    return f'<article class="topic"><h3>{heading}</h3><p>{esc(topic.get("text"))}</p></article>'


def story_markup(index: int, article: dict) -> str:
    """「選んだ記事」1本分。見出しは元記事URLがあるときだけ別タブリンクにする。"""
    summary = esc(article.get("summary", ""))
    thumb = f'<img class="thumb" src="{esc(article["thumbnail"])}" alt="" loading="lazy">' if article.get("thumbnail") else ""
    url = str(article.get("url") or "").strip()
    source = esc(article.get("source") or (urlparse(url).netloc if url else ""))
    title = esc(article.get("title"))
    if url:
        safe_url = esc(url)
        heading = f'<a class="story-title" href="{safe_url}" target="_blank" rel="noopener">{title}</a>'
        read_link = f'<a class="read-link" href="{safe_url}" target="_blank" rel="nofollow noopener">元記事を読む →</a>'
    else:
        heading = title
        read_link = ""
    return (
        f'<article class="story" id="story-{index}"><div class="story-copy">'
        f'<p class="story-kicker">ARTICLE {index:02d}</p><h3>{heading}</h3>'
        f'<p class="story-summary">{summary}</p><p class="source">{source}</p>{read_link}</div>{thumb}</article>'
    )


def render_html(target: date, edition: str, candidates: list[dict], selected: list[dict], content: dict, batch_at: str, editions: list[dict]) -> str:
    day_names = "月火水木金土日"
    weekday = day_names[target.weekday()]
    stories = []
    toc = []
    for i, a in enumerate(selected, 1):
        stories.append(story_markup(i, a))
        toc.append(f'<a href="#story-{i}"><span>{i:02d}</span>{esc(a.get("title"))}</a>')
    topic_html = "".join(topic_markup(topic) for topic in content["deep_topics"])
    week = []
    week_start = target - timedelta(days=target.weekday())
    week_end = week_start + timedelta(days=6)
    existing_mornings = sorted(
        (row for row in editions if row.get("edition") == "am" and week_start.isoformat() <= row.get("date", "") <= week_end.isoformat()),
        key=lambda row: row["date"],
    )
    for row in existing_mornings:
        issue_day = date.fromisoformat(row["date"])
        this_issue = issue_day == target and edition == "am"
        label = f'{issue_day.month}/{issue_day.day} ({day_names[issue_day.weekday()]})'
        name = "朝刊（この号）" if this_issue else "朝刊"
        cell = f'<a class="{"current" if this_issue else ""}" href="{esc(issue_day.isoformat())}-am.html">{name}</a>'
        count = f'{row.get("selectedCount", len(row.get("selectedIds", [])))}本'
        week.append(f'<div class="week-day"><b>{label}</b>{cell}<span>{count}</span></div>')
    # 要点は話題が1文ごとに変わるので、1文1行の箇条書きで見せる。
    points = [p.strip() for p in _SENTENCE_PIECE.findall(content["summary"]) if p.strip()]
    summary = "".join(f"<li>{esc(p)}</li>" for p in points)
    time_label = datetime.fromisoformat(batch_at).astimezone(JST).strftime("%H:%M") if batch_at else ""
    # editions.json の行と同じ材料（summary は先頭140字）で作り、後の sync で置き換えても同じ中身にする。
    seo_head = issue_seo_head({
        "date": target.isoformat(),
        "edition": edition,
        "leadLine": content.get("lead_line", ""),
        "summaryExcerpt": str(content.get("summary", ""))[:140],
    })
    return f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{seo_head}<meta name="color-scheme" content="light">{GTM_HEAD}<title>{target.year}年{target.month}月{target.day}日（{weekday}）朝刊｜AI Navigator</title><link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;600;700&family=Noto+Serif+JP:wght@500;600;700;800&display=swap" rel="stylesheet"><style>
:root{{--soft:var(--ink-muted);--red:var(--brand-red);--card:var(--paper);--serif:"Noto Serif JP","Yu Mincho",serif;--sans:"Noto Sans JP",sans-serif}}*{{box-sizing:border-box}}html{{scroll-behavior:smooth;scroll-padding-top:18px}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.8 var(--sans)}}a{{color:inherit}}.page{{width:min(100% - 32px,680px);margin:auto}}.site-header{{position:fixed;z-index:10;top:0;left:0;right:0;height:58px;display:flex;align-items:center;gap:18px;padding:0 20px;background:var(--paper);color:var(--ink);font:14px/1.4 Inter,sans-serif}}.site-logo{{font-weight:700;text-decoration:none}}.site-tabs{{display:flex;gap:18px;margin:auto}}.site-tabs a{{color:var(--ink-muted);text-decoration:none}}.site-tabs a.active{{color:var(--brand-red)}}.site-bottom-nav{{display:none}}.page{{padding-top:76px;padding-bottom:30px}}.masthead{{border-bottom:1px solid var(--ink);padding:14px 0;font-size:12px;letter-spacing:.1em}}.hero{{padding:22px 0 13px}}h1{{font:800 clamp(29px,8vw,43px)/1.28 var(--serif);margin:0 0 10px}}.stats{{margin:0;color:var(--soft);font-size:13px}}.updated{{display:block;color:var(--soft);font-size:12px}}.brief{{margin:12px 0 30px;padding:14px 17px 18px;background:var(--card);border:1px solid var(--rule);border-left:4px solid var(--red)}}.brief-label{{font-size:11px;color:var(--red);font-weight:700}}.brief h2{{font:700 20px/1.55 var(--serif);margin:0 0 8px}}.brief p{{margin:0 0 13px;font-size:16px;line-height:1.8}}.brief-points{{margin:0 0 13px;padding-left:1.2em}}.brief-points li{{list-style:disc outside;margin:0 0 9px;font-size:16px;line-height:1.75}}.brief-points li::marker{{color:var(--red)}}.brief-end{{border-top:1px solid var(--rule);padding-top:8px;font-weight:700;font-size:14px}}.section-title{{font:700 22px/1.5 var(--serif);margin:38px 0 12px}}.toc,.week{{border:1px solid var(--rule);background:var(--paper);padding:5px 15px}}.toc a{{display:grid;grid-template-columns:34px 1fr;gap:8px;padding:9px 0;border-bottom:1px solid var(--rule);text-decoration:none;font-size:14px;line-height:1.55}}.toc a:last-child{{border:0}}.toc a span{{color:var(--red);font-weight:700}}.deep-head{{display:flex;justify-content:space-between;align-items:baseline;gap:8px}}.deep-head .section-title{{margin-bottom:4px}}.readtime{{font-size:12px;color:var(--soft);white-space:nowrap}}.topic{{padding:12px 0 17px;border-bottom:1px solid var(--rule)}}.topic h3,.story h3{{font:700 18px/1.55 var(--serif);margin:0 0 6px}}.story h3 a.story-title,.topic h3 a.topic-title{{color:inherit;text-decoration:none;text-underline-offset:.18em}}.story h3 a.story-title:hover,.story h3 a.story-title:focus-visible,.topic h3 a.topic-title:hover,.topic h3 a.topic-title:focus-visible{{text-decoration:underline;text-decoration-color:var(--red)}}.topic p{{margin:0;line-height:1.85}}.story-list{{border-top:1px solid var(--ink)}}.story{{scroll-margin-top:20px;display:flex;gap:12px;padding:16px 0;border-bottom:1px solid var(--rule)}}.story-copy{{min-width:0;flex:1}}.story-kicker{{font-size:10px;color:var(--red);font-weight:700;margin:0}}.story-summary{{font-size:14px;line-height:1.75;color:var(--soft);margin:0 0 6px}}.source{{font-size:11px;color:var(--ink-soft);margin:0}}.read-link{{display:inline-block;margin-top:5px;font-size:12px;text-decoration-color:var(--red)}}.thumb{{width:78px;height:62px;object-fit:cover;border:1px solid var(--rule);flex:none;margin-top:14px}}.week-day{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:5px;padding:9px 0;border-bottom:1px solid var(--rule);font-size:12px}}.week-day:last-child{{border:0}}.week-day a{{text-decoration:none}}.current{{color:var(--red);font-weight:700}}.muted{{color:var(--ink-muted)}}.next{{margin:32px 0;padding:12px 14px;border:1px solid var(--rule);font-size:13px;color:var(--soft)}}footer{{border-top:1px solid var(--ink);padding:18px 0 36px;margin-top:36px;font-size:12px;color:var(--soft)}}footer p{{margin:4px 0}}@media(max-width:768px){{.site-header{{height:52px;padding:0 12px}}.site-tabs{{display:none}}.page{{padding-top:65px;padding-bottom:78px}}.site-bottom-nav{{position:fixed;z-index:11;bottom:0;left:0;right:0;display:flex;height:56px;background:var(--paper)}}.site-bottom-nav a{{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;color:var(--ink-muted);font:500 10px/1 Inter,sans-serif;text-decoration:none}}.site-bottom-nav a.active{{color:var(--brand-red)}}.nav-icon{{font-size:19px}}.hero{{padding-top:18px}}.brief{{padding:12px 14px 15px}}.section-title{{font-size:20px}}.story{{gap:9px}}.thumb{{width:68px;height:58px}}}}
</style><link rel="stylesheet" href="../style.css"></head><body>{GTM_NOSCRIPT}<header id="header"><a href="../index.html" id="logo"><span id="logo-icon">Ai</span><span id="logo-group"><span id="logo-text">AI Navigator</span><span id="logo-tagline">AIを仕事で使いこなすための情報マガジン</span></span></a><nav id="tabbar"><a class="tab-btn" href="../index.html">🏠 TOP</a><a class="tab-btn" href="../news.html">📰 AIニュース</a><a class="tab-btn active" href="../daily/">🌅 朝刊</a><a class="tab-btn" href="../articles/">📝 記事</a><a class="tab-btn" href="../about.html">🛠️ 作り方</a></nav><span class="daily-header-spacer"></span></header><nav id="bottom-nav"><a class="bnav-item" href="../index.html"><span class="bnav-icon">🏠</span><span class="bnav-label">TOP</span></a><a class="bnav-item" href="../news.html"><span class="bnav-icon">📰</span><span class="bnav-label">ニュース</span></a><a class="bnav-item active" href="../daily/"><span class="bnav-icon">🌅</span><span class="bnav-label">朝刊</span></a><a class="bnav-item" href="../articles/"><span class="bnav-icon">📝</span><span class="bnav-label">記事</span></a><a class="bnav-item" href="../about.html"><span class="bnav-icon">🛠️</span><span class="bnav-label">作り方</span></a></nav><main class="page"><div class="masthead">AI NAVIGATOR <span> / MORNING EDITION</span></div><header class="hero"><h1>{target.year}年{target.month}月{target.day}日（{weekday}）朝刊</h1><p class="stats">毎日2回、<b>{len(candidates)}本</b>を集めて、<b>{len(selected)}本</b>を選びました。</p><span class="updated">更新 {time_label}</span></header><section class="brief"><p class="brief-label">30秒でわかる</p><h2>{esc(content['lead_line'])}</h2><ul class="brief-points">{summary}</ul><div class="brief-end">ここまで読めば今日はOK。</div></section><h2 class="section-title">今日の目次</h2><nav class="toc">{"".join(toc)}</nav><section><div class="deep-head"><h2 class="section-title">読みたい人だけ</h2><span class="readtime">約3分</span></div>{topic_html}</section><section><h2 class="section-title">選んだ記事 {len(selected)}本</h2><div class="story-list">{"".join(stories)}</div></section><section><h2 class="section-title">今週の朝刊</h2><div class="week">{"".join(week)}</div></section><aside class="next">次の朝刊は <b>明朝8時ごろ</b> の予定です。</aside><footer><p><a href="../index.html">AI Navigator トップへ</a></p><p>このサイトは非エンジニアがAIで全自動化して作っています。<a href="../about.html">作り方を見る</a></p><p><a href="../privacy.html">プライバシーポリシー</a> / <a href="../about.html#operator">運営者情報</a></p></footer></main></body></html>'''


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def sns_post_payload(target: date, edition: str, content: dict) -> dict:
    """Expose only verified copy fields needed by the separate social post."""
    return {
        "date": target.isoformat(),
        "lead_line": content["lead_line"],
        "summary": content["summary"],
        "deep_topics": [
            {"heading": topic["heading"]}
            for topic in content["deep_topics"]
        ],
        "url": f"https://ai-navigator.dev/daily/{target.isoformat()}-{edition}",
    }


def upsert_edition(rows: list[dict], row: dict) -> list[dict]:
    updated = [x for x in rows if not (x.get("date") == row["date"] and x.get("edition") == row["edition"])]
    updated.append(row)
    return sorted(updated, key=lambda x: (x.get("date", ""), x.get("edition", "")), reverse=True)


def claim_retry_note(exc: IncompleteEdition) -> str:
    """次の生成に渡す。落ちた文と、直してほしい点だけを短く書く。"""
    lines = [
        str(exc),
        "落ちた文を、本文・題名・媒体名にある表記で書き直す。sourcesは1から5の整数の配列。0や文字列は使わない。",
        "本文・題名・媒体名に無い固有名詞と数値は入れない。深掘りは3トピック。今日の一言と要点を空にしない。",
    ]
    for item in (exc.claim_check.get("dropped_sentences") or [])[:6]:
        text = str(item.get("text") or "").replace("\n", " ")
        if len(text) > 40:
            text = text[:40] + "…"
        reason = item.get("reason") or "照合できません"
        lines.append(f"{item.get('section')}: {reason} 「{text}」")
    return "\n".join(lines)


# ボタンや案内の定型。話題としての「広告」「Cookie」そのものは含めない。
_BOILERPLATE_PHRASE = re.compile(
    r"(?:"
    r"この記事をシェア(?:する)?"
    r"|記事をシェア(?:する)?"
    r"|シェアする"
    r"|ツイートする"
    r"|ポストする"
    r"|リンクをコピー(?:する)?"
    r"|URLをコピー(?:する)?"
    r"|関連記事"
    r"|おすすめ記事"
    r"|あわせて読みたい"
    r"|こちらもおすすめ"
    r"|人気記事"
    r"|最新記事一覧"
    r"|アクセスランキング"
    r"|Cookie(?:の使用|の利用|利用)?に同意(?:する)?"
    r"|クッキーに同意(?:する)?"
    r"|すべて(?:に)?同意(?:する)?"
    r"|同意する"
    r"|プライバシーポリシー"
    r"|ニュースレター(?:に登録|を購読)(?:する)?"
    r"|メルマガ(?:登録|購読)"
    r"|メールマガジン(?:に登録)?"
    r"|購読(?:する|案内|はこちら)"
    r"|会員登録(?:はこちら|する)?"
    r"|無料(?:で)?登録"
    r"|ログイン(?:する)?"
    r"|新規登録"
    r"|前の記事(?:へ|を読む)?"
    r"|次の記事(?:へ|を読む)?"
    r"|コメントを(?:書く|投稿する|する)"
    r"|ページの先頭(?:へ(?:戻る)?)?"
    r"|トップへ戻る"
    r"|サイト内検索"
    r"|メニューを(?:開く|閉じる)"
    r"|フォロー(?:する)?"
    r"|LINEで(?:送る|シェア)"
    r"|Facebookでシェア"
    r"|X(?:（Twitter）)?で(?:ポスト|シェア)(?:する)?"
    r"|はてなブックマーク"
    r"|スポンサーリンク"
    r"|広告掲載(?:について)?"
    r"|この記事は(?:広告|PR|プロモーション|アフィリエイト)を含"
    r"|印刷する"
    r"|文字サイズ"
    r"|アプリで読む"
    r"|有料会員(?:限定)?"
    r"|続きは会員"
    r"|登録はこちら"
    r"|メールアドレスを入力"
    r")"
)
_NAV_TOKEN = re.compile(
    r"^(?:"
    r"ホーム|メニュー|ニュース|ビジネス|テクノロジー|エンタメ|スポーツ|経済|"
    r"シェア|検索|ログイン|会員登録|関連記事|おすすめ|人気記事|最新記事|"
    r"フォロー|コメント|PR|購読|トップ|記事一覧|ランキング|メルマガ|"
    r"Cookie|クッキー|同意|広告"
    r")$"
)
_TOKEN_PUNCT = "。！？!?、,・"


def _token_is_chrome(token: str) -> bool:
    return _nav_token(token) or bool(_BOILERPLATE_PHRASE.search(token))


def _is_boilerplate_fragment(text: str) -> bool:
    """ボタン、メニュー、同意や購読の案内なら True。本文の一文は残す。"""
    raw = str(text or "").strip()
    if not raw:
        return True
    tokens = [token for token in re.split(r"[\s　]+", raw) if token]
    if len(tokens) > 1 and all(_token_is_chrome(token) for token in tokens):
        return True
    if len(tokens) == 1 and _nav_token(tokens[0]):
        return True
    if not _BOILERPLATE_PHRASE.search(raw):
        return False
    remainder = _BOILERPLATE_PHRASE.sub("", raw)
    remainder = re.sub(r"[\s　、,。！？!?・|/／「」『』（）()\[\]【】]+", "", remainder)
    # 定型を除いても文が残るなら、話題としてその語を使っているので残す。
    return len(remainder) < 12


def _nav_token(token: str) -> bool:
    core = token.strip(_TOKEN_PUNCT)
    return bool(core) and bool(_NAV_TOKEN.match(core))


def _clean_body_for_excerpt(text: str) -> str:
    """抜粋に入れる前に、ナビ・シェア・同意・購読の定型を除く。"""
    pieces: list[str] = []
    for piece in _SENTENCE_PIECE.findall(str(text or "")):
        tokens = [token for token in re.split(r"[\s　]+", piece.strip()) if token]
        kept = [token for token in tokens if not _nav_token(token) and not _is_boilerplate_fragment(token)]
        cleaned = " ".join(kept).strip()
        if cleaned and not _is_boilerplate_fragment(cleaned):
            pieces.append(cleaned)
    return "".join(pieces)


def _collect_excerpt(chunks: list[str], floor: int, limit: int) -> str:
    """定型を除いた本文を、文の区切りで floor 以上 limit 以下に収める。

    足りなくても、除く前の本文には戻さない。ナビや同意文で字数を埋めない。
    """
    pieces: list[str] = []
    for chunk in chunks:
        cleaned = _clean_body_for_excerpt(str(chunk or ""))
        pieces.extend(piece for piece in _SENTENCE_PIECE.findall(cleaned) if piece.strip())
    kept = ""
    for piece in pieces:
        if _is_boilerplate_fragment(piece):
            continue
        if kept and len(kept) >= floor and len(kept) + len(piece) > limit:
            break
        if len(kept) + len(piece) > limit:
            if not kept:
                return piece[:limit]
            break
        kept += piece
    return kept


def _article_fallback_text(article: dict) -> str:
    """クロール本文が定型だけだったとき、サイト側の要点か題名を使う。"""
    text = str(article.get("summary") or article.get("title") or "").strip()
    if text and not text.endswith(("。", "！", "？", "!", "?")):
        text += "。"
    return text


def _minimum_lead(count: int) -> str:
    text = f"今日の記事から{count}本を選びました"
    if LEAD_TARGET_MIN <= len(text) <= LEAD_TARGET_MAX:
        return text
    shorter = f"記事{count}本を朝刊にまとめました"
    if LEAD_TARGET_MIN <= len(shorter) <= LEAD_TARGET_MAX:
        return shorter
    return "今日は選んだ記事をまとめました"


def build_minimum_copy(articles: list[dict], bodies: list[str]) -> dict:
    """照合で揃わなかった朝刊の代わりに、クロールした本文の抜粋を載せる。

    Geminiの落とした文は使わない。数値や固有名詞は本文からの切り出しだけにする。
    """
    count = len(articles) or len(bodies) or 5
    topics = []
    excerpt_max = DEEP_TARGET_MAX // 3
    for index, body in enumerate(bodies, 1):
        if len(topics) >= 3:
            break
        article = articles[index - 1] if index - 1 < len(articles) else {}
        title = str(article.get("title") or f"記事{index}").strip() or f"記事{index}"
        if not title.startswith("◆"):
            title = "◆" + title
        text = _collect_excerpt([str(body or "")], 270, excerpt_max)
        if not text:
            text = _article_fallback_text(article)
        topics.append({
            "heading": title,
            "text": text,
            "source_index": index,
        })
    summary = _collect_excerpt([str(body or "") for body in bodies], SUMMARY_TARGET_MIN, SUMMARY_TARGET_MAX)
    if not summary:
        summary = "".join(_article_fallback_text(article) for article in articles)
    return {"lead_line": _minimum_lead(count), "summary": summary, "deep_topics": topics}


def _accept_fallback_lengths(copy: dict, length_warnings: list[str]) -> None:
    """抜粋が目安から外れていても朝刊は出す。極端に短いときもここで止めない。"""
    for key in ("lead_line", "summary", "deep"):
        try:
            warning = _soften_length_field(copy, key)
        except ValueError as exc:
            warning = f"{exc}。抜粋のためこのまま出します"
        if warning:
            print(warning, file=sys.stderr)
            length_warnings.append(warning)


def generate(articles_path: Path, target: date, edition: str, output_dir: Path) -> dict:
    data = json.loads(articles_path.read_text(encoding="utf-8-sig"))
    candidates = filter_candidates(data.get("articles", []), target, edition)
    ranked = run_jev(candidates)
    ranked_on_topic = [row for row in ranked if row.get("on_topic", 0) >= 0.5]
    if not ranked_on_topic:
        fail("Jevで対象記事を選べませんでした")
    body_articles, body_rows, crawl, skipped = collect_readable_bodies(ranked_on_topic, 5)
    if len(body_articles) < 5:
        failed = ", ".join(str(item.get("id")) for item in skipped) or "なし"
        fail(
            f"本文を取得できた記事が{len(body_articles)}本で、朝刊に必要な5本に足りません"
            f"（取得できなかった記事: {failed}）"
        )
    selected = edition_selection(ranked_on_topic, body_articles)
    copy = None
    claim_check = None
    refinement = ""
    gemini_calls = 0
    regenerations = {"lead_line": 0, "summary": 0, "deep": 0}
    length_warnings: list[str] = []
    claim_failures = 0
    fallback_edition = False
    for attempt in range(6):
        try:
            raw_copy = generate_copy(body_articles, body_rows, refinement)
            gemini_calls += 1
            copy, claim_check = verify_and_filter(raw_copy, body_rows, body_articles)
        except IncompleteEdition as exc:
            claim_failures += 1
            if claim_failures <= CLAIM_REGENERATIONS and attempt < 5:
                print(
                    f"照合で必須の文章が揃わないため再生成します（{claim_failures}/{CLAIM_REGENERATIONS}）: {exc}",
                    file=sys.stderr,
                )
                refinement = claim_retry_note(exc)
                continue
            print(f"照合の再生成でも必須の文章が揃いませんでした: {exc}", file=sys.stderr)
            copy = build_minimum_copy(body_articles, body_rows)
            claim_check = dict(exc.claim_check)
            fallback_edition = True
            _accept_fallback_lengths(copy, length_warnings)
            warning = "照合後に必須の朝刊文章が揃わなかったため、記事本文の抜粋で朝刊を出します"
            print(warning, file=sys.stderr)
            verification_warnings = list(claim_check.get("verification_warnings") or [])
            verification_warnings.append(warning)
            claim_check["verification_warnings"] = verification_warnings
            break
        except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError) as exc:
            fail(f"Gemini文章生成または照合に失敗しました: {type(exc).__name__}: {str(exc)[:160]}")
        issues = length_issues(copy)
        can_retry = attempt < 5
        # 文字数だけの再生成は2回まで。それでも少し外れていれば警告して採用する。
        # 空や極端な長さは、残りの回数も使って直し、6回までに直らなければ失敗にする。
        needs_retry = False
        if can_retry:
            for key in regenerations:
                if issues.get(key) and regenerations[key] < LENGTH_REGENERATIONS:
                    regenerations[key] += 1
                    needs_retry = True
        if needs_retry:
            refinement = "。".join(issues.values())
            continue
        accepted_warnings: list[str] = []
        blocked = False
        for key in ("lead_line", "summary", "deep"):
            if key not in issues:
                continue
            try:
                warning = _soften_length_field(copy, key)
            except ValueError:
                blocked = True
                break
            if warning:
                accepted_warnings.append(warning)
        if blocked:
            if can_retry:
                refinement = "。".join(issues.values())
                continue
            fail("Gemini文章生成の文字数条件を6回以内に満たせませんでした: " + "。".join(issues.values()))
        for warning in accepted_warnings:
            print(warning, file=sys.stderr)
            length_warnings.append(warning)
        for warning in claim_check.get("verification_warnings") or []:
            print(warning, file=sys.stderr)
        break
    if copy is None or claim_check is None:
        fail("Gemini文章生成の文字数条件を6回以内に満たせませんでした: " + refinement)
    if claim_failures:
        claim_check["claim_failures"] = claim_failures
    bind_topic_source_urls(copy["deep_topics"], body_articles)
    generated_at = datetime.now(JST).isoformat(timespec="seconds")
    edition_rows = []
    editions_path = output_dir / "editions.json"
    if editions_path.exists():
        try:
            edition_rows = json.loads(editions_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            fail("既存の editions.json を読み込めません")
    batch_at = data.get("latestBatchAt", "")
    row = {"date": target.isoformat(), "edition": edition, "url": f"daily/{target.isoformat()}-{edition}.html", "candidateCount": len(candidates), "selectedCount": len(selected), "selectedIds": [x.get("id") for x in selected], "leadLine": copy["lead_line"], "summaryExcerpt": copy["summary"][:140], "batchAt": batch_at, "generatedAt": generated_at}
    edition_rows = upsert_edition(edition_rows, row)
    page_path = output_dir / f"{target.isoformat()}-{edition}.html"
    html_text = render_html(target, edition, candidates, selected, copy, batch_at, edition_rows)
    page_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_page = page_path.with_suffix(".html.tmp")
    tmp_page.write_text(html_text, encoding="utf-8")
    claim_check.update({
        "crawl": crawl,
        "skipped_bodies": skipped,
        "body_source_ids": [x.get("id") for x in body_articles],
        "selectedIds": [x.get("id") for x in selected],
        "gemini_calls": gemini_calls,
    })
    if length_warnings:
        claim_check["length_warnings"] = length_warnings
    sns_path = output_dir / f"{target.isoformat()}-{edition}.sns.json"
    if edition == "am" and fallback_edition:
        # 投稿スクリプトは sns.json が無いと Buffer を呼ぶ前に止まる。
        # 前回のファイルが残っていると、抜粋の号でもお知らせが出る。
        if sns_path.exists():
            sns_path.unlink()
        notice = "抜粋で出した朝刊のため、朝刊のSNSお知らせは投稿しません。sns.jsonは書きません。"
        print(notice, file=sys.stderr)
        print(f"::warning title=朝刊SNSを見送り::{notice}", file=sys.stderr)
        claim_check["sns_skipped"] = notice
    tmp_claim = output_dir / f"{target.isoformat()}-{edition}.claim_check.json.tmp"
    tmp_claim.write_text(json.dumps(claim_check, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_page.replace(page_path)
    tmp_claim.replace(output_dir / f"{target.isoformat()}-{edition}.claim_check.json")
    if edition == "am" and not fallback_edition:
        atomic_json(sns_path, sns_post_payload(target, edition, copy))
    atomic_json(editions_path, edition_rows)
    (output_dir / "index.html").write_text(render_archive_html(edition_rows), encoding="utf-8")
    sync_issue_navigation(edition_rows, output_dir)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))  # 直接実行時は daily/ しか import パスに無い
    from parse_news import generate_sitemap
    generate_sitemap(editions_path=editions_path)
    return {"page": str(page_path), "editions": str(editions_path), "candidate_count": len(candidates), "selected": selected, "dropped_sentences": claim_check["dropped_sentences"], "generated_at": generated_at, "claim_check": str(output_dir / f"{target.isoformat()}-{edition}.claim_check.json")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--articles", type=Path, required=True)
    parser.add_argument("--date", type=date.fromisoformat, required=True)
    parser.add_argument("--edition", choices=("am", "pm"), default="am")
    parser.add_argument("--output-dir", type=Path, default=DAILY)
    args = parser.parse_args()
    try:
        result = generate(args.articles, args.date, args.edition, args.output_dir)
    except SystemExit:
        raise
    except Exception as exc:
        fail(f"朝刊を生成できません: {type(exc).__name__}: {str(exc)[:180]}")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

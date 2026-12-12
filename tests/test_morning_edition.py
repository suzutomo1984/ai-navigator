import io
import json
import xml.etree.ElementTree as ET
import tempfile
import unittest
from contextlib import contextmanager, redirect_stderr
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

from daily import morning_edition as edition
import parse_news


def _edition_copy(summary, lead=None, deep=None):
    if deep is None:
        deep = [
            {"heading": "◆一", "text": "う" * 300},
            {"heading": "◆二", "text": "う" * 300},
            {"heading": "◆三", "text": "う" * 280},
        ]
    return {
        "lead_line": "あ" * 20 if lead is None else lead,
        "summary": summary,
        "deep_topics": deep,
    }


def _deep(*lengths: int) -> list[dict]:
    headings = ("◆一", "◆二", "◆三")
    return [{"heading": headings[i], "text": "う" * length} for i, length in enumerate(lengths)]


def _articles_for(day, count=5):
    return [
        {
            "id": f"a{i}",
            "title": f"title {i}",
            "summary": "summary",
            "source": "Example",
            "url": f"https://example.com/{i}",
            "addedAt": f"{day}T08:00:00+09:00",
            "date": day,
        }
        for i in range(count)
    ]


def _gemini_http(text):
    response = Mock()
    response.raise_for_status = Mock()
    response.json.return_value = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
    return response


def _cited(text, sources=None):
    return {"text": text, "sources": [1] if sources is None else sources, "evidence_terms": []}


def _gemini_verified_copy():
    return {
        "lead_line": _cited("あ" * 20),
        "summary": [_cited("い" * 400)],
        "deep_topics": [
            {"heading": "◆一", "sentences": [_cited("う" * 300)]},
            {"heading": "◆二", "sentences": [_cited("う" * 300)]},
            {"heading": "◆三", "sentences": [_cited("う" * 280)]},
        ],
    }


def _gemini_unsupported_copy():
    sentence = _cited("売上は99%増えた。")
    sentence["evidence_terms"] = ["99%"]
    return {
        "lead_line": sentence,
        "summary": [sentence],
        "deep_topics": [
            {"heading": "◆一", "sentences": [sentence]},
            {"heading": "◆二", "sentences": [sentence]},
            {"heading": "◆三", "sentences": [sentence]},
        ],
    }


@contextmanager
def _patched_real_verify(payloads, day="2026-11-24", body=None):
    articles = _articles_for(day)
    ranked = [{**article, "on_topic": 1} for article in articles]
    queue = list(payloads)
    state = {"calls": 0, "refinements": []}

    def fake_copy(selected, bodies, refinement=""):
        state["calls"] += 1
        state["refinements"].append(refinement)
        return queue[min(state["calls"] - 1, len(queue) - 1)]

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        output = root / "daily"
        output.mkdir()
        input_path = root / "articles.json"
        input_path.write_text(
            json.dumps({"articles": articles, "latestBatchAt": f"{day}T08:11:00+09:00"}),
            encoding="utf-8",
        )
        with patch.object(edition, "run_jev", return_value=ranked), \
             patch.object(edition, "crawl_body", return_value=(body if body is not None else "本文" * 200, "test")), \
             patch.object(edition, "generate_copy", side_effect=fake_copy), \
             patch.object(parse_news, "generate_sitemap"):
            yield input_path, output, state


@contextmanager
def _patched_generation(copies, day="2026-10-10"):
    articles = _articles_for(day)
    ranked = [{**article, "on_topic": 1} for article in articles]
    queue = list(copies)
    state = {"calls": 0, "refinements": []}

    def fake_copy(selected, bodies, refinement=""):
        state["calls"] += 1
        state["refinements"].append(refinement)
        return {"unused": True}

    def verify(raw, bodies, articles=None):
        content = queue.pop(0) if len(queue) > 1 else queue[0]
        return content, {
            "dropped_sentences": [],
            "checks": [],
            "checked_sentence_count": 1,
            "model": "test",
        }

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        output = root / "daily"
        output.mkdir()
        input_path = root / "articles.json"
        input_path.write_text(
            json.dumps({"articles": articles, "latestBatchAt": f"{day}T08:11:00+09:00"}),
            encoding="utf-8",
        )
        with patch.object(edition, "run_jev", return_value=ranked), \
             patch.object(edition, "crawl_body", return_value=("本文" * 200, "test")), \
             patch.object(edition, "generate_copy", side_effect=fake_copy), \
             patch.object(edition, "verify_and_filter", side_effect=verify), \
             patch.object(parse_news, "generate_sitemap"):
            yield input_path, output, state


class MorningEditionTests(unittest.TestCase):
    def test_candidate_filter_requires_batch_url_and_fresh_article_date(self):
        rows = [
            {"id": "ok", "url": "https://example.com/1", "addedAt": "2026-09-28T08:00:00+09:00", "date": "2026-09-25"},
            {"id": "no-url", "url": "", "addedAt": "2026-09-28T08:00:00+09:00", "date": "2026-09-28"},
            {"id": "old", "url": "https://example.com/old", "addedAt": "2026-09-28T08:00:00+09:00", "date": "2026-09-24"},
            {"id": "other-batch", "url": "https://example.com/2", "addedAt": "2026-09-27T08:00:00+09:00", "date": "2026-09-28"},
            {"id": "pm", "url": "https://example.com/3", "addedAt": "2026-09-28T19:00:00+09:00", "date": "2026-09-28"},
        ]
        found = edition.filter_candidates(rows, date(2026, 9, 28), "am")
        self.assertEqual([row["id"] for row in found], ["ok"])

    def test_score_formula_matches_reader_pick_weights(self):
        self.assertAlmostEqual(edition.score_candidate(0.9, 0.8, 0.2, 0.1), (0.4 * 0.9 + 0.25 * 0.8 + 0.35 * 0.8) * 0.95)

    def test_copy_lengths_are_checked(self):
        content = {"lead_line": "短い", "summary": "要点", "deep_topics": [{"text": "深掘り"}]}
        self.assertIn("15〜25字", edition.copy_length_problem(content))

    def test_gemini_timeout_is_retried_once(self):
        response = Mock()
        response.json.return_value = {"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]}
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), patch.object(
            edition.requests, "post", side_effect=[edition.requests.Timeout(), response]
        ) as post:
            self.assertEqual(edition.generate_copy([], []), {"ok": True})
        self.assertEqual(post.call_count, 2)

    def test_claim_check_drops_sentence_with_unsupported_number_or_name(self):
        copy, check = edition.verify_and_filter({
            "lead_line": {"text": "OpenAIが発表した", "sources": [1], "evidence_terms": ["OpenAI"]},
            "summary": [{"text": "OpenAIの記事です。", "sources": [1], "evidence_terms": ["OpenAI"]}, {"text": "売上は99%増えた。", "sources": [1], "evidence_terms": ["99%"]}],
            "deep_topics": [{"heading": "◆一", "sentences": [{"text": "本文の説明。", "sources": [1], "evidence_terms": []}]}, {"heading": "◆二", "sentences": [{"text": "本文の説明。", "sources": [1], "evidence_terms": []}]}, {"heading": "◆三", "sentences": [{"text": "本文の説明。", "sources": [1], "evidence_terms": []}]}],
        }, ["OpenAIの記事本文と本文の説明です。"])
        self.assertNotIn("99%", copy["summary"])
        self.assertEqual(len(check["dropped_sentences"]), 1)

    def test_editions_upsert_replaces_same_issue_and_sorts_latest(self):
        rows = [{"date": "2026-09-27", "edition": "am", "generatedAt": "old"}, {"date": "2026-09-26", "edition": "pm"}]
        updated = edition.upsert_edition(rows, {"date": "2026-09-27", "edition": "am", "generatedAt": "new"})
        self.assertEqual(len(updated), 2)
        self.assertEqual(updated[0]["generatedAt"], "new")

    def test_morning_sns_payload_contains_only_verified_copy_and_canonical_url(self):
        content = {
            "lead_line": "今日の一言",
            "summary": "要点の文。次の文。",
            "deep_topics": [
                {"heading": "◆一", "text": "深掘り本文"},
                {"heading": "◆二", "text": "深掘り本文"},
                {"heading": "◆三", "text": "深掘り本文"},
            ],
        }
        payload = edition.sns_post_payload(date(2026, 10, 1), "am", content)
        self.assertEqual(payload["date"], "2026-10-01")
        self.assertEqual(payload["lead_line"], "今日の一言")
        self.assertEqual(payload["summary"], "要点の文。次の文。")
        self.assertEqual(
            payload["deep_topics"],
            [{"heading": "◆一"}, {"heading": "◆二"}, {"heading": "◆三"}],
        )
        self.assertEqual(payload["url"], "https://ai-navigator.dev/daily/2026-10-01-am")
        self.assertNotIn("text", payload["deep_topics"][0])

    def test_archive_is_static_newest_first_and_marks_latest(self):
        rows = [
            {"date": "2026-09-27", "edition": "am", "leadLine": "古い号", "summaryExcerpt": "前日の要約"},
            {"date": "2026-09-28", "edition": "am", "leadLine": "最新の見出し", "summaryExcerpt": "最新の要約"},
        ]
        page = edition.render_archive_html(rows)
        self.assertNotIn("http-equiv=\"refresh\"", page)
        self.assertLess(page.index("最新の見出し"), page.index("古い号"))
        self.assertIn("最新号", page)
        self.assertIn("2026年9月28日（月）朝刊", page)
        self.assertIn("2026-09-28-am.html", page)

    def test_archive_lists_morning_only_with_new_wording(self):
        rows = [
            {"date": "2026-06-24", "edition": "pm", "leadLine": "夕刊の見出し"},
            {"date": "2026-06-25", "edition": "am", "leadLine": "朝刊の見出し"},
        ]
        page = edition.render_archive_html(rows)
        self.assertIn("<h1>朝刊の一覧</h1>", page)
        self.assertIn("<title>朝刊の一覧｜AI Navigator</title>", page)
        self.assertNotIn("朝刊・夕刊", page)
        self.assertNotIn("夕刊", page)
        self.assertNotIn("2026-06-24-pm.html", page)
        self.assertIn("2026-06-25-am.html", page)
        self.assertIn('<span id="logo-tagline">AIを仕事で使いこなすための情報マガジン</span>', page)
        self.assertIn("<p>AIを仕事で使いこなすための情報マガジン</p>", page)
        self.assertNotIn("AIニュースを、現場の言葉に。", page)

    def test_issue_page_header_uses_new_tagline(self):
        issue = edition.render_html(
            date(2026, 9, 28), "am", [], [],
            {"lead_line": "今日の一言", "summary": "要点", "deep_topics": []},
            "2026-09-28T08:11:00+09:00", [],
        )
        self.assertIn('<span id="logo-tagline">AIを仕事で使いこなすための情報マガジン</span>', issue)
        self.assertNotIn("AIニュースを、現場の言葉に。", issue)

    def test_archive_and_issue_footers_link_privacy_and_operator(self):
        archive = edition.render_archive_html([])
        issue = edition.render_html(
            date(2026, 9, 28), "am", [], [],
            {"lead_line": "今日の一言", "summary": "要点", "deep_topics": []},
            "2026-09-28T08:11:00+09:00", [],
        )
        archive_footer = archive[archive.index('<footer class="archive-footer">'):]
        self.assertIn('<a href="/privacy">プライバシーポリシー</a>', archive_footer)
        self.assertIn('<a href="/about#operator">運営者情報</a>', archive_footer)
        issue_footer = issue[issue.index("<footer>"):]
        self.assertIn('<a href="../privacy.html">プライバシーポリシー</a>', issue_footer)
        self.assertIn('<a href="../about.html#operator">運営者情報</a>', issue_footer)

    def test_archive_and_issue_pages_include_gtm(self):
        archive = edition.render_archive_html([])
        issue = edition.render_html(
            date(2026, 9, 28), "am", [], [],
            {"lead_line": "今日の一言", "summary": "要点", "deep_topics": []},
            "2026-09-28T08:11:00+09:00", [],
        )
        for page in (archive, issue):
            with self.subTest(page=page[:40]):
                self.assertIn("GTM-NNQDZVDZ", page)
                self.assertIn("ns.html?id=GTM-NNQDZVDZ", page)

    def test_issue_navigation_has_only_available_static_neighbors(self):
        rows = [
            {"date": "2026-09-28", "edition": "am"},
            {"date": "2026-09-27", "edition": "am"},
        ]
        latest = edition.render_issue_navigation(rows[0], rows)
        older = edition.render_issue_navigation(rows[1], rows)
        self.assertIn("← 前の号", latest)
        self.assertNotIn("次の号 →", latest)
        self.assertIn("2026-09-27-am.html", latest)
        self.assertNotIn("前の号", older)
        self.assertIn("次の号 →", older)
        self.assertIn("2026-09-28-am.html", older)

    def test_sync_updates_previous_issue_and_is_idempotent(self):
        rows = [
            {"date": "2026-09-28", "edition": "am"},
            {"date": "2026-09-27", "edition": "am"},
        ]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            for row in rows:
                (output / f'{row["date"]}-{row["edition"]}.html').write_text(
                    '<html><head><meta name="color-scheme" content="light"></head><body><main><footer>footer</footer></main></body></html>',
                    encoding="utf-8",
                )
            edition.sync_issue_navigation(rows, output)
            edition.sync_issue_navigation(rows, output)
            latest = (output / "2026-09-28-am.html").read_text(encoding="utf-8")
            older = (output / "2026-09-27-am.html").read_text(encoding="utf-8")
        self.assertEqual(latest.count("EDITION_NAV:start"), 1)
        self.assertIn("← 前の号", latest)
        self.assertNotIn("次の号 →", latest)
        self.assertNotIn("前の号", older)
        self.assertIn("次の号 →", older)

    def test_sync_adds_gtm_to_existing_issue_once(self):
        rows = [{"date": "2026-09-27", "edition": "am"}]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            page_path = output / "2026-09-27-am.html"
            page_path.write_text(
                '<html><head><meta name="color-scheme" content="light"></head><body><main>過去号</main></body></html>',
                encoding="utf-8",
            )

            edition.sync_issue_navigation(rows, output)
            once = page_path.read_text(encoding="utf-8")
            edition.sync_issue_navigation(rows, output)
            twice = page_path.read_text(encoding="utf-8")

        self.assertEqual(once, twice)
        self.assertEqual(twice.count("<!-- Google Tag Manager -->"), 1)
        self.assertEqual(twice.count("<!-- Google Tag Manager (noscript) -->"), 1)
        self.assertEqual(twice.count("GTM-NNQDZVDZ"), 2)
        self.assertIn(
            '<meta name="color-scheme" content="light">  <!-- Google Tag Manager -->',
            twice,
        )
        self.assertIn(
            '<body>  <!-- Google Tag Manager (noscript) -->',
            twice,
        )

    def test_sync_adds_gtm_head_before_close_when_color_scheme_is_missing(self):
        rows = [{"date": "2026-09-27", "edition": "am"}]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            page_path = output / "2026-09-27-am.html"
            page_path.write_text(
                "<html><head><title>旧号</title></head><body>本文</body></html>",
                encoding="utf-8",
            )
            edition.sync_issue_navigation(rows, output)
            page = page_path.read_text(encoding="utf-8")

        self.assertIn("</script></head>", page)
        self.assertIn("</head><body>  <!-- Google Tag Manager (noscript) -->", page)

    def test_issue_page_has_canonical_description_and_old_domain_redirect(self):
        page = edition.render_html(
            date(2026, 12, 11), "am", [], [],
            {"lead_line": "今日の一言", "summary": "一つ目の要点です。二つ目の要点です。", "deep_topics": []},
            "2026-12-11T05:11:00+09:00", [],
        )
        head = page[:page.index("</head>")]
        self.assertEqual(head.count('rel="canonical"'), 1)
        self.assertIn('<link rel="canonical" href="https://ai-navigator.dev/daily/2026-12-11-am">', head)
        self.assertEqual(head.count('name="description"'), 1)
        self.assertIn(
            '<meta name="description" content="2026年12月11日（金）朝刊。今日の一言。一つ目の要点です。二つ目の要点です。">',
            head,
        )
        self.assertNotIn("noindex", page)
        # 旧ドメインの転送は GTM より前に効かせる
        self.assertLess(head.index("ai-news-eev.pages.dev"), head.index("GTM-NNQDZVDZ"))

    def test_archive_page_redirects_old_domain_before_gtm(self):
        page = edition.render_archive_html([])
        head = page[:page.index("</head>")]
        self.assertLess(head.index("ai-news-eev.pages.dev"), head.index("GTM-NNQDZVDZ"))
        self.assertEqual(head.count('rel="canonical"'), 1)

    def test_issue_description_trims_at_sentence_and_escapes(self):
        row = {
            "date": "2026-12-11",
            "edition": "am",
            "leadLine": "AIに<分類>を任せる",
            "summaryExcerpt": "あ" * 60 + "。" + "い" * 80 + "。" + "う" * 30,
        }
        text = edition.issue_description(row)
        self.assertLessEqual(len(text), edition.ISSUE_DESCRIPTION_LIMIT)
        self.assertTrue(text.endswith("。"))
        self.assertNotIn("い", text)
        self.assertIn('content="2026年12月11日（金）朝刊。AIに&lt;分類&gt;を任せる。', edition.issue_seo_head(row))
        bare = edition.issue_description({"date": "2026-06-24", "edition": "pm"})
        self.assertTrue(bare.startswith("2026年6月24日（水）夕刊。"))

    def test_sync_adds_seo_head_to_existing_issue_once(self):
        rows = [
            {"date": "2026-09-28", "edition": "am", "leadLine": "最新の見出し", "summaryExcerpt": "最新の要約です。"},
            {"date": "2026-09-27", "edition": "am", "leadLine": "古い号", "summaryExcerpt": "前日の要約です。"},
        ]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            for row in rows:
                (output / f'{row["date"]}-{row["edition"]}.html').write_text(
                    '<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                    '<meta name="color-scheme" content="light"><title>旧号</title></head><body><main><footer>f</footer></main></body></html>',
                    encoding="utf-8",
                )
            edition.sync_issue_navigation(rows, output)
            once = (output / "2026-09-27-am.html").read_text(encoding="utf-8")
            edition.sync_issue_navigation(rows, output)
            twice = (output / "2026-09-27-am.html").read_text(encoding="utf-8")
        self.assertEqual(once, twice)
        self.assertEqual(twice.count("<!-- ISSUE_SEO:start -->"), 1)
        self.assertEqual(twice.count('rel="canonical"'), 1)
        self.assertEqual(twice.count('name="description"'), 1)
        self.assertEqual(twice.count("ai-news-eev.pages.dev"), 1)
        self.assertIn('<link rel="canonical" href="https://ai-navigator.dev/daily/2026-09-27-am">', twice)
        self.assertIn('content="2026年9月27日（日）朝刊。古い号。前日の要約です。"', twice)
        self.assertLess(twice.index("ai-news-eev.pages.dev"), twice.index("GTM-NNQDZVDZ"))

    def test_sync_keeps_seo_head_of_freshly_rendered_issue(self):
        content = {"lead_line": "今日の一言", "summary": "一つ目の要点です。二つ目の要点です。", "deep_topics": []}
        row = {"date": "2026-12-11", "edition": "am", "leadLine": content["lead_line"], "summaryExcerpt": content["summary"][:140]}
        page = edition.render_html(date(2026, 12, 11), "am", [], [], content, "2026-12-11T05:11:00+09:00", [row])
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            page_path = output / "2026-12-11-am.html"
            page_path.write_text(page, encoding="utf-8")
            edition.sync_issue_navigation([row], output)
            synced = page_path.read_text(encoding="utf-8")
        self.assertEqual(page, synced)

    def test_issue_page_has_sns_card_matching_canonical_and_description(self):
        page = edition.render_html(
            date(2026, 12, 11), "am", [], [],
            {"lead_line": "今日の一言", "summary": "一つ目の要点です。二つ目の要点です。", "deep_topics": []},
            "2026-12-11T05:11:00+09:00", [],
        )
        head = page[:page.index("</head>")]
        description = "2026年12月11日（金）朝刊。今日の一言。一つ目の要点です。二つ目の要点です。"
        title = "2026年12月11日（金）朝刊｜AI Navigator"
        expected = {
            'property="og:title"': f'<meta property="og:title" content="{title}">',
            'property="og:description"': f'<meta property="og:description" content="{description}">',
            'property="og:type"': '<meta property="og:type" content="article">',
            'property="og:url"': '<meta property="og:url" content="https://ai-navigator.dev/daily/2026-12-11-am">',
            'property="og:image"': '<meta property="og:image" content="https://ai-navigator.dev/ogp.png">',
            'name="twitter:card"': '<meta name="twitter:card" content="summary_large_image">',
            'name="twitter:title"': f'<meta name="twitter:title" content="{title}">',
            'name="twitter:description"': f'<meta name="twitter:description" content="{description}">',
        }
        for key, tag in expected.items():
            with self.subTest(key=key):
                self.assertEqual(head.count(key), 1)
                self.assertIn(tag, head)
        # og:url は canonical と、og:description は meta description と同じ値
        self.assertIn('<link rel="canonical" href="https://ai-navigator.dev/daily/2026-12-11-am">', head)
        self.assertIn(f'<meta name="description" content="{description}">', head)
        # og:title はページの <title> と同じ
        self.assertIn(f"<title>{title}</title>", head)
        self.assertNotIn("twitter:image", head)
        # SNS のカードも ISSUE_SEO のひとかたまりの中（過去の号の sync で同じ物に置き換わる）
        block = head[head.index("<!-- ISSUE_SEO:start -->"):head.index("<!-- ISSUE_SEO:end -->")]
        self.assertIn('property="og:image"', block)
        self.assertIn('name="twitter:card"', block)

    def test_sync_adds_sns_card_to_old_issue_and_escapes(self):
        row = {"date": "2026-06-24", "edition": "pm", "leadLine": "AIに<分類>を\"任せる\"", "summaryExcerpt": "要約です。"}
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            page_path = output / "2026-06-24-pm.html"
            original = (
                '<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                '<title>旧号</title></head><body><main><footer>f</footer></main></body></html>'
            )
            page_path.write_text(original, encoding="utf-8")
            edition.sync_issue_navigation([row], output)
            once = page_path.read_text(encoding="utf-8")
            edition.sync_issue_navigation([row], output)
            twice = page_path.read_text(encoding="utf-8")
        self.assertEqual(once, twice)
        for key in ('property="og:title"', 'property="og:description"', 'property="og:type"', 'property="og:url"',
                    'property="og:image"', 'name="twitter:card"', 'name="twitter:title"', 'name="twitter:description"'):
            with self.subTest(key=key):
                self.assertEqual(twice.count(key), 1)
        self.assertIn('<meta property="og:title" content="2026年6月24日（水）夕刊｜AI Navigator">', twice)
        self.assertIn('<meta property="og:url" content="https://ai-navigator.dev/daily/2026-06-24-pm">', twice)
        self.assertIn('content="2026年6月24日（水）夕刊。AIに&lt;分類&gt;を&quot;任せる&quot;。要約です。"', twice)
        self.assertNotIn("<分類>", twice)

    def test_rendered_week_only_lists_existing_morning_issues(self):
        rows = [
            {"date": "2026-09-27", "edition": "am", "selectedCount": 10},
            {"date": "2026-09-27", "edition": "pm", "selectedCount": 8},
            {"date": "2026-09-26", "edition": "am", "selectedCount": 9},
        ]
        page = edition.render_html(
            date(2026, 9, 27), "am", [], [],
            {"lead_line": "今日の一言", "summary": "要点", "deep_topics": []},
            "2026-09-27T08:11:00+09:00", rows,
        )
        self.assertIn("今週の朝刊</h2>", page)
        self.assertIn("9/27 (日)", page)
        self.assertIn("9/26 (土)", page)
        self.assertNotIn("9/25", page)
        self.assertNotIn("夕刊", page)
        self.assertIn("次の朝刊は <b>明朝8時ごろ</b>", page)
        self.assertNotIn("次の夕刊", page)

    def test_selected_story_headings_link_to_the_source_url(self):
        selected = [
            {
                "title": "広告集計スプレッドシートの「重さ」を解消するAI診断",
                "summary": "要約A",
                "source": "Example",
                "url": "https://example.com/sheet?q=1&x=2",
                "thumbnail": "https://example.com/thumb.jpg",
            },
            {
                "title": "URLなし記事",
                "summary": "要約B",
                "source": "Local",
                "url": "   ",
            },
        ]
        page = edition.render_html(
            date(2026, 10, 23), "am", selected, selected,
            {
                "lead_line": "今日の一言",
                "summary": "要点",
                "deep_topics": [{"heading": "◆深掘り見出し", "text": "本文"}],
            },
            "2026-10-23T08:11:00+09:00",
            [],
        )
        linked = (
            '<article class="story" id="story-1"><div class="story-copy">'
            '<p class="story-kicker">ARTICLE 01</p>'
            '<h3><a class="story-title" href="https://example.com/sheet?q=1&amp;x=2" '
            'target="_blank" rel="noopener">広告集計スプレッドシートの「重さ」を解消するAI診断</a></h3>'
        )
        plain = (
            '<article class="story" id="story-2"><div class="story-copy">'
            '<p class="story-kicker">ARTICLE 02</p><h3>URLなし記事</h3>'
        )
        self.assertIn(linked, page)
        self.assertIn(
            '<a class="read-link" href="https://example.com/sheet?q=1&amp;x=2" '
            'target="_blank" rel="nofollow noopener">元記事を読む →</a>',
            page,
        )
        self.assertIn(plain, page)
        story2 = page.split('id="story-2"', 1)[1].split("</article>", 1)[0]
        self.assertNotIn("<a ", story2)
        self.assertNotIn("元記事を読む", story2)
        self.assertIn(
            '<a href="#story-1"><span>01</span>広告集計スプレッドシートの「重さ」を解消するAI診断</a>',
            page,
        )
        self.assertIn('<a href="#story-2"><span>02</span>URLなし記事</a>', page)
        self.assertIn('<article class="topic"><h3>◆深掘り見出し</h3>', page)
        self.assertNotIn("story-title", page.split("<article class=\"topic\">", 1)[1].split("</article>", 1)[0])
        self.assertIn(".story h3 a.story-title:hover", page)
        self.assertIn("text-decoration:underline", page)

    def test_deep_topic_source_index_requires_every_sentence_to_cite_one_article(self):
        def sentence(sources):
            return {"text": "本文の説明です。", "sources": sources, "evidence_terms": []}

        copy, _ = edition.verify_and_filter({
            "lead_line": sentence([1]),
            "summary": [sentence([1])],
            "deep_topics": [
                {"heading": "◆同じ記事", "sentences": [sentence([2]), sentence([2])]},
                {"heading": "◆記事が混ざる", "sentences": [sentence([1]), sentence([2])]},
                {"heading": "◆一文が複数記事", "sentences": [sentence([1, 3])]},
            ],
        }, ["本文の説明です。"])
        by_heading = {topic["heading"]: topic for topic in copy["deep_topics"]}
        self.assertEqual(by_heading["◆同じ記事"]["source_index"], 2)
        self.assertNotIn("source_index", by_heading["◆記事が混ざる"])
        self.assertNotIn("source_index", by_heading["◆一文が複数記事"])

        dropped, _ = edition.verify_and_filter({
            "lead_line": sentence([1]),
            "summary": [sentence([1])],
            "deep_topics": [
                {
                    "heading": "◆落ちた文が別記事",
                    "sentences": [
                        sentence([1]),
                        {"text": "売上は99%増えた。", "sources": [2], "evidence_terms": ["99%"]},
                    ],
                },
                {
                    "heading": "◆同じ記事で一文だけ落ちる",
                    "sentences": [
                        sentence([4]),
                        {"text": "売上は99%増えた。", "sources": [4], "evidence_terms": ["99%"]},
                    ],
                },
                {"heading": "◆番号が真偽値", "sentences": [sentence([True])]},
            ],
        }, ["本文の説明です。"])
        dropped_by_heading = {topic["heading"]: topic for topic in dropped["deep_topics"]}
        self.assertNotIn("99%", dropped_by_heading["◆落ちた文が別記事"]["text"])
        self.assertNotIn("source_index", dropped_by_heading["◆落ちた文が別記事"])
        self.assertEqual(dropped_by_heading["◆同じ記事で一文だけ落ちる"]["source_index"], 4)
        self.assertNotIn("source_index", dropped_by_heading["◆番号が真偽値"])
        self.assertIsNone(edition.topic_source_index([sentence(["1"])]))
        self.assertIsNone(edition.topic_source_index([sentence([0])]))
        self.assertIsNone(edition.topic_source_index([sentence([6])]))
        self.assertIsNone(edition.topic_source_index([]))

    def test_topic_source_url_uses_body_order_not_selected_order(self):
        topics = [
            {"heading": "◆三番", "text": "本文", "source_index": 3},
            {"heading": "◆対応なし", "text": "本文"},
            {"heading": "◆URLなし", "text": "本文", "source_index": 2},
            {"heading": "◆範囲外", "text": "本文", "source_index": 9},
        ]
        articles = [
            {"id": "a0", "url": "https://example.com/body-1"},
            {"id": "a1", "url": "   "},
            {"id": "a3", "url": "https://example.com/body-3?q=1&x=2"},
        ]
        edition.bind_topic_source_urls(topics, articles)
        self.assertEqual(topics[0]["source_url"], "https://example.com/body-3?q=1&x=2")
        self.assertNotIn("source_url", topics[1])
        self.assertNotIn("source_url", topics[2])
        self.assertNotIn("source_url", topics[3])

    def test_deep_topic_headings_link_only_when_source_url_is_known(self):
        page = edition.render_html(
            date(2026, 10, 23), "am", [], [],
            {
                "lead_line": "今日の一言",
                "summary": "要点",
                "deep_topics": [
                    {
                        "heading": "◆スプレッドシートの「重さ」をAIで診断し解消する手法",
                        "text": "診断の本文。",
                        "source_url": "https://example.com/sheet?q=1&x=2",
                        "source_index": 2,
                    },
                    {"heading": "◆対応が取れない深掘り", "text": "本文だけ。", "source_index": 1},
                ],
            },
            "2026-10-23T08:11:00+09:00",
            [],
        )
        self.assertIn(
            '<article class="topic"><h3><a class="topic-title" href="https://example.com/sheet?q=1&amp;x=2" '
            'target="_blank" rel="noopener">◆スプレッドシートの「重さ」をAIで診断し解消する手法</a></h3>'
            '<p>診断の本文。</p></article>',
            page,
        )
        self.assertIn('<article class="topic"><h3>◆対応が取れない深掘り</h3><p>本文だけ。</p></article>', page)
        topic_plain = page.split("<h3>◆対応が取れない深掘り</h3>", 1)[1].split("</article>", 1)[0]
        self.assertNotIn("<a ", topic_plain)
        self.assertIn(".topic h3 a.topic-title:hover", page)
        self.assertIn(".topic h3 a.topic-title:focus-visible", page)
        self.assertNotIn("source_index", page)
        payload = edition.sns_post_payload(date(2026, 10, 23), "am", {
            "lead_line": "今日の一言",
            "summary": "要点。",
            "deep_topics": [
                {"heading": "◆リンクあり", "text": "本文", "source_url": "https://example.com/a", "source_index": 1},
            ],
        })
        self.assertEqual(payload["deep_topics"], [{"heading": "◆リンクあり"}])
        self.assertNotIn("source_url", payload["deep_topics"][0])

    def test_generate_binds_deep_topic_url_from_crawled_body_order(self):
        articles = [
            {
                "id": f"a{i}",
                "title": f"title {i}",
                "summary": "summary",
                "source": "Example",
                "url": f"https://example.com/{i}",
                "addedAt": "2026-09-27T08:00:00+09:00",
                "date": "2026-09-27",
            }
            for i in range(6)
        ]
        ranked = [{**article, "on_topic": 1} for article in articles]

        def crawl(article):
            if article["id"] == "a2":
                raise ValueError("short body")
            return ("本文" * 200, "test")

        valid = {
            "lead_line": "あ" * 20,
            "summary": "い" * 400,
            "deep_topics": [
                {"heading": "◆本文3番目", "text": "う" * 300, "source_index": 3},
                {"heading": "◆対応なし", "text": "う" * 300},
                {"heading": "◆範囲外", "text": "う" * 280, "source_index": 9},
            ],
        }
        claim = {"dropped_sentences": [], "checks": [], "checked_sentence_count": 1, "model": "test"}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            input_path = root / "articles.json"
            output = root / "daily"
            output.mkdir()
            input_path.write_text(
                json.dumps({"articles": articles, "latestBatchAt": "2026-09-27T08:11:00+09:00"}),
                encoding="utf-8",
            )
            with patch.object(edition, "run_jev", return_value=ranked), \
                 patch.object(edition, "crawl_body", side_effect=crawl), \
                 patch.object(edition, "generate_copy", return_value={"unused": True}), \
                 patch.object(edition, "verify_and_filter", return_value=(valid, dict(claim))), \
                 patch.object(parse_news, "generate_sitemap"):
                edition.generate(input_path, date(2026, 9, 27), "am", output)
            page = (output / "2026-09-27-am.html").read_text(encoding="utf-8")
            sns = json.loads((output / "2026-09-27-am.sns.json").read_text(encoding="utf-8"))
        self.assertIn(
            '<h3><a class="topic-title" href="https://example.com/3" target="_blank" rel="noopener">◆本文3番目</a></h3>',
            page,
        )
        self.assertNotIn('href="https://example.com/2">◆本文3番目', page)
        self.assertIn("<h3>◆対応なし</h3>", page)
        self.assertIn("<h3>◆範囲外</h3>", page)
        self.assertEqual(
            sns["deep_topics"],
            [{"heading": "◆本文3番目"}, {"heading": "◆対応なし"}, {"heading": "◆範囲外"}],
        )

    def test_rendered_update_time_uses_batch_at(self):
        page = edition.render_html(
            date(2026, 9, 27), "am", [], [],
            {"lead_line": "今日の一言", "summary": "要点", "deep_topics": []},
            "2026-09-27T08:11:57+09:00",
            [{"date": "2026-09-27", "edition": "am", "selectedCount": 10}],
        )
        self.assertIn("更新 08:11</span>", page)
        self.assertNotIn("更新 00:14", page)

    def test_sitemap_includes_archive_and_canonical_edition_urls(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            editions_path = root / "editions.json"
            sitemap_path = root / "sitemap.xml"
            editions_path.write_text(json.dumps([
                {"date": "2026-09-27", "edition": "am"},
                {"date": "2026-09-27", "edition": "pm"},
                {"date": "not-a-date", "edition": "am"},
            ]), encoding="utf-8")
            with patch.object(parse_news, "SITEMAP_FILE", sitemap_path):
                parse_news.generate_sitemap(editions_path)
            urls = [node.text for node in ET.parse(sitemap_path).iter() if node.tag.endswith("loc")]
        self.assertIn("https://ai-navigator.dev/daily/", urls)
        self.assertIn("https://ai-navigator.dev/daily/2026-09-27-am", urls)
        self.assertIn("https://ai-navigator.dev/daily/2026-09-27-pm", urls)
        self.assertFalse(any(".html" in url for url in urls))

    def test_jev_or_gemini_failure_creates_no_issue_and_keeps_editions(self):
        articles = [{"id": "one", "title": "Example", "summary": "Example summary", "source": "Example", "url": "https://example.com/a", "addedAt": "2026-09-27T08:00:00+09:00", "date": "2026-09-27"}]
        for failure_target in ("run_jev", "generate_copy"):
            with self.subTest(failure_target=failure_target), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                input_path = root / "articles.json"
                output = root / "daily"
                output.mkdir()
                input_path.write_text(json.dumps({"articles": articles}), encoding="utf-8")
                before = [{"date": "2026-09-26", "edition": "pm"}]
                (output / "editions.json").write_text(json.dumps(before), encoding="utf-8")
                target_mock = patch.object(edition, failure_target, side_effect=SystemExit(1))
                controls = []
                if failure_target == "generate_copy":
                    ranked = [
                        {**articles[0], "id": f"one-{i}", "url": f"https://example.com/{i}", "on_topic": 1}
                        for i in range(5)
                    ]
                    controls = [patch.object(edition, "run_jev", return_value=ranked), patch.object(edition, "crawl_body", return_value=("x" * 350, "test"))]
                with target_mock, self.assertRaises(SystemExit):
                    for control in controls: control.start()
                    try:
                        edition.generate(input_path, date(2026, 9, 27), "am", output)
                    finally:
                        for control in controls: control.stop()
                self.assertEqual(json.loads((output / "editions.json").read_text(encoding="utf-8")), before)
                self.assertFalse((output / "2026-09-27-am.html").exists())
                self.assertFalse((output / "2026-09-27-am.sns.json").exists())

    def test_note_paywall_is_rejected_when_public_body_is_short(self):
        article = {"id": "paid", "url": "https://note.com/someone/n/nabc"}
        page = Mock(ok=True, text="<html><body><article>短いプレビュー</article></body></html>")
        page.raise_for_status = Mock()
        api = Mock()
        api.raise_for_status = Mock()
        api.json.return_value = {"data": {"body": "<p>短いリード</p>", "can_read": False, "price": 1480}}
        with patch.object(edition.requests, "get", side_effect=[page, api]):
            with self.assertRaises(ValueError) as caught:
                edition.crawl_body(article)
        self.assertIn("有料記事", str(caught.exception))

    def test_one_unreadable_body_is_replaced_by_the_next_ranked_article(self):
        articles = [
            {
                "id": f"a{i}",
                "title": f"title {i}",
                "summary": "summary",
                "source": "Example",
                "url": f"https://example.com/{i}",
                "addedAt": "2026-09-27T08:00:00+09:00",
                "date": "2026-09-27",
            }
            for i in range(6)
        ]
        ranked = [{**article, "on_topic": 1} for article in articles]

        def crawl(article):
            if article["id"] == "a2":
                raise ValueError("short body")
            return ("本文" * 200, "test")

        captured = {}

        def fake_copy(selected, bodies, refinement=""):
            captured["ids"] = [article["id"] for article in selected]
            captured["body_count"] = len(bodies)
            return {"unused": True}

        valid = {
            "lead_line": "あ" * 20,
            "summary": "い" * 400,
            "deep_topics": [
                {"heading": "◆一", "text": "う" * 300},
                {"heading": "◆二", "text": "う" * 300},
                {"heading": "◆三", "text": "う" * 280},
            ],
        }
        claim = {"dropped_sentences": [], "checks": [], "checked_sentence_count": 1, "model": "test"}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            input_path = root / "articles.json"
            output = root / "daily"
            output.mkdir()
            input_path.write_text(
                json.dumps({"articles": articles, "latestBatchAt": "2026-09-27T08:11:00+09:00"}),
                encoding="utf-8",
            )
            with patch.object(edition, "run_jev", return_value=ranked), \
                 patch.object(edition, "crawl_body", side_effect=crawl), \
                 patch.object(edition, "generate_copy", side_effect=fake_copy), \
                 patch.object(edition, "verify_and_filter", return_value=(valid, dict(claim))), \
                 patch.object(parse_news, "generate_sitemap"):
                edition.generate(input_path, date(2026, 9, 27), "am", output)
            page = (output / "2026-09-27-am.html").read_text(encoding="utf-8")
            check = json.loads((output / "2026-09-27-am.claim_check.json").read_text(encoding="utf-8"))
            self.assertTrue((output / "2026-09-27-am.sns.json").exists())
        self.assertEqual(captured["ids"], ["a0", "a1", "a3", "a4", "a5"])
        self.assertEqual(captured["body_count"], 5)
        self.assertEqual([row["id"] for row in check["crawl"]], ["a0", "a1", "a3", "a4", "a5"])
        self.assertEqual(check["skipped_bodies"], [{"id": "a2", "url": "https://example.com/2", "error": "ValueError"}])
        self.assertEqual(check["body_source_ids"], ["a0", "a1", "a3", "a4", "a5"])
        self.assertIn("title 2", page)

    def test_morning_edition_still_fails_when_readable_bodies_are_under_five(self):
        articles = [
            {
                "id": f"a{i}",
                "title": f"title {i}",
                "summary": "summary",
                "source": "Example",
                "url": f"https://example.com/{i}",
                "addedAt": "2026-09-27T08:00:00+09:00",
                "date": "2026-09-27",
            }
            for i in range(5)
        ]
        ranked = [{**article, "on_topic": 1} for article in articles]

        def crawl(article):
            if article["id"] == "a0":
                raise ValueError("short body")
            return ("x" * 350, "test")

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            input_path = root / "articles.json"
            output = root / "daily"
            output.mkdir()
            before = [{"date": "2026-09-26", "edition": "pm"}]
            (output / "editions.json").write_text(json.dumps(before), encoding="utf-8")
            input_path.write_text(json.dumps({"articles": articles}), encoding="utf-8")
            with patch.object(edition, "run_jev", return_value=ranked), \
                 patch.object(edition, "crawl_body", side_effect=crawl), \
                 self.assertRaises(SystemExit):
                edition.generate(input_path, date(2026, 9, 27), "am", output)
            self.assertEqual(json.loads((output / "editions.json").read_text(encoding="utf-8")), before)
            self.assertFalse((output / "2026-09-27-am.html").exists())

    def test_copy_length_still_reports_a_343_character_summary(self):
        content = _edition_copy("い" * 343)
        problem = edition.copy_length_problem(content)
        self.assertIn("要点は343字", problem)
        self.assertIn("350〜450字", problem)

    def test_soften_summary_accepts_near_miss_and_rejects_broken_text(self):
        floor = edition.summary_soft_floor()
        self.assertEqual(floor, 280)
        kept, warning = edition.soften_summary("あ" * 343)
        self.assertEqual(kept, "あ" * 343)
        self.assertIn("343字", warning)
        self.assertIn("採用します", warning)
        at_floor, floor_warning = edition.soften_summary("あ" * floor)
        self.assertEqual(len(at_floor), floor)
        self.assertIn("採用します", floor_warning)
        in_range, quiet = edition.soften_summary("あ" * 400)
        self.assertEqual(in_range, "あ" * 400)
        self.assertIsNone(quiet)
        with self.assertRaises(ValueError):
            edition.soften_summary("あ" * (floor - 1))
        with self.assertRaises(ValueError):
            edition.soften_summary("  ")

    def test_soften_summary_trims_overlong_text_on_sentence_boundaries(self):
        sentence = "これはテストの文章です。"
        self.assertEqual(len(sentence), 12)
        trimmed, warning = edition.soften_summary(sentence * 40)
        self.assertEqual(trimmed, sentence * 37)
        self.assertEqual(len(trimmed), 444)
        self.assertIn("丸めました", warning)

        slight = ("あ" * 300 + "。") + ("い" * 160 + "。")
        self.assertEqual(len(slight), 462)
        kept, slight_warning = edition.soften_summary(slight)
        self.assertEqual(kept, slight)
        self.assertIn("極端ではない", slight_warning)

        blob = "あ" * 500
        kept_blob, blob_warning = edition.soften_summary(blob)
        self.assertEqual(kept_blob, blob)
        self.assertIn("極端ではない", blob_warning)

        long_sentence = "あ" * 300 + "。"
        extreme = long_sentence * 3
        self.assertGreater(len(extreme), edition.SUMMARY_EXTREME_MAX)
        shortened, extreme_warning = edition.soften_summary(extreme)
        self.assertEqual(shortened, long_sentence)
        self.assertGreaterEqual(len(shortened), edition.summary_soft_floor())
        self.assertIn("丸めました", extreme_warning)

    def test_summary_343_chars_is_published_after_two_regenerations(self):
        day = "2026-10-10"
        summary = "い" * 343
        err = io.StringIO()
        with _patched_generation([_edition_copy(summary) for _ in range(3)], day) as (input_path, output, state):
            with redirect_stderr(err):
                edition.generate(input_path, date.fromisoformat(day), "am", output)
            page = (output / f"{day}-am.html").read_text(encoding="utf-8")
            check = json.loads((output / f"{day}-am.claim_check.json").read_text(encoding="utf-8"))
            sns = json.loads((output / f"{day}-am.sns.json").read_text(encoding="utf-8"))
            editions = json.loads((output / "editions.json").read_text(encoding="utf-8"))
        self.assertEqual(state["calls"], 3)
        self.assertEqual(state["refinements"][0], "")
        self.assertIn("要点は343字", state["refinements"][1])
        self.assertIn("要点は343字", state["refinements"][2])
        self.assertIn(summary, page)
        self.assertEqual(sns["summary"], summary)
        self.assertEqual(check["gemini_calls"], 3)
        self.assertTrue(any("343字" in item for item in check["length_warnings"]))
        self.assertIn("採用します", err.getvalue())
        self.assertEqual(editions[0]["date"], day)

    def test_summary_corrected_on_retry_is_used_without_a_warning(self):
        day = "2026-10-10"
        fixed = "い" * 400
        err = io.StringIO()
        with _patched_generation([_edition_copy("い" * 343), _edition_copy(fixed)], day) as (input_path, output, state):
            with redirect_stderr(err):
                edition.generate(input_path, date.fromisoformat(day), "am", output)
            sns = json.loads((output / f"{day}-am.sns.json").read_text(encoding="utf-8"))
            check = json.loads((output / f"{day}-am.claim_check.json").read_text(encoding="utf-8"))
        self.assertEqual(state["calls"], 2)
        self.assertEqual(sns["summary"], fixed)
        self.assertNotIn("length_warnings", check)
        self.assertNotIn("採用します", err.getvalue())

    def test_overlong_summary_is_trimmed_and_published(self):
        day = "2026-10-11"
        sentence = "これはテストの文章です。"
        err = io.StringIO()
        with _patched_generation([_edition_copy(sentence * 40) for _ in range(3)], day) as (input_path, output, state):
            with redirect_stderr(err):
                edition.generate(input_path, date.fromisoformat(day), "am", output)
            sns = json.loads((output / f"{day}-am.sns.json").read_text(encoding="utf-8"))
        self.assertEqual(state["calls"], 3)
        self.assertEqual(sns["summary"], sentence * 37)
        self.assertIn("丸めました", err.getvalue())

    def test_broken_summary_or_lead_still_stops_the_edition(self):
        cases = {
            "short-summary": _edition_copy("い" * 100),
            "short-lead": _edition_copy("い" * 400, lead="短い"),
        }
        for name, copy in cases.items():
            with self.subTest(name=name):
                day = "2026-10-10"
                err = io.StringIO()
                with _patched_generation([copy], day) as (input_path, output, state):
                    before = [{"date": "2026-10-09", "edition": "am"}]
                    (output / "editions.json").write_text(json.dumps(before), encoding="utf-8")
                    with redirect_stderr(err), self.assertRaises(SystemExit):
                        edition.generate(input_path, date.fromisoformat(day), "am", output)
                    self.assertEqual(json.loads((output / "editions.json").read_text(encoding="utf-8")), before)
                    self.assertFalse((output / f"{day}-am.html").exists())
                    self.assertFalse((output / f"{day}-am.sns.json").exists())
                self.assertEqual(state["calls"], 6)
                self.assertIn("文字数条件を6回以内に満たせませんでした", err.getvalue())

    def test_near_miss_lengths_are_still_reported_before_softening(self):
        content = _edition_copy("い" * 400, lead="あ" * 29, deep=_deep(252, 252, 251))
        problem = edition.copy_length_problem(content)
        self.assertIn("今日の一言は29字", problem)
        self.assertIn("15〜25字", problem)
        self.assertIn("深掘りは755字", problem)
        self.assertIn("800〜1200字", problem)
        self.assertNotIn("要点は", problem)

    def test_soften_lead_accepts_near_miss_and_rejects_extremes(self):
        floor = edition.lead_soft_floor()
        self.assertEqual(floor, 12)
        self.assertEqual(edition.LEAD_EXTREME_MAX, 37)
        kept, warning = edition.soften_lead("あ" * 29)
        self.assertEqual(kept, "あ" * 29)
        self.assertIn("29字", warning)
        self.assertIn("採用します", warning)
        at_floor, floor_warning = edition.soften_lead("あ" * floor)
        self.assertEqual(len(at_floor), floor)
        self.assertIn("採用します", floor_warning)
        at_ceiling, ceiling_warning = edition.soften_lead("あ" * edition.LEAD_EXTREME_MAX)
        self.assertEqual(len(at_ceiling), edition.LEAD_EXTREME_MAX)
        self.assertIn("極端ではない", ceiling_warning)
        in_range, quiet = edition.soften_lead("あ" * 20)
        self.assertEqual(in_range, "あ" * 20)
        self.assertIsNone(quiet)
        for broken in ("あ" * (floor - 1), "あ" * (edition.LEAD_EXTREME_MAX + 1), "短い", "  ", ""):
            with self.subTest(broken=broken):
                with self.assertRaises(ValueError):
                    edition.soften_lead(broken)

    def test_soften_deep_accepts_near_miss_trims_overlong_and_rejects_extremes(self):
        floor = edition.deep_soft_floor()
        self.assertEqual(floor, 640)
        self.assertEqual(edition.DEEP_EXTREME_MAX, 1800)
        kept, warning = edition.soften_deep(_deep(252, 252, 251))
        self.assertEqual(sum(len(topic["text"]) for topic in kept), 755)
        self.assertIn("755字", warning)
        self.assertIn("採用します", warning)
        at_floor, floor_warning = edition.soften_deep(_deep(214, 213, 213))
        self.assertEqual(sum(len(topic["text"]) for topic in at_floor), floor)
        self.assertIn("採用します", floor_warning)
        in_range, quiet = edition.soften_deep(_deep(300, 300, 280))
        self.assertIsNone(quiet)
        self.assertEqual(sum(len(topic["text"]) for topic in in_range), 880)

        slight = _deep(500, 500, 500)
        kept_slight, slight_warning = edition.soften_deep(slight)
        self.assertEqual(sum(len(topic["text"]) for topic in kept_slight), 1500)
        self.assertIn("極端ではない", slight_warning)
        self.assertEqual(slight[0]["text"], "う" * 500)

        sentence = "これはテストの文章です。"
        topics = [
            {"heading": "◆一", "text": sentence * 40, "source_url": "https://example.com/1"},
            {"heading": "◆二", "text": sentence * 40, "source_url": "https://example.com/2"},
            {"heading": "◆三", "text": sentence * 40, "source_url": "https://example.com/3"},
        ]
        trimmed, trim_warning = edition.soften_deep(topics)
        self.assertEqual([len(topic["text"]) for topic in trimmed], [480, 480, 240])
        self.assertEqual(trimmed[2]["text"], sentence * 20)
        self.assertEqual(trimmed[2]["source_url"], "https://example.com/3")
        self.assertEqual(trimmed[2]["heading"], "◆三")
        self.assertIn("丸めました", trim_warning)
        self.assertEqual(topics[2]["text"], sentence * 40)

        long_sentence = "あ" * 449 + "。"
        extreme = [
            {"heading": "◆一", "text": long_sentence * 3},
            {"heading": "◆二", "text": long_sentence * 3},
            {"heading": "◆三", "text": long_sentence * 3},
        ]
        shortened, extreme_warning = edition.soften_deep(extreme)
        self.assertEqual([len(topic["text"]) for topic in shortened], [900, 450, 450])
        self.assertIn("丸めました", extreme_warning)
        self.assertIn("大きく超えた", extreme_warning)

        for broken in (_deep(213, 213, 213), _deep(700, 700, 701), [], [{"heading": "◆一", "text": "  "}]):
            with self.subTest(length=sum(len(str(topic.get("text") or "").strip()) for topic in broken)):
                with self.assertRaises(ValueError):
                    edition.soften_deep(broken)

    def test_lead_29_and_deep_755_are_published_after_two_regenerations(self):
        day = "2026-10-24"
        lead = "あ" * 29
        deep = _deep(252, 252, 251)
        err = io.StringIO()
        with _patched_generation([_edition_copy("い" * 400, lead=lead, deep=deep) for _ in range(3)], day) as (
            input_path,
            output,
            state,
        ):
            with redirect_stderr(err):
                edition.generate(input_path, date.fromisoformat(day), "am", output)
            page = (output / f"{day}-am.html").read_text(encoding="utf-8")
            check = json.loads((output / f"{day}-am.claim_check.json").read_text(encoding="utf-8"))
            sns = json.loads((output / f"{day}-am.sns.json").read_text(encoding="utf-8"))
            editions = json.loads((output / "editions.json").read_text(encoding="utf-8"))
        self.assertEqual(state["calls"], 3)
        self.assertEqual(state["refinements"][0], "")
        self.assertIn("今日の一言は29字", state["refinements"][1])
        self.assertIn("深掘りは755字", state["refinements"][1])
        self.assertIn("今日の一言は29字", state["refinements"][2])
        self.assertIn("深掘りは755字", state["refinements"][2])
        self.assertIn(f"<h2>{lead}</h2>", page)
        self.assertEqual(page.count(f"<p>{'う' * 252}</p>"), 2)
        self.assertIn(f"<p>{'う' * 251}</p>", page)
        self.assertEqual(sns["lead_line"], lead)
        self.assertEqual(check["gemini_calls"], 3)
        self.assertEqual(len(check["length_warnings"]), 2)
        self.assertTrue(any("29字" in item and "採用します" in item for item in check["length_warnings"]))
        self.assertTrue(any("755字" in item and "採用します" in item for item in check["length_warnings"]))
        self.assertIn("採用します", err.getvalue())
        self.assertEqual(editions[0]["date"], day)
        self.assertEqual(editions[0]["leadLine"], lead)

    def test_lead_and_deep_corrected_on_retry_are_used_without_a_warning(self):
        day = "2026-10-24"
        fixed = _edition_copy("い" * 400)
        err = io.StringIO()
        with _patched_generation(
            [_edition_copy("い" * 400, lead="あ" * 29, deep=_deep(252, 252, 251)), fixed],
            day,
        ) as (input_path, output, state):
            with redirect_stderr(err):
                edition.generate(input_path, date.fromisoformat(day), "am", output)
            sns = json.loads((output / f"{day}-am.sns.json").read_text(encoding="utf-8"))
            check = json.loads((output / f"{day}-am.claim_check.json").read_text(encoding="utf-8"))
        self.assertEqual(state["calls"], 2)
        self.assertIn("今日の一言は29字", state["refinements"][1])
        self.assertIn("深掘りは755字", state["refinements"][1])
        self.assertEqual(sns["lead_line"], fixed["lead_line"])
        self.assertNotIn("length_warnings", check)
        self.assertNotIn("採用します", err.getvalue())

    def test_overlong_deep_is_trimmed_and_published(self):
        day = "2026-10-24"
        sentence = "これはテストの文章です。"
        topics = [
            {"heading": "◆一", "text": sentence * 40, "source_url": "https://example.com/1"},
            {"heading": "◆二", "text": sentence * 40},
            {"heading": "◆三", "text": sentence * 40},
        ]
        err = io.StringIO()
        with _patched_generation([_edition_copy("い" * 400, deep=topics) for _ in range(3)], day) as (
            input_path,
            output,
            state,
        ):
            with redirect_stderr(err):
                edition.generate(input_path, date.fromisoformat(day), "am", output)
            page = (output / f"{day}-am.html").read_text(encoding="utf-8")
            check = json.loads((output / f"{day}-am.claim_check.json").read_text(encoding="utf-8"))
        self.assertEqual(state["calls"], 3)
        self.assertEqual(page.count(f"<p>{sentence * 40}</p>"), 2)
        self.assertIn(f"<p>{sentence * 20}</p>", page)
        self.assertIn('href="https://example.com/1"', page)
        self.assertIn("丸めました", err.getvalue())
        self.assertTrue(any("丸めました" in item for item in check["length_warnings"]))

    def test_extreme_lead_or_deep_still_stops_the_edition(self):
        cases = {
            "tiny-lead": _edition_copy("い" * 400, lead="あ" * 11),
            "huge-lead": _edition_copy("い" * 400, lead="あ" * 38),
            "tiny-deep": _edition_copy("い" * 400, deep=_deep(213, 213, 213)),
            "huge-deep": _edition_copy("い" * 400, deep=_deep(700, 700, 701)),
        }
        for name, copy in cases.items():
            with self.subTest(name=name):
                day = "2026-10-24"
                err = io.StringIO()
                with _patched_generation([copy], day) as (input_path, output, state):
                    before = [{"date": "2026-10-23", "edition": "am"}]
                    (output / "editions.json").write_text(json.dumps(before), encoding="utf-8")
                    with redirect_stderr(err), self.assertRaises(SystemExit):
                        edition.generate(input_path, date.fromisoformat(day), "am", output)
                    self.assertEqual(json.loads((output / "editions.json").read_text(encoding="utf-8")), before)
                    self.assertFalse((output / f"{day}-am.html").exists())
                    self.assertFalse((output / f"{day}-am.sns.json").exists())
                self.assertEqual(state["calls"], 6)
                self.assertIn("文字数条件を6回以内に満たせませんでした", err.getvalue())
                self.assertNotIn("採用します", err.getvalue())

    def test_parse_gemini_json_accepts_fences_and_preamble(self):
        self.assertEqual(edition.parse_gemini_json('{"ok": true}'), {"ok": True})
        self.assertEqual(edition.parse_gemini_json('```json\n{"ok": true}\n```'), {"ok": True})
        self.assertEqual(
            edition.parse_gemini_json('結果です。\n```JSON\n{"ok": true}\n```\n以上'),
            {"ok": True},
        )
        self.assertEqual(edition.parse_gemini_json('説明\n{"lead": "x"} 完'), {"lead": "x"})
        with self.assertRaises(json.JSONDecodeError):
            edition.parse_gemini_json("not json")
        with self.assertRaises(json.JSONDecodeError):
            edition.parse_gemini_json("[1, 2, 3]")
        with self.assertRaises(json.JSONDecodeError):
            edition.parse_gemini_json(None)

    def test_generate_copy_retries_unparseable_json_then_reads_a_fence(self):
        bad = _gemini_http("これはJSONではありません")
        good = _gemini_http('```json\n{"ok": true}\n```')
        err = io.StringIO()
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(edition.requests, "post", side_effect=[bad, good]) as post, \
             redirect_stderr(err):
            self.assertEqual(edition.generate_copy([], []), {"ok": True})
        self.assertEqual(post.call_count, 2)
        self.assertIn("再試行します", err.getvalue())

    def test_generate_copy_stops_after_three_unparseable_replies(self):
        bad = _gemini_http("{")
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), \
             patch.object(edition.requests, "post", side_effect=[bad, bad, bad]) as post, \
             redirect_stderr(io.StringIO()):
            with self.assertRaises(json.JSONDecodeError):
                edition.generate_copy([], [])
        self.assertEqual(post.call_count, 3)


    def test_notation_differences_stay_and_unsupported_numbers_still_drop(self):
        body = "価格は100円です。費用は1000円。OpenAIとChatGPTを比べた。Claude 3.5を公開した。比率は32%です。"
        kept = [
            "価格は100 円です。",
            "費用は１，０００円です。",
            "OpenAI ChatGPTを比べた。",
            "Claude 3.5 を公開した。",
            "比率は32％です。",
        ]
        copy, check = edition.verify_and_filter({
            "lead_line": _cited("価格は100円です"),
            "summary": [_cited(text) for text in kept],
            "deep_topics": [
                {"heading": "◆一", "sentences": [_cited("価格は100円です。")]},
                {"heading": "◆二", "sentences": [_cited("価格は100円です。")]},
                {"heading": "◆三", "sentences": [_cited("価格は100円です。")]},
            ],
        }, [body])
        for text in kept:
            self.assertIn(text, copy["summary"])
        self.assertEqual(check["dropped_sentences"], [])
        with self.assertRaises(edition.IncompleteEdition):
            edition.verify_and_filter({
                "lead_line": _cited("売上は99%増えた"),
                "summary": [_cited("売上は99%増えた。")],
                "deep_topics": [
                    {"heading": "◆一", "sentences": [_cited("本文の説明です。")]},
                    {"heading": "◆二", "sentences": [_cited("本文の説明です。")]},
                    {"heading": "◆三", "sentences": [_cited("本文の説明です。")]},
                ],
            }, ["本文の説明です。"])

    def test_title_and_media_count_as_sources_and_string_ids_link(self):
        body = "更新の案内だけが本文にあります。"
        content = {
            "lead_line": _cited("Canvasを更新した", ["1"]),
            "summary": [_cited("ITmediaがCanvasを伝えた。", ["１"])],
            "deep_topics": [
                {"heading": "◆一", "text": "Canvasを更新した。", "sources": ["2"]},
                {"heading": "◆二", "sentences": [_cited("更新の案内だけが本文にあります。", [2])]},
                {"heading": "◆三", "sentences": [_cited("更新の案内だけが本文にあります。", [2])]},
            ],
        }
        articles = [
            {"title": "Gemini Canvasを更新", "source": "ITmedia"},
            {"title": "別の記事", "source": "Example"},
        ]
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(edition.IncompleteEdition) as caught:
            edition.verify_and_filter(content, [body])
        self.assertIn("今日の一言", str(caught.exception))
        self.assertIn("本文に無い語", err.getvalue())
        self.assertIn("Canvas", err.getvalue())
        copy, _ = edition.verify_and_filter(content, [body], articles)
        self.assertIn("Canvas", copy["lead_line"])
        self.assertIn("ITmedia", copy["summary"])
        self.assertEqual(copy["deep_topics"][0]["source_index"], 2)

    def test_zero_based_sources_and_string_shape_are_logged_and_incomplete(self):
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(edition.IncompleteEdition) as caught:
            edition.verify_and_filter({
                "lead_line": _cited("本文の説明です。", [0]),
                "summary": "本文の説明です。",
                "deep_topics": [{"heading": "◆一", "text": "本文の説明です。"}],
            }, ["本文の説明です。"])
        self.assertIn("照合後に必須の朝刊文章が残りませんでした", str(caught.exception))
        self.assertIn("今日の一言", str(caught.exception))
        log = err.getvalue()
        self.assertIn("照合で除外", log)
        self.assertIn("根拠記事番号が1〜5ではありません", log)
        self.assertNotIn("AttributeError", log)

    def test_extra_verified_topics_are_trimmed_with_a_warning(self):
        content = _gemini_verified_copy()
        content["deep_topics"].append({"heading": "◆四", "sentences": [_cited("え" * 20)]})
        err = io.StringIO()
        with redirect_stderr(err):
            copy, check = edition.verify_and_filter(content, ["本文"])
        self.assertEqual([topic["heading"] for topic in copy["deep_topics"]], ["◆一", "◆二", "◆三"])
        self.assertIn("4本", check["verification_warnings"][0])
        self.assertEqual(err.getvalue(), "")

    def test_minimum_copy_uses_body_excerpts_inside_length_targets(self):
        sentence = "クロールした記事の本文です。"
        body = sentence * 40
        articles = _articles_for("2026-11-24")
        copy = edition.build_minimum_copy(articles, [body] * 5)
        self.assertEqual(copy["lead_line"], "今日の記事から5本を選びました")
        self.assertGreaterEqual(len(copy["summary"]), edition.SUMMARY_TARGET_MIN)
        self.assertLessEqual(len(copy["summary"]), edition.SUMMARY_TARGET_MAX)
        self.assertEqual(len(copy["deep_topics"]), 3)
        total = sum(len(topic["text"]) for topic in copy["deep_topics"])
        self.assertGreaterEqual(total, edition.DEEP_TARGET_MIN)
        self.assertLessEqual(total, edition.DEEP_TARGET_MAX)
        self.assertIn(sentence, copy["summary"])
        self.assertEqual(copy["deep_topics"][0]["source_index"], 1)
        self.assertTrue(copy["deep_topics"][0]["heading"].startswith("◆title 0"))

    def test_unsupported_copy_is_regenerated_then_published(self):
        day = "2026-11-24"
        err = io.StringIO()
        with _patched_real_verify([_gemini_unsupported_copy(), _gemini_verified_copy()], day) as (
            input_path,
            output,
            state,
        ):
            with redirect_stderr(err):
                edition.generate(input_path, date.fromisoformat(day), "am", output)
            page = (output / f"{day}-am.html").read_text(encoding="utf-8")
            check = json.loads((output / f"{day}-am.claim_check.json").read_text(encoding="utf-8"))
            self.assertTrue((output / f"{day}-am.sns.json").is_file())
        self.assertEqual(state["calls"], 2)
        self.assertEqual(state["refinements"][0], "")
        self.assertIn("本文に無い語", state["refinements"][1])
        self.assertIn("99%", state["refinements"][1])
        self.assertIn("あ" * 20, page)
        self.assertNotIn("99%", page)
        self.assertEqual(check["gemini_calls"], 2)
        self.assertEqual(check["claim_failures"], 1)
        self.assertNotIn("verification_warnings", check)
        log = err.getvalue()
        self.assertIn("照合で除外", log)
        self.assertIn("99%", log)
        self.assertIn("再生成します（1/2）", log)
        self.assertNotIn("抜粋", log)
        self.assertNotIn("sns_skipped", check)

    def test_repeated_claim_failure_publishes_excerpt_with_warning(self):
        day = "2026-11-24"
        sentence = "クロールした記事の本文です。"
        err = io.StringIO()
        with _patched_real_verify([_gemini_unsupported_copy()], day, body=sentence * 40) as (
            input_path,
            output,
            state,
        ):
            stale = output / f"{day}-am.sns.json"
            stale.write_text('{"lead_line":"前回の一言"}', encoding="utf-8")
            with redirect_stderr(err):
                edition.generate(input_path, date.fromisoformat(day), "am", output)
            page = (output / f"{day}-am.html").read_text(encoding="utf-8")
            check = json.loads((output / f"{day}-am.claim_check.json").read_text(encoding="utf-8"))
            editions = json.loads((output / "editions.json").read_text(encoding="utf-8"))
            self.assertFalse(stale.exists())
        self.assertEqual(state["calls"], 3)
        self.assertIn("99%", state["refinements"][1])
        self.assertIn("99%", state["refinements"][2])
        self.assertIn("今日の記事から5本を選びました", page)
        self.assertIn(sentence, page)
        self.assertNotIn("99%", page)
        self.assertNotIn("この記事をシェア", page)
        self.assertIn('class="topic-title" href="https://example.com/0"', page)
        self.assertGreaterEqual(len(editions[0]["summaryExcerpt"]), 20)
        self.assertEqual(check["claim_failures"], 3)
        self.assertEqual(check["gemini_calls"], 3)
        self.assertTrue(any("抜粋" in item for item in check["verification_warnings"]))
        self.assertIn("sns.jsonは書きません", check["sns_skipped"])
        self.assertEqual(editions[0]["date"], day)
        self.assertEqual(editions[0]["leadLine"], "今日の記事から5本を選びました")
        log = err.getvalue()
        self.assertIn("照合で除外", log)
        self.assertIn("再生成します（1/2）", log)
        self.assertIn("再生成します（2/2）", log)
        self.assertIn("記事本文の抜粋で朝刊を出します", log)
        self.assertIn("朝刊のSNSお知らせは投稿しません", log)
        self.assertIn("::warning title=朝刊SNSを見送り::", log)

    def test_excerpt_fallback_still_publishes_when_bodies_are_too_short(self):
        day = "2026-11-24"
        err = io.StringIO()
        with _patched_real_verify([_gemini_unsupported_copy()], day, body="あ" * 50) as (
            input_path,
            output,
            state,
        ):
            with redirect_stderr(err):
                edition.generate(input_path, date.fromisoformat(day), "am", output)
            self.assertTrue((output / f"{day}-am.html").is_file())
            self.assertFalse((output / f"{day}-am.sns.json").is_file())
        self.assertEqual(state["calls"], 3)
        log = err.getvalue()
        self.assertIn("抜粋のためこのまま出します", log)
        self.assertIn("記事本文の抜粋で朝刊を出します", log)
        self.assertIn("朝刊のSNSお知らせは投稿しません", log)

    def test_excerpt_drops_chrome_and_keeps_the_article_sentence(self):
        sentence = "クロールした記事の本文です。"
        chrome = (
            "ホーム メニュー この記事をシェア 関連記事 あわせて読みたい "
            "Cookieの使用に同意 ニュースレターに登録 購読案内 スポンサーリンク "
        )
        articles = _articles_for("2026-11-24")
        copy = edition.build_minimum_copy(articles, [chrome + sentence * 40] * 5)
        self.assertIn(sentence, copy["summary"])
        self.assertIn(sentence, copy["deep_topics"][0]["text"])
        for banned in (
            "この記事をシェア",
            "関連記事",
            "あわせて読みたい",
            "Cookieの使用に同意",
            "ニュースレターに登録",
            "購読案内",
            "スポンサーリンク",
        ):
            self.assertNotIn(banned, copy["summary"])
            self.assertNotIn(banned, copy["deep_topics"][0]["text"])

    def test_excerpt_keeps_news_that_mentions_ads_or_cookies(self):
        sentence = "Cookieの新しい規制が広告配信のルールを変えます。"
        copy = edition.build_minimum_copy(_articles_for("2026-11-24"), [sentence * 40] * 5)
        self.assertIn(sentence, copy["summary"])
        self.assertIn(sentence, copy["deep_topics"][0]["text"])

    def test_chrome_only_body_uses_article_summary(self):
        chrome = "ホーム メニュー この記事をシェア 関連記事 Cookieの使用に同意 ニュースレターに登録"
        articles = _articles_for("2026-11-24")
        for index, article in enumerate(articles):
            article["summary"] = f"記事{index}の要点です。"
        copy = edition.build_minimum_copy(articles, [chrome] * 5)
        self.assertIn("記事0の要点です。", copy["summary"])
        self.assertIn("記事0の要点です。", copy["deep_topics"][0]["text"])
        self.assertNotIn("この記事をシェア", copy["summary"])
        self.assertNotIn("この記事をシェア", copy["deep_topics"][0]["text"])
        self.assertNotIn("Cookieの使用に同意", copy["summary"])


if __name__ == "__main__":
    unittest.main()

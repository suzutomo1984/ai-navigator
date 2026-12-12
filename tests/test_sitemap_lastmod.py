"""sitemap の固定ページの lastmod が「生成した日」ではなく「中身が変わった日」になることを確かめる（SEO 診断の 2週目）。"""
import json
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import parse_news

ROOT = Path(__file__).resolve().parents[1]
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def lastmods(sitemap_path: Path) -> dict[str, str | None]:
    result = {}
    for url in ET.parse(sitemap_path).getroot().iter(f"{NS}url"):
        loc = url.find(f"{NS}loc").text
        node = url.find(f"{NS}lastmod")
        result[loc.removeprefix("https://ai-navigator.dev")] = node.text if node is not None else None
    return result


class SitemapLastmodTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.sitemap = self.root / "sitemap.xml"
        self.articles = self.root / "articles.json"
        self.editions = self.root / "editions.json"
        self.privacy = self.root / "privacy.html"
        self.privacy.write_text("<p>制定日: 2026年10月1日<br>改定日: 2026年11月3日</p>", encoding="utf-8")
        self.articles.write_text(json.dumps({
            "articles": [
                # 日本時間に直すと 12/09（UTC では 12/08）
                {"url": "https://example.com/a", "addedAt": "2026-12-08T20:00:00+00:00"},
                {"url": "https://example.com/b", "addedAt": "2026-12-05T05:00:00+09:00"},
                {"url": "https://example.com/o", "addedAt": "2026-12-07T05:00:00+09:00", "isOfficial": True},
                {"url": "https://example.com/x", "addedAt": ""},
            ],
            "trending": [{"date": "2026-12-10"}, {"date": "2026-11-30"}],
        }), encoding="utf-8")
        self.editions.write_text(json.dumps([
            {"date": "2026-12-08", "edition": "am"},
            {"date": "2026-12-06", "edition": "am"},
            {"date": "not-a-date", "edition": "am"},
        ]), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def generate(self, today: date) -> str:
        with patch.object(parse_news, "SITEMAP_FILE", self.sitemap):
            parse_news.generate_sitemap(self.editions, self.articles, self.privacy, today=today)
        return self.sitemap.read_text(encoding="utf-8")

    def test_fixed_pages_use_the_day_their_content_changed(self):
        self.generate(date(2026, 12, 20))
        got = lastmods(self.sitemap)
        self.assertEqual(got["/news"], "2026-12-09")
        self.assertEqual(got["/official"], "2026-12-07")
        self.assertEqual(got["/daily/"], "2026-12-08")
        self.assertEqual(got["/"], "2026-12-10")  # Trending の最新日が一番新しい
        self.assertEqual(got["/about"], parse_news.ABOUT_LASTMOD)
        self.assertEqual(got["/privacy"], "2026-11-03")
        self.assertEqual(got["/daily/2026-12-08-am"], "2026-12-08")
        self.assertNotIn("2026-12-20", got.values())  # 生成した日は使わない

    def test_regenerating_on_a_later_day_without_new_content_changes_nothing(self):
        first = self.generate(date(2026, 12, 12))
        later = self.generate(date(2027, 1, 20))
        self.assertEqual(first, later)

    def test_new_article_today_moves_only_its_pages(self):
        self.generate(date(2026, 12, 12))
        before = lastmods(self.sitemap)
        data = json.loads(self.articles.read_text(encoding="utf-8"))
        data["articles"].append({"url": "https://example.com/new", "addedAt": "2026-12-12T05:10:00+09:00"})
        self.articles.write_text(json.dumps(data), encoding="utf-8")
        self.generate(date(2026, 12, 12))
        after = lastmods(self.sitemap)
        self.assertEqual(after["/news"], "2026-12-12")
        self.assertEqual(after["/"], "2026-12-12")
        for path in ("/official", "/about", "/privacy", "/daily/"):
            self.assertEqual(after[path], before[path], path)

    def test_article_without_url_does_not_move_news(self):
        # URL の無い記事は画面に出ず、apply_existing_added_at が毎回今日の addedAt を付ける
        data = json.loads(self.articles.read_text(encoding="utf-8"))
        data["articles"].append({"url": "", "addedAt": "2026-12-12T05:10:00+09:00"})
        data["articles"].append({"addedAt": "2026-12-12T05:10:00+09:00", "isOfficial": True})
        self.articles.write_text(json.dumps(data), encoding="utf-8")
        self.generate(date(2026, 12, 12))
        got = lastmods(self.sitemap)
        self.assertEqual(got["/news"], "2026-12-09")
        self.assertEqual(got["/official"], "2026-12-07")
        self.assertEqual(got["/"], "2026-12-10")

    def test_missing_sources_leave_lastmod_out_instead_of_today(self):
        self.articles.unlink()
        self.privacy.write_text("<p>改定日の書いていないページ</p>", encoding="utf-8")
        self.generate(date(2026, 12, 20))
        got = lastmods(self.sitemap)
        self.assertIsNone(got["/news"])
        self.assertIsNone(got["/official"])
        self.assertIsNone(got["/privacy"])
        self.assertEqual(got["/"], "2026-12-08")  # 朝刊の最新号だけは読める
        self.assertEqual(got["/daily/"], "2026-12-08")
        self.assertEqual(got["/about"], parse_news.ABOUT_LASTMOD)
        self.assertNotIn("2026-12-20", got.values())  # 生成した日は使わない

    def test_future_dates_stop_at_today(self):
        data = json.loads(self.articles.read_text(encoding="utf-8"))
        data["articles"].append({"url": "https://example.com/f", "addedAt": "2026-12-30T05:00:00+09:00"})
        self.articles.write_text(json.dumps(data), encoding="utf-8")
        self.generate(date(2026, 12, 12))
        self.assertEqual(lastmods(self.sitemap)["/news"], "2026-12-12")

    def test_real_privacy_page_has_a_revised_date(self):
        revised = parse_news.privacy_revised_date(ROOT / "privacy.html")
        self.assertIsNotNone(revised)
        committed = last_commit_date(ROOT / "privacy.html")
        if committed is None:
            self.skipTest("git の履歴が無い（浅い clone など）")
        # 改定日は、ポリシーの文を最後に変えたコミットより後にはならない
        self.assertLessEqual(revised, committed)

    def test_about_lastmod_matches_last_commit_of_about_html(self):
        committed = last_commit_date(ROOT / "about.html")
        if committed is None:
            self.skipTest("git の履歴が無い（浅い clone など）")
        self.assertEqual(
            parse_news.ABOUT_LASTMOD, committed.isoformat(),
            "about.html を直したら parse_news.ABOUT_LASTMOD も同じコミットで直す",
        )


def last_commit_date(path: Path) -> date | None:
    """git の最終コミット日（日本時間）。git が無い・浅い clone・未コミットなら None。"""
    try:
        shallow = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--is-shallow-repository"],
                                 capture_output=True, text=True, check=True).stdout.strip()
        if shallow != "false":
            return None
        stamp = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%cI", "--", str(path)],
                               capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    if not stamp:
        return None
    return datetime.fromisoformat(stamp).astimezone(parse_news.JST).date()


if __name__ == "__main__":
    unittest.main()

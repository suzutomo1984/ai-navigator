import json
import re
import shutil
from pathlib import Path
import sys
import socket
from datetime import date, timedelta
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_articles as builder
from preview_articles import create_server

ROOT = Path(__file__).resolve().parents[1]


def draft_posts(tmp_path):
    # Tests start from a draft copy so publishing the real post does not change them.
    # 写すのは本番の原稿だけ（手元の準備中の原稿は git で追跡していないので、テストの結果を左右させない）。
    shutil.copytree(ROOT / 'posts/本番', tmp_path / 'posts/本番')
    post = tmp_path / 'posts/本番/bitwarden-to-1password.md'
    post.write_text(re.sub(r'(?m)^published:.*$', 'published:', post.read_text(encoding='utf-8')), encoding='utf-8')
    return post


# 一覧・サムネまわりのテスト用の原稿。実際の原稿（posts/*.md）は image を足すなど中身が変わるので、
# 「image の無い記事」を前提にするテストはこれを使う（2026-12-05、実際の原稿に image を足して4件落ちたため）。
PLAIN_POST = '''---
slug: plain-post
title: テスト用の記事
description: 一覧とサムネのテストに使う、image の無い記事です。
eyebrow: AI実録
answer: テスト用の答えです。
published:
checked: 2026-10-27
pr: false
sources:
  - title: 出典の名前
    url: https://example.com/
---

テスト用の導入です。

## 最初の見出し

本文です。
'''


def plain_post(tmp_path, published=''):
    # posts/本番/ を空にして、image の無いテスト用原稿だけを置く。
    posts = tmp_path / 'posts/本番'
    posts.mkdir(parents=True, exist_ok=True)
    for path in posts.glob('*.md'):
        path.unlink()
    post = posts / 'plain-post.md'
    text = PLAIN_POST.replace('published:\n', f'published: {published}\n') if published else PLAIN_POST
    post.write_text(text, encoding='utf-8')
    return post


def test_faq_and_json_and_unpublished(tmp_path):
    meta, body = builder.load_post(draft_posts(tmp_path))
    questions = builder.faq(body)
    assert len(questions) == 5
    assert questions[0]['name'] == 'パスキーはファイル取り込みで移りますか'
    page = builder.render_article(meta, body)
    data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page).group(1))
    assert [item['@type'] for item in data] == ['Article', 'FAQPage', 'BreadcrumbList']
    assert data[1]['mainEntity'] == questions
    assert 'datePublished' not in data[0]
    # 確認日は原稿を直すたびに変わるので、原稿の checked と比べる（2026-12-11 に原稿の checked が変わって落ちていた）。
    assert data[0]['dateModified'] == meta['checked']
    # 書き手は /about の運営者（Person）。X・Threads は運営元（Organization）の sameAs（2026-12-12）。
    assert data[0]['author'] == {'@type':'Person','name':'tomomo','url':builder.BASE+'/about#operator','worksFor':{'@id':builder.BASE+'/#organization'}}
    assert data[0]['publisher']['@type'] == 'Organization' and data[0]['publisher']['name'] == 'AI Navigator'
    assert data[0]['publisher']['sameAs'] == [url for _, url in builder.FOLLOW_LINKS]


def test_article_has_author_box_and_follow_links(tmp_path):
    # 記事の頭に「書いた人」の箱、本文の後にフォローの箱。どちらにも X と Threads（2026-12-12。X から来た人がフォローする場所が無かった）。
    meta, body = builder.load_post(draft_posts(tmp_path))
    page = builder.render_article(meta, body)
    top = page[page.index('<aside class="author-box"'):page.index('<aside class="answer">')]
    end = page[page.index('<aside class="follow-box"'):page.index('<section class="sources">')]
    assert page.index('<div class="article-meta">') < page.index('<aside class="author-box"') < page.index('<article class="article-body">') < page.index('<aside class="follow-box"')
    assert '<a href="/about#operator">tomomo</a>' in top
    for part in (top, end):
        assert 'href="https://x.com/AINavigatorJP" target="_blank" rel="noopener"' in part
        assert 'href="https://www.threads.com/@nori12162" target="_blank" rel="noopener"' in part
    assert '（新しいタブで開く）' in end


def test_article_footer_does_not_say_ai_wrote_it(tmp_path):
    # 記事と記事一覧のフッターは、ニュースの説明（生成AIが要約・分類）でなく記事に合う説明にする。about.html の文が変わって差し替えが空振りしたら、ここで落ちる。
    meta, body = builder.load_post(draft_posts(tmp_path))
    for page in (builder.render_article(meta, body), builder.shell('題', '説明', builder.BASE + '/articles/', '<p>一覧</p>')):
        footer = page[page.index('<footer id="site-footer">'):]
        assert '<p class="footer-desc">' + builder.ARTICLE_FOOTER_DESC + '</p>' in footer
        assert '生成AI' not in footer and '毎日自動更新' not in footer
        assert '運営: tomomo / ' in footer


def test_article_and_list_pages_have_footer_with_privacy_and_operator_links():
    # 外部送信の公表（プライバシーポリシー）と運営者情報へ、記事ページからも1クリックで行けること（2026-12-10）。
    page = builder.shell('題', '説明', builder.BASE + '/articles/x', '<p>本文</p>', is_article=True)
    footer = page[page.index('<footer id="site-footer">'):]
    assert footer.index('</footer>') < footer.index('</body>')
    assert '<a href="/privacy">プライバシーポリシー</a>' in footer
    assert '<a href="/about#operator">運営者情報</a>' in footer


def test_placeholder():
    assert builder.markdown('【画像: 画面の説明】') == '<figure class="placeholder">画像: 画面の説明</figure>'


def test_fenced_code_block_is_escaped_and_copyable():
    body = '前の段落\n```powershell\nirm https://x/install.ps1 | iex\n# <comment> & **raw**\n  - indented\n```\n後の段落'
    out = builder.markdown(body)
    assert out.startswith('<p>前の段落</p>\n<div class="code-block">')
    assert '<span class="code-lang">PowerShell</span>' in out
    assert '<pre><code>irm https://x/install.ps1 | iex\n# &lt;comment&gt; &amp; **raw**\n  - indented</code></pre>' in out
    assert 'class="copy-btn"' in out and out.endswith('<p>後の段落</p>')
    assert '<table' not in out and '<h' not in out and '<li>' not in out


def test_only_long_inline_code_may_wrap():
    assert builder.inline('`npm list -g`') == '<code>npm list -g</code>'
    long = builder.inline('`https://antigravity.google/cli/install.ps1`')
    assert long == '<code class="long">https://antigravity.google/cli/install.ps1</code>'


def test_affiliate_links_are_sponsored_and_others_unchanged():
    # 案件（ASP）のリンクだけ rel="sponsored nofollow noopener"。公式サイトは rel="noopener" のまま、サイト内は rel なし（2026-12-12、freee の記事に A8 のリンクを置くため）。
    a8 = builder.inline('[申し込み](https://px.a8.net/svt/ejp?a8mat=4BIL0B+5R6W2I+3SPO+9FDI8Y)')
    assert a8 == ('<a class="ext-link" href="https://px.a8.net/svt/ejp?a8mat=4BIL0B+5R6W2I+3SPO+9FDI8Y" target="_blank" '
                  'rel="sponsored nofollow noopener">申し込み' + builder.EXT_LABEL + '</a>')
    assert 'rel="sponsored nofollow noopener"' in builder.inline('[もしも](https://af.moshimo.com/af/c/click?a_id=1)')
    assert 'rel="sponsored nofollow noopener"' in builder.inline('[大文字](https://PX.A8.NET/svt/ejp?a8mat=X)')
    official = builder.inline('[freee会計](https://www.freee.co.jp/accounting/)')
    assert 'rel="noopener"' in official and 'sponsored' not in official and 'nofollow' not in official
    # ホスト名の完全一致で見る。似た名前の別ホストは普通の外部リンク。
    for fake in ('https://px.a8.net.example.com/x', 'https://notpx.a8.net/x', 'https://example.com/?u=px.a8.net'):
        assert 'sponsored' not in builder.inline('[x](' + fake + ')')
    assert builder.inline('[記事](https://ai-navigator.dev/articles/x)') == '<a href="https://ai-navigator.dev/articles/x">記事</a>'


def test_pr_post_shows_pr_label_and_sponsored_link(tmp_path):
    # pr: true の記事は題の上に【PR】、案件リンクは sponsored。pr: false なら【PR】は出ない（記事の作り方と公開手順 5・78行）。
    # 本番の原稿の中身に結び付けると、原稿を直した日に落ちる（12/5・12/11 の例）ので、テスト用の原稿で確かめる。
    text = PLAIN_POST.replace('pr: false', 'pr: true') + '\nPR｜下のリンクから申し込むと、運営者に紹介料が入ります。\n\n- [申し込み](https://px.a8.net/svt/ejp?a8mat=X)\n'
    post = tmp_path / 'pr-post.md'
    post.write_text(text, encoding='utf-8')
    meta, body = builder.load_post(post)
    page = builder.render_article(meta, body)
    assert '<div class="eyebrow">【PR】 AI実録</div>' in page
    assert page.index('<div class="eyebrow">【PR】') < page.index('<h1>')
    assert 'href="https://px.a8.net/svt/ejp?a8mat=X" target="_blank" rel="sponsored nofollow noopener"' in page
    assert page.index('<p>PR｜') < page.index('px.a8.net')
    plain = tmp_path / 'plain.md'
    plain.write_text(PLAIN_POST, encoding='utf-8')
    assert '【PR】' not in builder.render_article(*builder.load_post(plain))


def test_copy_script_only_on_pages_with_code():
    meta, body = builder.load_post(ROOT / 'posts/本番/bitwarden-to-1password.md')
    assert 'copy-btn' not in builder.render_article(meta, body).split('</style>')[1]
    page = builder.render_article(meta, '```shell\nagy update\n```')
    assert '<span class="code-lang">ターミナル</span>' in page and 'navigator.clipboard' in page


def test_toc_links_only_to_body_h2():
    meta, body = builder.load_post(ROOT / 'posts/本番/bitwarden-to-1password.md')
    page = builder.render_article(meta, body)
    toc = re.search(r'<details class="article-toc".*?</details>', page).group()
    links = re.findall(r'<a href="#(sec-\d+)">(.*?)</a>', toc)
    h2 = re.findall(r'<h2 id="(sec-\d+)">(.*?)</h2>', page)
    assert len(links) == len(h2) == 9
    assert links == h2
    assert all(page.count(f'id="{ident}"') == 1 for ident, _ in links)
    assert all(title not in toc for title in re.findall(r'<h3>(.*?)</h3>', page))
    assert page.index('</aside>') < page.index('<details class="article-toc"') < page.index('<h2 id="sec-1">')


def test_repeated_headings_have_unique_links():
    meta, _ = builder.load_post(ROOT / 'posts/本番/bitwarden-to-1password.md')
    page = builder.render_article(meta, '## 同じ見出し\n本文\n\n## 同じ見出し\n本文')
    assert re.findall(r'<h2 id="(sec-\d+)">', page) == ['sec-1', 'sec-2']
    assert re.findall(r'href="#(sec-\d+)"', page) == ['sec-1', 'sec-2']


def test_build_twice_is_idempotent(tmp_path):
    draft_posts(tmp_path)
    post = tmp_path / 'posts/本番/bitwarden-to-1password.md'
    post.write_text(post.read_text(encoding='utf-8').replace('published:\n', 'published: 2026-10-30\n'), encoding='utf-8')
    for name in ('sitemap.xml', 'llms.txt'):
        shutil.copy(ROOT / name, tmp_path / name)
    builder.build(tmp_path, publish=True, today=date(2026, 10, 31))
    before = {name: (tmp_path / name).read_text(encoding='utf-8') for name in ('sitemap.xml', 'llms.txt')}
    builder.build(tmp_path, publish=True, today=date(2026, 10, 31))
    for name, text in before.items():
        assert (tmp_path / name).read_text(encoding='utf-8') == text
        assert text.count('https://ai-navigator.dev/articles/bitwarden-to-1password') == 1
    assert before['sitemap.xml'].count('<loc>https://ai-navigator.dev/articles/</loc>') == 1


def test_preview_drafts_and_publish_cleanup(tmp_path):
    draft_posts(tmp_path)
    for name in ('sitemap.xml', 'llms.txt'):
        shutil.copy(ROOT / name, tmp_path / name)
    today = date(2026, 10, 31)
    draft = tmp_path / 'posts/本番/bitwarden-to-1password.md'
    text = draft.read_text(encoding='utf-8')
    future = text.replace('slug: bitwarden-to-1password', 'slug: future').replace('published:\n', f'published: {today + timedelta(days=1)}\n')
    (tmp_path / 'posts/本番/future.md').write_text(future, encoding='utf-8')
    (tmp_path / 'posts/_bad.md').write_text('not valid', encoding='utf-8')
    before = {name: (tmp_path / name).read_bytes() for name in ('sitemap.xml', 'llms.txt')}
    builder.build(tmp_path, today=today)
    for name in ('bitwarden-to-1password', 'future'):
        page = (tmp_path / 'articles' / (name+'.html')).read_text(encoding='utf-8')
        assert '下書き（公開前）・このページは本番に出ません' in page
        assert '<meta name="robots" content="noindex">' in page
    index = (tmp_path / 'articles/index.html').read_text(encoding='utf-8')
    drafts = [p for p in (tmp_path / 'posts/本番').glob('*.md') if not p.name.startswith('_')]
    assert index.count('class="draft-badge"') == len(drafts)
    assert all((tmp_path / name).read_bytes() == value for name, value in before.items())
    (tmp_path / 'articles/stale.html').write_text('old', encoding='utf-8')
    # 公開が0本だと止まる（下の test_publish_zero_articles_stops）ので、公開日が来た記事を1本足してから掃除を確かめる。
    (tmp_path / 'posts/本番/live-one.md').write_text(PLAIN_POST.replace('slug: plain-post', 'slug: live-one').replace('published:\n', 'published: 2026-10-30\n'), encoding='utf-8')
    builder.build(tmp_path, publish=True, today=today)
    assert sorted(p.name for p in (tmp_path / 'articles').glob('*.html')) == ['index.html', 'live-one.html']
    assert 'class="draft-badge"' not in (tmp_path / 'articles/index.html').read_text(encoding='utf-8')
    assert 'https://ai-navigator.dev/articles/future' not in (tmp_path / 'sitemap.xml').read_text(encoding='utf-8')
    assert 'https://ai-navigator.dev/articles/bitwarden-to-1password' not in (tmp_path / 'llms.txt').read_text(encoding='utf-8')


def test_publish_today_and_validation_preserves_html(tmp_path):
    draft_posts(tmp_path)
    for name in ('sitemap.xml', 'llms.txt'):
        shutil.copy(ROOT / name, tmp_path / name)
    post = tmp_path / 'posts/本番/bitwarden-to-1password.md'
    text = post.read_text(encoding='utf-8').replace('published:\n', 'published: 2026-10-31\n')
    post.write_text(text, encoding='utf-8')
    builder.build(tmp_path, publish=True, today=date(2026, 10, 31))
    page = tmp_path / 'articles/bitwarden-to-1password.html'
    before = page.read_bytes()
    assert b'noindex' not in before
    post.write_text(re.sub(r'(?m)^checked:.*$', 'checked: wrong-date', text), encoding='utf-8')
    with pytest.raises(builder.PostError, match=r'bitwarden-to-1password.md の 8 行目'):
        builder.build(tmp_path, today=date(2026, 10, 31))
    assert page.read_bytes() == before


def test_index_embeds_published_list_for_top(tmp_path):
    # TOP の「記事」欄は articles/index.html の #article-index-data を読む（配信は articles/*.html しか運ばない）。
    plain_post(tmp_path).unlink()
    for name in ('sitemap.xml', 'llms.txt'):
        shutil.copy(ROOT / name, tmp_path / name)
    base = PLAIN_POST
    def post(slug, published, checked, title):
        text = base.replace('slug: plain-post', f'slug: {slug}').replace('published:\n', f'published: {published}\n')
        text = re.sub(r'(?m)^checked:.*$', f'checked: {checked}', text)
        text = re.sub(r'(?m)^title:.*$', f'title: {title}', text)
        (tmp_path / f'posts/本番/{slug}.md').write_text(text, encoding='utf-8')
    today = date(2026, 11, 29)
    post('older', '2026-10-31', '2026-11-20', '古い</script>記事')
    post('newer', '2026-11-25', '2026-11-01', '新しい記事')
    post('future', '2026-12-01', '2026-11-28', '未来の記事')
    post('draft', '', '2026-11-28', '下書き')
    data_re = r'<script type="application/json" id="article-index-data">(.*?)</script>'
    for publish in (False, True):
        builder.build(tmp_path, publish=publish, today=today)
        index = (tmp_path / 'articles/index.html').read_text(encoding='utf-8')
        assert len(re.findall(data_re, index)) == 1
        rows = json.loads(re.search(data_re, index).group(1))
        # 下書き・未来の日付は入れない（手元の下書きモードでも）。並びは確認日ではなく公開日の新しい順。
        assert [row['slug'] for row in rows] == ['newer', 'older']
        assert rows[0] == {'slug': 'newer', 'url': '/articles/newer', 'title': '新しい記事', 'description': rows[0]['description'],
                           'eyebrow': 'AI実録', 'published': '2026-11-25', 'checked': '2026-11-01'}
        assert rows[1]['title'] == '古い</script>記事'
        assert '古い</script>' not in index


def test_index_cards_newest_published_first(tmp_path):
    # /articles/ の一覧も TOP と同じ公開日の新しい順（確認日だけ新しい古い記事を上に出さない）。
    plain_post(tmp_path).unlink()
    for name in ('sitemap.xml', 'llms.txt'):
        shutil.copy(ROOT / name, tmp_path / name)
    base = PLAIN_POST
    def post(slug, published, checked):
        text = base.replace('slug: plain-post', f'slug: {slug}').replace('published:\n', f'published: {published}\n')
        (tmp_path / f'posts/本番/{slug}.md').write_text(re.sub(r'(?m)^checked:.*$', f'checked: {checked}', text), encoding='utf-8')
    post('old-but-rechecked', '2026-10-31', '2026-11-28')
    post('newest', '2026-11-25', '2026-11-01')
    post('same-day-b', '2026-11-10', '2026-11-05')
    post('same-day-a', '2026-11-10', '2026-11-05')
    post('wip', '', '2026-11-29')
    order = lambda: re.findall(r'<a class="article-card" href="/articles/([^"]+)">', (tmp_path / 'articles/index.html').read_text(encoding='utf-8'))
    today = date(2026, 11, 29)
    builder.build(tmp_path, today=today)
    # 下書きモード: 公開日が空の下書きは最後。同じ公開日・確認日は slug 順。
    assert order() == ['newest', 'same-day-a', 'same-day-b', 'old-but-rechecked', 'wip']
    builder.build(tmp_path, publish=True, today=today)
    assert order() == ['newest', 'same-day-a', 'same-day-b', 'old-but-rechecked']
    # 一覧ページの更新日は、並びの先頭ではなく一番新しい確認日。
    sitemap = (tmp_path / 'sitemap.xml').read_text(encoding='utf-8')
    assert re.search(r'<loc>https://ai-navigator\.dev/articles/</loc>\s*<lastmod>2026-11-28</lastmod>', sitemap)
    llms = (tmp_path / 'llms.txt').read_text(encoding='utf-8')
    assert llms.index('/articles/newest') < llms.index('/articles/old-but-rechecked')


def test_image_markup():
    assert '<img src="https://example.com/a.jpg" alt="説明">' in builder.markdown('![説明](https://example.com/a.jpg)')


def test_busy_port_is_not_reused():
    with socket.socket() as occupied:
        occupied.bind(('127.0.0.1', 0))
        occupied.listen()
        port = occupied.getsockname()[1]
        server = create_server(port)
        try:
            assert server.server_address[1] > port
        finally:
            server.server_close()


def test_publish_after_sitemap_generation(tmp_path, monkeypatch):
    # parse_news は読み込んだ時に sys.stdout.buffer を包み直す。pytest の出力の取り込み先がそれで閉じられ、
    # 後のテストが「I/O operation on closed file」で全部止まっていたので、読み込む間だけ buffer の無い出力先にする。
    import io
    monkeypatch.setattr(sys, 'stdout', io.StringIO())
    import parse_news
    monkeypatch.undo()
    draft_posts(tmp_path)
    shutil.copy(ROOT / 'llms.txt', tmp_path / 'llms.txt')
    post = tmp_path / 'posts/本番/bitwarden-to-1password.md'
    post.write_text(post.read_text(encoding='utf-8').replace('published:\n', 'published: 2026-10-30\n'), encoding='utf-8')
    monkeypatch.setattr(parse_news, 'SITEMAP_FILE', tmp_path / 'sitemap.xml')
    parse_news.generate_sitemap(editions_path=tmp_path / 'missing.json')
    builder.build(tmp_path, publish=True, today=date(2026, 10, 31))
    sitemap = (tmp_path / 'sitemap.xml').read_text(encoding='utf-8')
    assert '<loc>https://ai-navigator.dev/news</loc>' in sitemap
    assert sitemap.count('<loc>https://ai-navigator.dev/articles/bitwarden-to-1password</loc>') == 1
    assert (tmp_path / 'articles/bitwarden-to-1password.html').exists()


def test_card_image_only_when_post_sets_image(tmp_path):
    post = plain_post(tmp_path)
    meta, body = builder.load_post(post)
    assert 'image' not in meta
    page = builder.render_article(meta, body)
    assert '<meta property="og:image" content="https://ai-navigator.dev/ogp.png">' in page
    assert 'twitter:image' not in page
    post.write_text(post.read_text(encoding='utf-8').replace('slug:', 'image: /assets/card-1.webp\nslug:', 1), encoding='utf-8')
    meta, body = builder.load_post(post)
    page = builder.render_article(meta, body)
    assert '<meta property="og:image" content="https://ai-navigator.dev/assets/card-1.webp">' in page
    assert '<meta name="twitter:image" content="https://ai-navigator.dev/assets/card-1.webp">' in page
    data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page).group(1))
    assert data[0]['image'] == 'https://ai-navigator.dev/assets/card-1.webp'
    post.write_text(post.read_text(encoding='utf-8').replace('image: /assets/card-1.webp', 'image: /assets/card-1.png'), encoding='utf-8')
    with pytest.raises(builder.PostError, match='image は /assets/'):
        builder.load_post(post)


def test_thumbnail_on_page_list_and_top_data_only_with_image(tmp_path):
    # image がある記事だけ、記事ページ（題と日付の下・結論の上）と一覧（リンクの中）にサムネを出し、TOP 用データにも入れる。
    post = plain_post(tmp_path, published='2026-10-31')
    text = post.read_text(encoding='utf-8')
    (tmp_path / 'posts/本番/with-image.md').write_text(text.replace('slug: plain-post', 'slug: with-image').replace('slug:', 'image: /assets/card-1.webp\nslug:', 1), encoding='utf-8')
    builder.build(tmp_path, today=date(2026, 11, 1))
    page = (tmp_path / 'articles/with-image.html').read_text(encoding='utf-8')
    hero = re.search(r'<figure class="article-hero"><img class="article-thumb" src="/assets/card-1.webp" alt="([^"]+)" width="1200" height="630" loading="eager"', page)
    assert hero and page.index('class="article-meta"') < hero.start() < page.index('<aside class="answer">')
    assert '<figure class="article-hero">' not in (tmp_path / 'articles/plain-post.html').read_text(encoding='utf-8')
    index = (tmp_path / 'articles/index.html').read_text(encoding='utf-8')
    assert re.search(r'<a class="article-card with-thumb" href="/articles/with-image"><img class="article-thumb" src="/assets/card-1.webp"[^>]*loading="lazy"', index)
    assert '<a class="article-card" href="/articles/plain-post"><h2>' in index
    rows = json.loads(re.search(r'id="article-index-data">(.*?)</script>', index).group(1))
    assert {row['slug']: row.get('image') for row in rows} == {'with-image': '/assets/card-1.webp', 'plain-post': None}


# --- 原稿の置き場（posts/本番/ と posts/準備中/、2026-12-12） ---

def staged_post(tmp_path, folder, slug, published):
    # PLAIN_POST を posts/<folder>/<slug>.md に置く。folder が '' なら posts/ 直下。
    text = PLAIN_POST.replace('slug: plain-post', f'slug: {slug}')
    if published:
        text = text.replace('published:\n', f'published: {published}\n')
    path = tmp_path / 'posts' / folder / f'{slug}.md'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def build_with_warnings(tmp_path, monkeypatch, **kwargs):
    # sitemap.xml は git で追跡していない生成物なので、最小の物を置く。
    if not (tmp_path / 'sitemap.xml').exists():
        (tmp_path / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n</urlset>\n', encoding='utf-8')
    if not (tmp_path / 'llms.txt').exists():
        shutil.copy(ROOT / 'llms.txt', tmp_path / 'llms.txt')
    warnings = []
    monkeypatch.setattr(builder, 'warn', warnings.append)
    builder.build(tmp_path, **kwargs)
    return warnings


def test_prep_posts_preview_only_and_warn_when_due(tmp_path, monkeypatch):
    today = date(2026, 12, 12)
    staged_post(tmp_path, '本番', 'live', '2026-12-10')
    staged_post(tmp_path, '準備中', 'prep-due', '2026-12-11')
    staged_post(tmp_path, '準備中', 'prep-empty', '')
    # 下書きモード: 準備中も作る（日付が過去でも「下書き」の帯と noindex）。TOP 用データには本番の記事だけ。
    warnings = build_with_warnings(tmp_path, monkeypatch, today=today)
    assert sorted(p.name for p in (tmp_path / 'articles').glob('*.html')) == ['index.html', 'live.html', 'prep-due.html', 'prep-empty.html']
    page = (tmp_path / 'articles/prep-due.html').read_text(encoding='utf-8')
    assert '下書き（公開前）・このページは本番に出ません' in page and '<meta name="robots" content="noindex">' in page
    assert 'noindex' not in (tmp_path / 'articles/live.html').read_text(encoding='utf-8')
    index = (tmp_path / 'articles/index.html').read_text(encoding='utf-8')
    assert index.count('class="draft-badge"') == 2
    rows = json.loads(re.search(r'id="article-index-data">(.*?)</script>', index).group(1))
    assert [row['slug'] for row in rows] == ['live']
    # 関連記事に準備中の原稿を入れない。
    assert '/articles/prep-due' not in (tmp_path / 'articles/live.html').read_text(encoding='utf-8')
    assert len(warnings) == 1 and 'posts/準備中/prep-due.md' in warnings[0] and '本番に出ません' in warnings[0]
    # --publish: 準備中は日付が過去でも出さない。止めずに警告だけ出す。
    warnings = build_with_warnings(tmp_path, monkeypatch, publish=True, today=today)
    assert sorted(p.name for p in (tmp_path / 'articles').glob('*.html')) == ['index.html', 'live.html']
    for name in ('sitemap.xml', 'llms.txt'):
        text = (tmp_path / name).read_text(encoding='utf-8')
        assert 'articles/live' in text and 'articles/prep-' not in text
    assert len(warnings) == 1 and 'prep-due' in warnings[0]


def test_live_post_without_due_date_warns(tmp_path, monkeypatch):
    today = date(2026, 12, 12)
    staged_post(tmp_path, '本番', 'empty-date', '')
    staged_post(tmp_path, '本番', 'future-date', '2026-12-13')
    staged_post(tmp_path, '本番', 'today', '2026-12-12')
    warnings = build_with_warnings(tmp_path, monkeypatch, publish=True, today=today)
    assert sorted(p.name for p in (tmp_path / 'articles').glob('*.html')) == ['index.html', 'today.html']
    assert len(warnings) == 2
    assert any('posts/本番/empty-date.md' in w and 'published が空' in w for w in warnings)
    assert any('posts/本番/future-date.md' in w and '2026-12-13' in w for w in warnings)


def test_duplicate_slug_across_folders_stops(tmp_path, monkeypatch):
    staged_post(tmp_path, '本番', 'same', '2026-12-10')
    prep = staged_post(tmp_path, '準備中', 'other', '')
    prep.write_text(prep.read_text(encoding='utf-8').replace('slug: other', 'slug: same'), encoding='utf-8')
    for publish in (False, True):
        with pytest.raises(builder.PostError, match=r'準備中/other.md の 2 行目: slug「same」が posts/本番/same.md と重複'):
            build_with_warnings(tmp_path, monkeypatch, publish=publish, today=date(2026, 12, 12))


def test_publish_without_live_folder_stops_but_preview_runs(tmp_path, monkeypatch):
    staged_post(tmp_path, '準備中', 'prep', '')
    with pytest.raises(builder.PostError, match='posts/本番/ がありません'):
        build_with_warnings(tmp_path, monkeypatch, publish=True, today=date(2026, 12, 12))
    assert not (tmp_path / 'articles').exists()
    build_with_warnings(tmp_path, monkeypatch, today=date(2026, 12, 12))
    assert (tmp_path / 'articles/prep.html').exists()


def test_missing_prep_folder_is_fine(tmp_path, monkeypatch):
    staged_post(tmp_path, '本番', 'live', '2026-12-10')
    assert build_with_warnings(tmp_path, monkeypatch, publish=True, today=date(2026, 12, 12)) == []
    assert (tmp_path / 'articles/live.html').exists()


def test_posts_root_is_never_published_and_warns(tmp_path, monkeypatch):
    staged_post(tmp_path, '本番', 'live', '2026-12-10')
    staged_post(tmp_path, '', 'misplaced', '2026-12-10')
    (tmp_path / 'posts/_drafts').mkdir()
    (tmp_path / 'posts/_drafts/note.md').write_text('not a post', encoding='utf-8')
    warnings = build_with_warnings(tmp_path, monkeypatch, publish=True, today=date(2026, 12, 12))
    assert sorted(p.name for p in (tmp_path / 'articles').glob('*.html')) == ['index.html', 'live.html']
    assert len(warnings) == 1 and 'posts/misplaced.md は置き場が違います' in warnings[0]


def test_warn_does_not_fail_on_cp932_console(monkeypatch):
    import io
    err = io.TextIOWrapper(io.BytesIO(), encoding='cp932')
    monkeypatch.setattr(sys, 'stderr', err)
    monkeypatch.delenv('GITHUB_ACTIONS', raising=False)
    builder.warn('posts/準備中/x.md は published が 2026-12-11（今日以前）ですが、準備中/ にあるので本番に出ません。')
    err.flush()
    assert '準備中' in err.buffer.getvalue().decode('cp932')


def test_preview_snapshot_names_include_folder(tmp_path, monkeypatch):
    import preview_articles
    staged_post(tmp_path, '本番', 'live', '2026-12-10')
    staged_post(tmp_path, '準備中', 'prep', '')
    monkeypatch.setattr(preview_articles, 'ROOT', tmp_path)
    assert sorted(preview_articles.snapshot()) == ['本番/live.md', '準備中/prep.md']
    (tmp_path / 'posts/準備中/prep.md').rename(tmp_path / 'posts/本番/prep.md')
    assert sorted(preview_articles.snapshot()) == ['本番/live.md', '本番/prep.md']

def test_publish_zero_articles_stops_and_keeps_outputs(tmp_path, monkeypatch):
    # posts/本番/ はあるが、公開日が来た原稿が0本: 成功扱いにせず止める。前の articles/・sitemap.xml・llms.txt は1字も変えない。
    today = date(2026, 12, 12)
    live = staged_post(tmp_path, '本番', 'live', '2026-12-10')
    build_with_warnings(tmp_path, monkeypatch, publish=True, today=today)
    before = {p.name: p.read_bytes() for p in (tmp_path / 'articles').glob('*.html')}
    indexes = {name: (tmp_path / name).read_bytes() for name in ('sitemap.xml', 'llms.txt')}
    assert sorted(before) == ['index.html', 'live.html']
    live.write_text(live.read_text(encoding='utf-8').replace('published: 2026-12-10', 'published: 2026-12-13'), encoding='utf-8')
    staged_post(tmp_path, '本番', 'empty', '')
    staged_post(tmp_path, '準備中', 'prep-due', '2026-12-01')
    with pytest.raises(builder.PostError, match='公開する記事が0本です'):
        build_with_warnings(tmp_path, monkeypatch, publish=True, today=today)
    assert {p.name: p.read_bytes() for p in (tmp_path / 'articles').glob('*.html')} == before
    assert {name: (tmp_path / name).read_bytes() for name in ('sitemap.xml', 'llms.txt')} == indexes
    # 本番/ が空のフォルダだけの時も止まる。下書きモードは止まらない。
    for path in (tmp_path / 'posts/本番').glob('*.md'):
        path.unlink()
    with pytest.raises(builder.PostError, match='公開する記事が0本です'):
        build_with_warnings(tmp_path, monkeypatch, publish=True, today=today)
    build_with_warnings(tmp_path, monkeypatch, today=today)
    assert (tmp_path / 'articles/prep-due.html').exists()
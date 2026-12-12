"""Build local article pages from the small, documented Markdown format."""
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
import argparse
import html
import json
import re
from urllib.parse import urlsplit
import os
import sys

ROOT = Path(__file__).resolve().parent
BASE = 'https://ai-navigator.dev'
JST = timezone(timedelta(hours=9))
# 原稿の置き場（2026-12-12）。本番に出るのは posts/本番/ の中で published が今日以前の原稿だけ。
# posts/準備中/ はまだ出さない原稿。下書きモード（引数なし・記事プレビュー.bat）では両方を作る。
LIVE_DIR = '本番'
PREP_DIR = '準備中'
# 書き手とフォローの入口（2026-12-12）。記事の頭の「書いた人」の箱・本文の後の箱・JSON-LD の sameAs は、すべてここから作る。
# 名前は /about の運営者情報・フッターの「運営: tomomo」と同じハンドル（実名・顔写真は出さない）。
# Threads を外す時は FOLLOW_LINKS の行を消すだけでよい（箱と JSON-LD の両方から消える）。
AUTHOR_NAME = 'tomomo'
AUTHOR_ROLE = 'AI Navigator 運営'
AUTHOR_BIO = 'AIと仕事の道具を自分の仕事で試し、分かったことを書いています。'
FOLLOW_LINKS = [('X', 'https://x.com/AINavigatorJP'), ('Threads', 'https://www.threads.com/@nori12162')]
# 記事ページ（/articles/ 以下）のフッターの説明。about.html のフッター（ニュースの説明）は記事に合わないので、記事の側だけ差し替える。
ARTICLE_FOOTER_DESC = 'AIを仕事で使いこなすための情報マガジン。記事は、運営者が自分の仕事で実際に試した結果をもとに書いています。'


class PostError(ValueError):
    pass


# 警告は止めずに出す。黒い窓（cp932）でも落ちないよう絵文字は使わない。GitHub Actions では注釈にも出す。
def warn(message):
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        print('::warning title=記事の置き場::' + message, flush=True)
    print('警告: ' + message, file=sys.stderr, flush=True)


# 原稿のファイルと置き場を返す。名前が _ で始まるファイルと _drafts/ は読まない。
# posts/ 直下の原稿は置き場が違うので、準備中と同じ扱い（本番に出さない）にして警告する。
def post_paths(root=ROOT):
    posts = Path(root)/'posts'
    found = []
    for stage, folder in ((LIVE_DIR, posts/LIVE_DIR), (PREP_DIR, posts/PREP_DIR), ('', posts)):
        for path in sorted(folder.glob('*.md')):
            if not path.name.startswith('_'):
                found.append((stage, path))
    return found


def load_post(path):
    text = path.read_text(encoding='utf-8-sig')
    lines = text.splitlines()
    def fail(number, message):
        raise PostError(f'{path.name} の {number} 行目: {message}')
    if not lines or lines[0].strip() != '---':
        fail(1, '先頭に --- が必要です。')
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == '---')
    except StopIteration:
        fail(len(lines) or 1, '設定欄の終わりに --- が必要です。')
    meta = {'sources': []}; locations = {}; in_sources = False
    for number, line in enumerate(lines[1:end], 2):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if line.startswith('  - title: '):
            if not in_sources: fail(number, '出典は sources: の下に書いてください。')
            meta['sources'].append({'title': line.split(': ', 1)[1]})
        elif line.startswith('    url:'):
            if not in_sources or not meta['sources']: fail(number, '出典の title の後に url を書いてください。')
            meta['sources'][-1]['url'] = line.split(':', 1)[1].strip()
        elif line and not line.startswith(' '):
            if ':' not in line: fail(number, '項目名の後に : が必要です。')
            key, value = line.split(':', 1)
            if key in locations: fail(number, f'{key} が重複しています。')
            locations[key] = number
            in_sources = key == 'sources'
            if in_sources:
                if value.strip(): fail(number, 'sources: の後は改行してください。')
            else:
                if key not in {'slug','title','description','eyebrow','answer','published','checked','pr','image'}:
                    fail(number, f'知らない項目「{key}」です。')
                meta[key] = value.strip()
        else:
            fail(number, '設定欄の書き方を確認してください。')
    for key in ('slug', 'title', 'description', 'eyebrow', 'answer', 'checked'):
        if not meta.get(key): fail(locations.get(key, 1), f'{key} を入力してください。')
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', meta['slug']) or meta['slug'] == 'index':
        fail(locations['slug'], 'slug は英小文字・数字・ハイフンで指定してください（index は使えません）。')
    for key in ('published', 'checked'):
        if meta.get(key):
            try:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', meta[key]): raise ValueError()
                date.fromisoformat(meta[key])
            except ValueError:
                fail(locations[key], f'{key} は YYYY-MM-DD で入力してください。')
    if meta.get('pr', 'false') not in ('true', 'false'):
        fail(locations['pr'], 'pr は true または false にしてください。')
    if meta.get('image') and not re.fullmatch(r'/assets/[A-Za-z0-9_-]+\.webp', meta['image']):
        fail(locations['image'], 'image は /assets/<名前>.webp で指定してください。')
    return meta, '\n'.join(lines[end+1:]).strip()


# 本番に出ない原稿か。build() は原稿の置き場を meta['_stage'] に入れる。本番/ 以外（準備中/・posts/ 直下）は日付に関係なく出ない。
def is_draft(meta, today=None):
    today = today or datetime.now(JST).date()
    if meta.get('_stage', LIVE_DIR) != LIVE_DIR:
        return True
    return not meta.get('published') or date.fromisoformat(meta['published']) > today


SITE_HOSTS = {'ai-navigator.dev', 'www.ai-navigator.dev'}
# 読み上げ用の言葉。見た目の ↗ は CSS（.ext-link::after）で付ける。
EXT_LABEL = '<span class="vh">（新しいタブで開く）</span>'


# アフィリエイト（ASP）の案件リンクのホスト。ここに入るリンクは rel="sponsored nofollow noopener" で出す（広告のリンクだと検索エンジンに伝えるため。2026-12-12）。
# ホスト名の完全一致で見る（部分一致だと px.a8.net.example.com のような別のホストも通るため）。公式サイトへの普通のリンクは今までどおり rel="noopener"。
AFFILIATE_HOSTS = {
    'px.a8.net',                     # A8.net
    'af.moshimo.com',                # もしもアフィリエイト
    'ck.jp.ap.valuecommerce.com',    # バリューコマース
    'h.accesstrade.net',             # アクセストレード
    't.afi-b.com',                   # afb
    't.felmat.net',                  # felmat
}


# 本文のリンク。サイトの外（ai-navigator.dev 以外）は新しいタブで開き、後ろに ↗ を付ける。サイト内は今までどおり同じタブ。
def link(m):
    host = (urlsplit(html.unescape(m[2])).hostname or '').lower()
    if host in SITE_HOSTS:
        return '<a href="'+m[2]+'">'+m[1]+'</a>'
    rel = 'sponsored nofollow noopener' if host in AFFILIATE_HOSTS else 'noopener'
    return '<a class="ext-link" href="'+m[2]+'" target="_blank" rel="'+rel+'">'+m[1]+EXT_LABEL+'</a>'


def inline(text):
    text = html.escape(text)
    text = re.sub(r'\[([^\]]+)\]\((https?://[^ )]+)\)', link, text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    return re.sub(r'`([^`]+)`', inline_code, text)


# Short code stays on one line; longer code (URLs, long names) may wrap so it never overflows a phone screen.
SHORT_CODE = 24


def inline_code(m):
    long = len(html.unescape(m[1])) > SHORT_CODE
    return ('<code class="long">' if long else '<code>') + m[1] + '</code>'


CODE_LABELS = {'powershell': 'PowerShell', 'bash': 'bash', 'shell': 'ターミナル'}


def code_block(lang, code):
    label = CODE_LABELS.get(lang, lang)
    head = '<span class="code-lang">'+html.escape(label)+'</span>' if label else '<span></span>'
    return ('<div class="code-block"><div class="code-head">'+head+
            '<button type="button" class="copy-btn" aria-label="コードをコピー">コピー</button></div>'
            '<pre><code>'+html.escape('\n'.join(code))+'</code></pre></div>')


def markdown(body, headings=None):
    lines = body.splitlines(); out = []; i = 0; section = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1; continue
        m = re.fullmatch(r'```([\w-]*)', line)
        if m:
            code = []; i += 1
            while i < len(lines) and lines[i].strip() != '```':
                code.append(lines[i].rstrip()); i += 1
            out.append(code_block(m[1].lower(), code)); i += 1; continue
        m = re.fullmatch(r'【画像[:：]\s*(.*?)】', line)
        if m:
            out.append('<figure class="placeholder">画像: ' + html.escape(m[1]) + '</figure>'); i += 1; continue
        m = re.fullmatch(r'!\[([^\]]*)\]\((https?://[^\s)]+|/[^\s)]+)\)', line)
        if m:
            out.append('<figure class="article-image"><img src="'+html.escape(m[2], quote=True)+'" alt="'+html.escape(m[1], quote=True)+'"></figure>'); i += 1; continue
        m = re.match(r'^(#{2,3})\s+(.+)$', line)
        if m:
            n = len(m[1]); title = inline(m[2])
            if n == 2:
                section += 1
                ident = f'sec-{section}'
                if headings is not None:
                    headings.append((ident, re.sub(r'<span class="vh">.*?</span>|</?a\b[^>]*>', '', title)))
                out.append(f'<h2 id="{ident}">{title}</h2>')
            else:
                out.append(f'<h3>{title}</h3>')
            i += 1; continue
        if line.startswith('|') and i + 1 < len(lines) and re.match(r'^\|[\s:|\-]+\|$', lines[i+1].strip()):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append([c.strip() for c in lines[i].strip().strip('|').split('|')]); i += 1
            out.append('<div class="table-wrap"><table><thead><tr>' + ''.join('<th>'+inline(c)+'</th>' for c in rows[0]) + '</tr></thead><tbody>' + ''.join('<tr>'+''.join('<td>'+inline(c)+'</td>' for c in row)+'</tr>' for row in rows[2:]) + '</tbody></table></div>'); continue
        m = re.match(r'^(?:- |\d+\. )', line)
        if m:
            ordered = line[0].isdigit(); tag = 'ol' if ordered else 'ul'; items = []
            pattern = r'^\d+\. ' if ordered else r'^- '
            while i < len(lines) and re.match(pattern, lines[i].strip()):
                items.append('<li>'+inline(re.sub(pattern, '', lines[i].strip()))+'</li>'); i += 1
            out.append(f'<{tag}>'+''.join(items)+f'</{tag}>'); continue
        para = [line]; i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r'^(#{2,3} |-|\d+\. |\||【画像[:：]|```)', lines[i].strip()):
            para.append(lines[i].strip()); i += 1
        out.append('<p>'+inline(' '.join(para))+'</p>')
    return '\n'.join(out)


def faq(body):
    match = re.search(r'^## よくある質問\s*\n(.*?)(?=^## |\Z)', body, re.M | re.S)
    if not match:
        return []
    result = []
    for q, answer in re.findall(r'^### ([^\n]+)\n(.*?)(?=^### |\Z)', match[1], re.M | re.S):
        answer = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', answer.strip())
        result.append({'@type': 'Question', 'name': q.strip(), 'acceptedAnswer': {'@type': 'Answer', 'text': re.sub(r'\*\*|`', '', answer)}})
    return result


CSS = '''
#article-main { max-width:760px; margin:var(--header-h) auto 0; padding:30px 22px 100px; line-height:1.8; overflow-wrap:anywhere; }
#article-main h1 { font-family:"Noto Serif JP",serif; font-size:clamp(27px,5vw,40px); line-height:1.4; margin:12px 0; }
#article-main h2 { font-size:23px; border-bottom:1px solid var(--rule-strong); margin:42px 0 14px; padding-bottom:8px; scroll-margin-top:calc(var(--header-h) + 16px); }
#article-main h3 { font-size:18px; font-weight:700; margin:28px 0 8px; }
#article-main p, #article-main ul, #article-main ol { margin:14px 0; line-height:1.8; }
#article-main ul, #article-main ol { padding-left:1.5em; }
.crumb,.article-meta { color:var(--ink-muted); font-size:12px; }
.eyebrow { color:var(--brand-red); font-weight:700; font-size:12px; margin-top:20px; }
.answer { border-left:3px solid var(--brand-red); background:rgba(255,51,95,.06); padding:16px; margin:24px 0; }
.answer-label { display:block; color:var(--brand-red); font-size:12px; font-weight:700; }
.draft-banner { padding:14px 16px; margin-bottom:24px; border:2px solid var(--brand-red); border-radius:var(--radius-sm); background:var(--paper); color:var(--brand-red); font-weight:700; overflow-wrap:anywhere; }
.draft-badge { display:inline-block; color:var(--brand-red); border:1px solid var(--brand-red); border-radius:var(--radius-sm); padding:1px 7px; font-size:12px; font-weight:700; }
.article-image { margin:22px 0; } .article-image img { display:block; max-width:100%; height:auto; }
.article-body ul > li, .sources ul > li { list-style:disc; }
.article-body ol > li { list-style:decimal; }
.article-toc { border:1px solid var(--rule); border-radius:var(--radius-sm); background:var(--paper); padding:14px 18px; }
.article-toc summary { cursor:pointer; font-weight:700; }
.article-toc summary::before { content:'＋'; margin-right:8px; }
.article-toc[open] summary::before { content:'−'; }
#article-main .article-toc ol { margin:12px 0 0; padding-left:1.6em; }
.article-toc li { list-style:decimal; margin:6px 0; line-height:1.7; }
.article-toc a { color:var(--ink); }
.placeholder { border:1px dashed var(--rule-strong); aspect-ratio:16/9; display:grid; place-items:center; margin:22px 0; padding:16px; text-align:center; color:var(--ink-muted); }
.sources { border-top:1px solid var(--rule); margin-top:40px; padding-top:16px; font-size:13px; }
/* 記事の頭の「書いた人」の箱と、本文の後のフォローの箱（author_box・follow_box）。画像は使わない。 */
.author-box { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px 16px; margin:14px 0 0; padding:10px 14px; border:1px solid var(--rule); border-radius:var(--radius-sm); background:var(--paper); font-size:13px; line-height:1.6; }
.author-text { min-width:0; flex:1 1 260px; }
#article-main .author-box p { margin:0; line-height:1.6; }
.author-label { color:var(--ink-muted); font-size:12px; font-weight:700; margin-right:8px; }
.author-line a { color:var(--ink); font-weight:700; }
.author-role { color:var(--ink-muted); }
.author-bio { color:var(--ink-muted); font-size:12px; }
.author-follow { display:flex; flex-wrap:wrap; gap:8px; }
.follow-chip { display:inline-flex; align-items:center; min-height:32px; padding:2px 12px; border:1px solid var(--rule-strong); border-radius:999px; color:var(--ink); font-size:12px; font-weight:700; text-decoration:none; }
.follow-chip:hover { border-color:var(--brand-red); color:var(--brand-red); }
.follow-box { margin:44px 0 0; padding:18px 20px; border:1px solid var(--rule-strong); border-left:3px solid var(--brand-red); border-radius:var(--radius-sm); background:var(--paper); }
#article-main .follow-box p { margin:0; }
#article-main .follow-title { font-weight:700; font-size:16px; line-height:1.6; }
#article-main .follow-text { margin-top:6px; color:var(--ink-muted); font-size:13px; line-height:1.7; }
#article-main .follow-buttons { display:flex; flex-wrap:wrap; gap:10px; margin-top:14px; }
.follow-btn { display:inline-flex; align-items:center; min-height:40px; padding:6px 18px; border-radius:999px; background:var(--ink); color:#fff; font-size:14px; font-weight:700; text-decoration:none; }
.follow-btn:hover { background:var(--brand-red); color:#fff; }
.follow-chip:focus-visible, .follow-btn:focus-visible { outline:2px solid var(--brand-red); outline-offset:2px; }
.table-wrap { overflow-x:auto; max-width:100%; } table { border-collapse:collapse; font-size:14px; } th,td { border:1px solid var(--rule); padding:8px; }
#article-main code { font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace; font-size:.88em; color:#a3123a; background:#ece4d1; border:1px solid var(--rule); border-radius:4px; padding:.05em .35em; white-space:nowrap; overflow-wrap:normal; -webkit-box-decoration-break:clone; box-decoration-break:clone; }
#article-main code.long { white-space:normal; overflow-wrap:anywhere; }
.code-block { margin:10px 0 22px; border-radius:var(--radius-sm); background:#25231f; color:#f7f3e8; overflow:hidden; max-width:100%; }
.code-head { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:6px 8px 6px 14px; border-bottom:1px solid rgba(247,243,232,.16); font-size:12px; }
.code-lang { color:#cfc7b6; font-weight:700; letter-spacing:.02em; }
.copy-btn { font:inherit; font-size:12px; font-weight:700; color:#f7f3e8; background:transparent; border:1px solid rgba(247,243,232,.4); border-radius:4px; padding:3px 10px; cursor:pointer; min-width:7.5em; }
.copy-btn:hover, .copy-btn:focus-visible { background:rgba(247,243,232,.12); }
.copy-btn.copied { color:#25231f; background:#8fd6a1; border-color:#8fd6a1; }
#article-main .code-block pre { margin:0; padding:12px 14px; overflow-x:auto; white-space:pre; overflow-wrap:normal; line-height:1.6; }
#article-main .code-block code { color:inherit; background:none; border:0; padding:0; font-size:14px; white-space:pre; overflow-wrap:normal; }
.article-card { display:block; padding:22px 0; border-bottom:1px solid var(--rule); color:inherit; } .article-card h2 { margin:0 0 8px!important; border:0!important; } .article-card p { margin:4px 0!important; }
/* 記事のサムネ（頭の設定に image がある記事だけ）。1200×630 の比率を保ち、幅は親に合わせる。 */
.article-thumb { display:block; width:100%; height:auto; aspect-ratio:1200/630; object-fit:cover; border:1px solid var(--rule); border-radius:var(--radius-sm); background:var(--paper); }
.article-hero { margin:20px 0 0; } .article-hero .article-thumb { max-width:100%; }
.article-card.with-thumb { display:grid; grid-template-columns:240px minmax(0,1fr); gap:20px; align-items:start; }
.article-card-body { display:block; min-width:0; }
@media (max-width: 768px) { .article-card.with-thumb { grid-template-columns:minmax(0,1fr); gap:12px; } }
/* 本文の画像を押すと大きく開く（ZOOM_SCRIPT が付ける。script が無ければ今までどおりの画像のまま）。 */
.zoom-trigger { display:block; position:relative; max-width:100%; padding:0; margin:0; border:0; background:none; color:inherit; font:inherit; cursor:zoom-in; }
.zoom-trigger img { display:block; max-width:100%; height:auto; transition:box-shadow .15s ease; }
.zoom-trigger:focus-visible { outline:3px solid var(--brand-red); outline-offset:3px; }
.zoom-hint { position:absolute; right:8px; bottom:8px; display:inline-flex; align-items:center; gap:4px; padding:3px 9px 3px 7px; border-radius:999px; background:rgba(37,35,31,.72); color:#fff; font-size:12px; font-weight:700; line-height:1.4; pointer-events:none; transition:background .15s ease; }
.zoom-hint svg { width:14px; height:14px; flex:none; }
@media (hover:hover) { .zoom-trigger:hover img { box-shadow:0 0 0 2px var(--brand-red), 0 6px 18px rgba(37,35,31,.22); } .zoom-trigger:hover .zoom-hint { background:var(--brand-red); } }
.zoom-dialog { width:100vw; height:100vh; height:100dvh; max-width:none; max-height:none; margin:0; padding:0; border:0; background:transparent; overflow:hidden; }
.zoom-dialog::backdrop { background:rgba(15,14,12,.92); }
.zoom-dialog[open] { display:flex; }
.zoom-stage { box-sizing:border-box; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:10px; width:100%; height:100%; margin:0; padding:max(56px, env(safe-area-inset-top)) max(12px, env(safe-area-inset-right)) max(12px, env(safe-area-inset-bottom)) max(12px, env(safe-area-inset-left)); cursor:zoom-out; }
.zoom-stage img { display:block; flex:0 1 auto; min-height:0; max-width:100%; max-height:100%; width:auto; height:auto; object-fit:contain; }
.zoom-stage figcaption { flex:none; max-width:min(100%, 900px); max-height:22vh; overflow-y:auto; color:#eee8da; font-size:13px; line-height:1.6; text-align:left; }
.zoom-close { position:fixed; top:max(8px, env(safe-area-inset-top)); right:max(8px, env(safe-area-inset-right)); width:44px; height:44px; display:grid; place-items:center; padding:0; border:1px solid rgba(255,255,255,.35); border-radius:50%; background:rgba(37,35,31,.7); color:#fff; font-size:26px; line-height:1; cursor:pointer; }
.zoom-close:hover { background:var(--brand-red); border-color:var(--brand-red); }
.zoom-close:focus-visible { outline:3px solid #fff; outline-offset:2px; }
/* サイトの外へのリンク（link() が付ける）。↗ は見た目だけ。読み上げは .vh の「新しいタブで開く」。 */
.vh { position:absolute!important; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap; border:0; }
.ext-link::after { content:"↗"; content:"↗" / ""; display:inline-block; margin-left:.12em; font-size:.82em; line-height:1; vertical-align:.12em; text-decoration:none; }
/* PC の広い画面だけ、本文（760px・中央のまま）の左に追従する目次、右に関連記事を置く。狭い画面は今までどおり（目次は本文の上）。
   レールは #article-main の外側に絶対配置し、中身を sticky にする。本文の幅・位置は変えない。 */
.toc-rail, .related-rail { display:none; }
@media (min-width: 1280px) {
  #article-main { position:relative; }
  #article-main.has-toc-rail .article-toc { display:none; }
  #article-main.has-toc-rail .toc-rail, .related-rail { display:block; }
  .toc-rail, .related-rail { position:absolute; top:30px; bottom:100px; width:212px; line-height:1.55; }
  .toc-rail { right:calc(100% + 4px); }
  .related-rail { left:calc(100% + 4px); }
}
@media (min-width: 1440px) {
  .toc-rail, .related-rail { width:240px; }
  .toc-rail { right:calc(100% + 16px); }
  .related-rail { left:calc(100% + 16px); }
}
.rail-inner { position:sticky; top:calc(var(--header-h) + 20px); max-height:calc(100vh - var(--header-h) - 40px); overflow-y:auto; overscroll-behavior:contain; scrollbar-width:thin; padding:2px 4px 8px 0; }
#article-main .rail-title { margin:0 0 10px; color:var(--ink-muted); font-size:12px; font-weight:700; letter-spacing:.08em; line-height:1.4; }
#article-main .toc-rail ol, #article-main .related-rail ul { margin:0; padding:0; }
#article-main .toc-rail ol { border-left:1px solid var(--rule); }
#article-main .toc-rail li, #article-main .related-rail li { list-style:none; margin:0; }
.toc-rail a { display:block; margin-left:-1px; padding:6px 8px 6px 12px; border-left:2px solid transparent; color:var(--ink-muted); font-size:13px; line-height:1.55; text-decoration:none; transition:color .15s ease, background .15s ease; }
.toc-rail a:hover { color:var(--ink); background:rgba(37,35,31,.04); }
.toc-rail a.active { color:var(--brand-red); border-left-color:var(--brand-red); background:rgba(255,51,95,.06); font-weight:700; }
.toc-rail a:focus-visible, .related-item:focus-visible { outline:2px solid var(--brand-red); outline-offset:2px; }
#article-main .related-rail li + li { margin-top:16px; padding-top:16px; border-top:1px solid var(--rule); }
.related-item { display:block; color:var(--ink); font-size:13px; font-weight:700; line-height:1.55; text-decoration:none; }
.related-item .article-thumb { margin-bottom:8px; }
.related-item:hover .related-title { color:var(--brand-red); }
/* 縦の短い画面（ノートPC など）では、関連記事3本がサムネ付きだと入りきらないので、題だけにする。 */
@media (max-height: 759px) { .related-item .article-thumb { display:none; } }
'''


# Copies the code text without a trailing newline so a paste does not run the command at once.
COPY_SCRIPT = '''<script>(function(){
function fallback(text){var t=document.createElement("textarea");t.value=text;t.setAttribute("readonly","");t.style.position="fixed";t.style.opacity="0";document.body.appendChild(t);t.select();var ok=false;try{ok=document.execCommand("copy");}catch(e){}document.body.removeChild(t);return ok?Promise.resolve():Promise.reject();}
function show(btn,msg,ok){clearTimeout(btn._t);btn.textContent=msg;btn.classList.toggle("copied",ok);btn._t=setTimeout(function(){btn.textContent="コピー";btn.classList.remove("copied");},1600);}
document.querySelectorAll(".code-block .copy-btn").forEach(function(btn){btn.setAttribute("aria-live","polite");btn.addEventListener("click",function(){
var text=btn.closest(".code-block").querySelector("code").textContent.replace(/\\n+$/,"");
var p=(navigator.clipboard&&window.isSecureContext)?navigator.clipboard.writeText(text).catch(function(){return fallback(text);}):fallback(text);
p.then(function(){show(btn,"コピーしました",true);},function(){show(btn,"コピーできません",false);});});});
})();</script>'''


# 本文の画像（figure.article-image）を押すと、暗い背景の上に原寸まで大きく開く。動く webp は同じ src の <img> なので開いたまま動く。
# 閉じ方: 背景・画像・× ボタン・Esc。<dialog> の showModal でフォーカスを閉じ込め、閉じたら元のボタンへ戻す。開いている間は後ろをスクロールさせない。
ZOOM_SCRIPT = '''<script>(function(){
var imgs=document.querySelectorAll(".article-body figure.article-image > img");
if(!imgs.length||typeof HTMLDialogElement!=="function")return;
var icon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21M10.5 7.5v6M7.5 10.5h6"/></svg>';
var dlg=document.createElement("dialog");dlg.className="zoom-dialog";dlg.setAttribute("aria-label","画像の拡大表示");
dlg.innerHTML='<button type="button" class="zoom-close" aria-label="閉じる">×</button><figure class="zoom-stage"><img alt=""><figcaption></figcaption></figure>';
document.body.appendChild(dlg);
var big=dlg.querySelector("img"),cap=dlg.querySelector("figcaption"),closeBtn=dlg.querySelector(".zoom-close"),opener=null,saved=null;
function lock(){if(saved)return;var w=window.innerWidth-document.documentElement.clientWidth;saved=[document.documentElement.style.overflow,document.body.style.overflow,document.body.style.paddingRight];document.documentElement.style.overflow="hidden";document.body.style.overflow="hidden";if(w>0)document.body.style.paddingRight=w+"px";}
function unlock(){if(!saved)return;document.documentElement.style.overflow=saved[0];document.body.style.overflow=saved[1];document.body.style.paddingRight=saved[2];saved=null;}
function open(img,btn){opener=btn;big.src=img.currentSrc||img.src;big.alt=img.alt;cap.textContent=img.alt;cap.hidden=!img.alt;lock();dlg.showModal();closeBtn.focus();}
dlg.addEventListener("click",function(){dlg.close();});
dlg.addEventListener("close",function(){if(dlg.open)return;unlock();big.removeAttribute("src");if(opener)opener.focus();opener=null;});
imgs.forEach(function(img){
var btn=document.createElement("button");btn.type="button";btn.className="zoom-trigger";btn.setAttribute("aria-haspopup","dialog");
btn.setAttribute("aria-label","画像を拡大して見る"+(img.alt?"："+img.alt:""));
img.parentNode.insertBefore(btn,img);btn.appendChild(img);
var hint=document.createElement("span");hint.className="zoom-hint";hint.setAttribute("aria-hidden","true");hint.innerHTML=icon+"拡大";btn.appendChild(hint);
btn.addEventListener("click",function(){open(img,btn);});});
})();</script>'''


# 左の目次（.toc-rail）で、今読んでいる見出しを光らせる（目次の項目は TOC_RAIL_SETUP が上の目次から写したもの）。
# 光らせ方: ヘッダーの下から少し下りた線を越えた最後の ## が「今」。
# ページの一番下まで来たら、画面に入っている一番下の見出しを光らせる（最後の短い節が線まで上がらないため）。
# 目次を押した時は、押した見出しを光らせたまま、次にホイール・タッチ・キーで動かすか、その見出しが画面の外に出るまで保つ。目次が画面より長い時は、光る行が目次の中で見える位置まで目次だけをスクロールする。
# 左の目次の中身は、上の目次（article-toc）の項目をその場で写して作る（HTML に同じリンクを2回書かない）。
# 本文より前で動くので、広い画面でも上の目次が一瞬出てから消えることはない。script が動かない時は上の目次が今までどおり出る
# （#article-main.has-toc-rail の時だけ上の目次を隠し、左の目次を出す）。
TOC_RAIL_SETUP = ('<script>(function(){var nav=document.currentScript.previousElementSibling,src=document.querySelector(".article-toc ol");'
                  'if(!src)return;nav.querySelector(".rail-inner").appendChild(src.cloneNode(true));nav.parentNode.classList.add("has-toc-rail");})();</script>')


SIDE_SCRIPT = '''<script>(function(){
var nav=document.querySelector(".toc-rail");if(!nav)return;
var box=nav.querySelector(".rail-inner"),links=[].slice.call(nav.querySelectorAll('a[href^="#"]'));if(!links.length)return;
var heads=links.map(function(a){return document.getElementById(a.getAttribute("href").slice(1));});
var cur=-2,pinned=-1,queued=false;
function line(){var h=parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--header-h"))||58;return h+Math.min(140,window.innerHeight*0.3);}
function mark(i){if(i===cur)return;cur=i;
links.forEach(function(a,j){if(j===i){a.classList.add("active");a.setAttribute("aria-current","location");}else{a.classList.remove("active");a.removeAttribute("aria-current");}});
if(box.scrollHeight<=box.clientHeight)return;if(i<0){box.scrollTop=0;return;}
var a=links[i],t=a.offsetTop,b=t+a.offsetHeight;
if(t<box.scrollTop+40)box.scrollTop=t-40;else if(b>box.scrollTop+box.clientHeight-16)box.scrollTop=b-box.clientHeight+16;}
function update(){queued=false;if(!nav.offsetWidth)return;
if(pinned>=0){var r=heads[pinned]?heads[pinned].getBoundingClientRect():null;if(r&&r.top>=0&&r.top<window.innerHeight){mark(pinned);return;}pinned=-1;}
var y=line(),i=-1,k;for(k=0;k<heads.length;k++){if(heads[k]&&heads[k].getBoundingClientRect().top<=y)i=k;else break;}
var doc=document.documentElement;
if(i<heads.length-1&&window.innerHeight+window.pageYOffset>=doc.scrollHeight-4){for(k=heads.length-1;k>i;k--){if(heads[k]&&heads[k].getBoundingClientRect().top<window.innerHeight){i=k;break;}}}
mark(i);}
function queue(){if(!queued){queued=true;requestAnimationFrame(update);}}
links.forEach(function(a,i){a.addEventListener("click",function(){pinned=i;cur=-2;mark(i);});});
["wheel","touchstart","keydown"].forEach(function(t){window.addEventListener(t,function(){pinned=-1;},{passive:true});});
window.addEventListener("scroll",queue,{passive:true});window.addEventListener("resize",queue);queue();
})();</script>'''


# 右の関連記事。①この記事の本文がリンクしている記事（出てくる順）②この記事にリンクしている記事（新しい順）③残りを新しい順、で limit 本。
# 下書き（published が空・未来日）は入れない（手元の下書きモードでも、本番と同じ並びに見えるように）。--publish の時は posts に下書きがそもそも無い。
ARTICLE_LINK = re.compile(r'https://(?:www\.)?ai-navigator\.dev/articles/([a-z0-9]+(?:-[a-z0-9]+)*)')


def related_posts(meta, body, posts, today, limit=3):
    ordered = newest_first(posts)
    pool = {m['slug']: m for m, _ in ordered if m['slug'] != meta['slug'] and not is_draft(m, today)}
    picked = []
    def add(slug):
        if slug in pool and slug not in picked and len(picked) < limit:
            picked.append(slug)
    for slug in ARTICLE_LINK.findall(body):
        add(slug)
    for m, other in ordered:
        if meta['slug'] in ARTICLE_LINK.findall(other):
            add(m['slug'])
    for slug in pool:
        add(slug)
    return [pool[slug] for slug in picked]


def shell(title, description, url, content, structured=None, is_article=False, draft=False, image=None):
    about = (ROOT/'about.html').read_text(encoding='utf-8')
    scripts = about[about.index('  <!-- 旧ドメイン'):about.index('  <title>')]
    fonts = about[about.index('  <link rel="preconnect"'):about.index('  <link rel="stylesheet"')]
    noscript = about[about.index('  <!-- Google Tag Manager (noscript)'):about.index('  <!-- ヘッダー:')]
    header = about[about.index('  <header id="header">'):about.index('  <main id="about-main">')]
    header = header.replace('class="tab-btn active"', 'class="tab-btn"').replace('class="bnav-item active"', 'class="bnav-item"')
    header = header.replace('class="tab-btn" href="/articles/"', 'class="tab-btn active" href="/articles/"').replace('class="bnav-item" href="/articles/"', 'class="bnav-item active" href="/articles/"')
    # フッター（プライバシーポリシー・運営者情報へのリンク）も about.html から切り出して、静的ページとそろえる。
    footer_end = about.index('  </footer>') + len('  </footer>')
    footer = about[about.index('  <footer id="site-footer">'):footer_end]
    e = lambda s: html.escape(str(s), quote=True)
    # 記事の下に「生成AIが要約・分類」「毎日自動更新」と出ると、実際に試して書いた記事が AI 任せに読めるので、記事の側だけ言い方を変える。
    # 差し替えが空振りすると元の説明が残るので、tests/test_build_articles.py が記事のフッターを見ている。
    footer = re.sub(r'<p class="footer-desc">.*?</p>', lambda m: '<p class="footer-desc">'+e(ARTICLE_FOOTER_DESC)+'</p>', footer, count=1, flags=re.S)
    footer = footer.replace(' / 毎日自動更新 / ', ' / ', 1)
    # 記事に image があればそのカード画像、無ければサイト共通の ogp.png。twitter:image は記事の画像がある時だけ足す。
    og_image = BASE + image if image else BASE + '/ogp.png'
    twitter_image = f'<meta name="twitter:image" content="{e(og_image)}">' if image else ''
    ld = '' if structured is None else '<script type="application/ld+json">'+json.dumps(structured, ensure_ascii=False).replace('<', '\\u003c')+'</script>'
    return f'''<!DOCTYPE html><html lang="ja"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">{scripts}
<title>{e(title)} | AI Navigator</title><meta name="description" content="{e(description)}">{'<meta name="robots" content="noindex">' if draft else ''}<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(description)}"><meta property="og:type" content="{'article' if is_article else 'website'}"><meta property="og:url" content="{e(url)}"><meta property="og:image" content="{e(og_image)}"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}"><meta name="twitter:description" content="{e(description)}">{twitter_image}{fonts}<link rel="stylesheet" href="/style.css"><link rel="canonical" href="{e(url)}">{ld}<style>{CSS}</style></head><body>{noscript}{header}<main id="article-main">{content}</main>
{footer}
</body></html>'''


# フォローのリンク（X・Threads）。サイトの外なので本文のリンクと同じく新しいタブで開き、読み上げに「新しいタブで開く」を足す。
def follow_links(cls, label):
    return ''.join('<a class="'+cls+'" href="'+html.escape(url, quote=True)+'" target="_blank" rel="noopener">'+label(name)+EXT_LABEL+'</a>'
                   for name, url in FOLLOW_LINKS)


# 記事の頭（確認日の下）に置く「書いた人」の箱。名前は /about の運営者情報へつなぐ。
def author_box():
    e = html.escape
    return ('<aside class="author-box" aria-label="この記事を書いた人"><div class="author-text">'
            '<p class="author-line"><span class="author-label">書いた人</span><a href="/about#operator">'+e(AUTHOR_NAME)+'</a><span class="author-role">（'+e(AUTHOR_ROLE)+'）</span></p>'
            '<p class="author-bio">'+e(AUTHOR_BIO)+'</p></div>'
            '<p class="author-follow">'+follow_links('follow-chip', lambda name: e(name))+'</p></aside>')


# 本文の後に置くフォローの箱。読み終えた人が、その場でフォローできるように（X から来た人が多いのに、フォローする場所が無かった）。
def follow_box():
    e = html.escape
    names = 'と'.join(name for name, _ in FOLLOW_LINKS)
    return ('<aside class="follow-box" aria-label="フォローのご案内"><p class="follow-title">朝刊や新しい記事は、'+e(names)+'でお知らせしています</p>'
            '<p class="follow-text">この記事は、'+e(AUTHOR_ROLE)+'の'+e(AUTHOR_NAME)+'が書きました。フォローすると、次の記事を見逃しません。</p>'
            '<p class="follow-buttons">'+follow_links('follow-btn', lambda name: e(name)+'でフォロー')+'</p></aside>')


def render_article(meta, body, draft=False, related=None):
    e = html.escape; url = BASE+'/articles/'+meta['slug']
    # 書き手は Person（/about の運営者 tomomo）。X・Threads はサイトのアカウントなので、運営元の Organization の sameAs に置く。
    org = {'@type':'Organization','@id':BASE+'/#organization','name':'AI Navigator','url':BASE+'/','sameAs':[u for _, u in FOLLOW_LINKS]}
    author = {'@type':'Person','name':AUTHOR_NAME,'url':BASE+'/about#operator','worksFor':{'@id':BASE+'/#organization'}}
    article = {'@context':'https://schema.org','@type':'Article','headline':meta['title'],'description':meta['description'],'dateModified':meta['checked'],'author':author,'publisher':org,'mainEntityOfPage':url}
    if meta.get('published'): article['datePublished'] = meta['published']
    if meta.get('image'): article['image'] = BASE + meta['image']
    breadcrumb = {'@context':'https://schema.org','@type':'BreadcrumbList','itemListElement':[{'@type':'ListItem','position':i,'name':name,'item':link} for i,(name,link) in enumerate([('TOP',BASE+'/'),('記事',BASE+'/articles/'),(meta['title'],url)],1)]}
    structured = [article, {'@context':'https://schema.org','@type':'FAQPage','mainEntity':faq(body)}, breadcrumb]
    sources = ''.join('<li><a target="_blank" rel="noopener noreferrer" href="'+e(s.get('url',''),quote=True)+'">'+e(s['title'])+'</a></li>' if s.get('url') else '<li>'+e(s['title'])+'</li>' for s in meta['sources'])
    published = '公開 '+e(meta['published']) if meta.get('published') else '公開前'
    hero = ('<figure class="article-hero">'+thumb_img(meta, 'eager')+'</figure>') if meta.get('image') else ''
    headings = []
    body_html = markdown(body, headings)
    items = ''.join(f'<li><a href="#{ident}">{title}</a></li>' for ident, title in headings)
    toc = ('<details class="article-toc" open><summary>目次</summary><ol>'+items+'</ol></details>'
           '<script>(function(){const toc=document.currentScript.previousElementSibling;'
           'const mobile=window.matchMedia("(max-width: 768px)");'
           'function update(){toc.open=!mobile.matches;} update();'
           'if(mobile.addEventListener) mobile.addEventListener("change",update);'
           'else if(mobile.addListener) mobile.addListener(update);})();</script>') if headings else ''
    # 広い画面だけ出す左右のレール（CSS の .toc-rail / .related-rail）。狭い画面では上の目次（article-toc）がそのまま出る。
    toc_rail = ('<nav class="toc-rail" aria-label="目次"><div class="rail-inner"><p class="rail-title">目次</p></div></nav>'+TOC_RAIL_SETUP) if headings else ''
    related_rail = ('<aside class="related-rail" aria-label="関連記事"><div class="rail-inner"><p class="rail-title">関連記事</p><ul>'+
                    ''.join('<li><a class="related-item" href="/articles/'+e(m['slug'], quote=True)+'">'+
                            ('<img class="article-thumb" src="'+e(m['image'], quote=True)+'" alt="" width="1200" height="630" loading="lazy" decoding="async">' if m.get('image') else '')+
                            '<span class="related-title">'+e(m['title'])+'</span></a></li>' for m in related)+
                    '</ul></div></aside>') if related else ''
    content = f'''<nav class="crumb"><a href="/">TOP</a> › <a href="/articles/">記事</a> › {e(meta['title'])}</nav><div class="eyebrow">{'【PR】 ' if meta.get('pr') == 'true' else ''}{e(meta['eyebrow'])}</div><h1>{e(meta['title'])}</h1><div class="article-meta">確認日 {e(meta['checked'])} ・ {published} ・ AI Navigator</div>{author_box()}{hero}<aside class="answer"><span class="answer-label">先に結論</span>{e(meta['answer'])}</aside>{toc}{toc_rail}<article class="article-body">{body_html}</article>{follow_box()}<section class="sources"><h2>出典</h2><ul>{sources}</ul></section>{related_rail}'''
    if toc_rail:
        content += SIDE_SCRIPT
    if 'class="code-block"' in body_html:
        content += COPY_SCRIPT
    if 'class="article-image"' in body_html:
        content += ZOOM_SCRIPT
    if draft:
        content = '<div class="draft-banner">下書き（公開前）・このページは本番に出ません</div>' + content
    return shell(meta['title'],meta['description'],url,content,structured,True,draft,meta.get('image'))


# サムネの <img>。width・height は原寸（1200×630）を入れて、読み込み中に下の文字がずれないようにする。
def thumb_img(meta, loading):
    return ('<img class="article-thumb" src="'+html.escape(meta['image'], quote=True)+'" alt="'+html.escape(meta['title'], quote=True)+
            '" width="1200" height="630" loading="'+loading+'" decoding="async">')


# 記事一覧（/articles/）の1件。image がある記事だけ、題の横（スマホは上）にサムネを置く。カード全体が記事へのリンク。
def article_card(m, today):
    body = (('<span class="draft-badge">下書き</span>' if is_draft(m, today) else '')+'<h2>'+html.escape(m['title'])+'</h2><p>'+
            html.escape(m['description'])+'</p><span class="article-meta">確認日 '+html.escape(m['checked'])+'</span>')
    if not m.get('image'):
        return '<a class="article-card" href="/articles/'+html.escape(m['slug'])+'">'+body+'</a>'
    return ('<a class="article-card with-thumb" href="/articles/'+html.escape(m['slug'])+'">'+thumb_img(m, 'lazy')+
            '<div class="article-card-body">'+body+'</div></a>')


def build(root=ROOT, publish=False, today=None):
    root = Path(root)
    today = today or datetime.now(JST).date()
    if publish and not (root/'posts'/LIVE_DIR).is_dir():
        # 0本で成功させて本番から記事を消さないため、止める（配信は前回の記事ページを使う）。
        raise PostError(f'posts/{LIVE_DIR}/ がありません。公開する原稿は posts/{LIVE_DIR}/ に置きます。')
    posts = []
    slugs = {}
    for stage, path in post_paths(root):
        name = path.relative_to(root/'posts').as_posix()
        meta, body = load_post(path)
        meta['_stage'] = stage
        if meta['slug'] in slugs:
            number = next((i for i, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1) if line.startswith('slug:')), 1)
            raise PostError(f'{name} の {number} 行目: slug「{meta["slug"]}」が posts/{slugs[meta["slug"]]} と重複しています。')
        slugs[meta['slug']] = name
        due = bool(meta.get('published')) and date.fromisoformat(meta['published']) <= today
        if stage == LIVE_DIR and not meta.get('published'):
            warn(f'posts/{name} は published が空なので、本番に出ません。')
        elif stage == LIVE_DIR and not due:
            warn(f'posts/{name} は published が {meta["published"]}（今日より先）なので、その日の配信まで本番に出ません。')
        elif stage == PREP_DIR and due:
            warn(f'posts/{name} は published が {meta["published"]}（今日以前）ですが、{PREP_DIR}/ にあるので本番に出ません。出すなら posts/{LIVE_DIR}/ へ移します。')
        elif not stage:
            warn(f'posts/{name} は置き場が違います。本番に出ません。posts/{LIVE_DIR}/ か posts/{PREP_DIR}/ へ移します。')
        if not publish or not is_draft(meta, today):
            posts.append((meta, body))
    if publish and not posts:
        # 公開する記事が0本なら、成功扱いにしない。articles/ の掃除と sitemap.xml・llms.txt の書き換えの前に止める
        # （止まれば配信は前回の本番の記事ページと記事の索引を一組で戻す）。
        raise PostError(f'公開する記事が0本です。posts/{LIVE_DIR}/ に published が今日以前の原稿がありません。')
    posts = newest_first(posts)
    # Parse and render every article before touching any existing HTML.
    pages = {m['slug']+'.html': render_article(m, body, is_draft(m, today), related_posts(m, body, posts, today)) for m,body in posts}
    cards = ''.join(article_card(m, today) for m,_ in posts)
    pages['index.html'] = shell('AIと仕事の道具ガイド','実際に仕事で使って分かった、AIと仕事の道具の使い方・困った時の直し方',BASE+'/articles/','<nav class="crumb"><a href="/">TOP</a> › 記事</nav><h1>AIと仕事の道具ガイド</h1>'+cards+article_index_data(posts, today))
    if publish:
        site_text, llms_text = publish_indexes(root, posts)
    output = root/'articles'; output.mkdir(exist_ok=True)
    for filename, content in pages.items():
        (output/filename).write_text(content,encoding='utf-8')
    if publish:
        for old in output.glob('*.html'):
            if old.name not in pages:
                old.unlink()
        (root/'sitemap.xml').write_text(site_text,encoding='utf-8')
        (root/'llms.txt').write_text(llms_text,encoding='utf-8')
    return posts


# 記事一覧（/articles/）と TOP の「記事」欄で同じ並びにする: 公開日の新しい順、
# 同じ日は確認日の新しい順、それも同じなら slug 順。公開日が空の下書きは最後。
def newest_first(posts):
    posts = sorted(posts, key=lambda item: item[0]['slug'])
    return sorted(posts, key=lambda item: (item[0].get('published') or '', item[0]['checked']), reverse=True)


# TOP の「記事」欄（app.js）がこの一覧を articles/index.html から読む。
# 配信は articles/*.html しか本番に運ばないので、別ファイルにせずここに埋める。
# 下書きは入れない（手元の下書きモードでも TOP に出さない）。
def article_index_data(posts, today):
    items = [m for m, _ in newest_first(posts) if not is_draft(m, today)]
    data = [{'slug': m['slug'], 'url': '/articles/'+m['slug'], 'title': m['title'], 'description': m['description'],
             'eyebrow': m['eyebrow'], 'published': m['published'], 'checked': m['checked'],
             **({'image': m['image']} if m.get('image') else {})} for m in items]
    return ('<script type="application/json" id="article-index-data">'
            + json.dumps(data, ensure_ascii=False).replace('<', '\\u003c') + '</script>')


def publish_indexes(root, posts):
    site = root/'sitemap.xml'; xml = site.read_text(encoding='utf-8')
    xml = re.sub(r'\s*<url>\s*<loc>https://ai-navigator\.dev/articles/[^<]*</loc>\s*<lastmod>[^<]*</lastmod>\s*</url>', '', xml)
    if posts:
        # 一覧の更新日は、並びの先頭ではなく一番新しい確認日（並びは公開日順のため）。
        entries = [(BASE+'/articles/',max(m['checked'] for m,_ in posts))]+[(BASE+'/articles/'+m['slug'],m['checked']) for m,_ in posts]
        xml = xml.replace('</urlset>', ''.join('\n  <url>\n    <loc>'+html.escape(u)+'</loc>\n    <lastmod>'+d+'</lastmod>\n  </url>' for u,d in entries)+'\n</urlset>')
    llms = root/'llms.txt'; text = llms.read_text(encoding='utf-8')
    text = re.sub(r'^- \[.*?\]\(https://ai-navigator\.dev/articles/[^)]*\):.*\n?', '', text, flags=re.M)
    lines = ''.join('- ['+m['title']+']('+BASE+'/articles/'+m['slug']+'): '+m['description']+'\n' for m,_ in posts)
    if '## 更新頻度' not in text:
        raise ValueError('llms.txt に「## 更新頻度」がありません。')
    text = text.replace('## 更新頻度', lines+'## 更新頻度', 1)
    return xml, text


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='記事を生成します。')
    parser.add_argument('--publish', action='store_true', help='公開済みの記事だけを生成')
    args = parser.parse_args()
    try:
        build(publish=args.publish)
    except (PostError, ValueError, OSError) as exc:
        parser.exit(1, f'記事を作れません: {exc}\n')

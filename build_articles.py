"""Build local article pages from the small, documented Markdown format."""
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
import argparse
import html
import json
import re

ROOT = Path(__file__).resolve().parent
BASE = 'https://ai-navigator.dev'
JST = timezone(timedelta(hours=9))


class PostError(ValueError):
    pass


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


def is_draft(meta, today=None):
    today = today or datetime.now(JST).date()
    return not meta.get('published') or date.fromisoformat(meta['published']) > today


def inline(text):
    text = html.escape(text)
    text = re.sub(r'\[([^\]]+)\]\((https?://[^ )]+)\)', r'<a href="\2">\1</a>', text)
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
                    headings.append((ident, re.sub(r'</?a\b[^>]*>', '', title)))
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
    # 記事に image があればそのカード画像、無ければサイト共通の ogp.png。twitter:image は記事の画像がある時だけ足す。
    og_image = BASE + image if image else BASE + '/ogp.png'
    twitter_image = f'<meta name="twitter:image" content="{e(og_image)}">' if image else ''
    ld = '' if structured is None else '<script type="application/ld+json">'+json.dumps(structured, ensure_ascii=False).replace('<', '\\u003c')+'</script>'
    return f'''<!DOCTYPE html><html lang="ja"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">{scripts}
<title>{e(title)} | AI Navigator</title><meta name="description" content="{e(description)}">{'<meta name="robots" content="noindex">' if draft else ''}<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(description)}"><meta property="og:type" content="{'article' if is_article else 'website'}"><meta property="og:url" content="{e(url)}"><meta property="og:image" content="{e(og_image)}"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}"><meta name="twitter:description" content="{e(description)}">{twitter_image}{fonts}<link rel="stylesheet" href="/style.css"><link rel="canonical" href="{e(url)}">{ld}<style>{CSS}</style></head><body>{noscript}{header}<main id="article-main">{content}</main>
{footer}
</body></html>'''


def render_article(meta, body, draft=False):
    e = html.escape; url = BASE+'/articles/'+meta['slug']; org = {'@type':'Organization','name':'AI Navigator'}
    article = {'@context':'https://schema.org','@type':'Article','headline':meta['title'],'description':meta['description'],'dateModified':meta['checked'],'author':org,'publisher':org,'mainEntityOfPage':url}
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
    content = f'''<nav class="crumb"><a href="/">TOP</a> › <a href="/articles/">記事</a> › {e(meta['title'])}</nav><div class="eyebrow">{'【PR】 ' if meta.get('pr') == 'true' else ''}{e(meta['eyebrow'])}</div><h1>{e(meta['title'])}</h1><div class="article-meta">確認日 {e(meta['checked'])} ・ {published} ・ AI Navigator</div>{hero}<aside class="answer"><span class="answer-label">先に結論</span>{e(meta['answer'])}</aside>{toc}<article class="article-body">{body_html}</article><section class="sources"><h2>出典</h2><ul>{sources}</ul></section>'''
    if 'class="code-block"' in body_html:
        content += COPY_SCRIPT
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
    posts = []
    slugs = set()
    for path in sorted((root/'posts').glob('*.md')):
        if path.name.startswith('_'):
            continue
        meta, body = load_post(path)
        if meta['slug'] in slugs:
            number = next((i for i, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1) if line.startswith('slug:')), 1)
            raise PostError(f'{path.name} の {number} 行目: slug「{meta["slug"]}」が他の記事と重複しています。')
        slugs.add(meta['slug'])
        if not publish or not is_draft(meta, today):
            posts.append((meta, body))
    posts = newest_first(posts)
    # Parse and render every article before touching any existing HTML.
    pages = {m['slug']+'.html': render_article(m, body, is_draft(m, today)) for m,body in posts}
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

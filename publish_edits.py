"""友也が直した記事を本番に出す（本番に反映.bat の中身）。

出すのは posts/本番/*.md の変更・追加と、本番の記事が実際に使う assets/*.webp の変更・追加だけ。
ほかのファイル（README・posts/準備中/・使われていない画像など）は「出さない物」として見せるだけで、add も削除もしない。

流れ:
  1 準備の確認 → 2 出す物を集める → 3 中身の確認（候補の commit を作り、本番と同じ --publish で記事を作る）
  → 4 y/N → 5 GitHub に送る（確認した候補の commit をそのまま送る） → 6 配信を手で動かす
  → 7 本番の記事ページが、3 で作った HTML と同じか確かめる。
確認した物と送る物を同じにするため、1 で確かめた GitHub の main の SHA を親に固定し、3 の時点のファイルの中身（blob）
を控えて、一時の index で「固定した親＋控えた blob だけ」の commit を作る。後で手元に commit ができても親を採り直さない。
本物の index・手元のファイルには触らない（送った後、手元の HEAD と出したファイルの index の行が確認の時から
変わっていなければ、手元の main をその commit に進め、出したファイルの index の行だけをそろえる）。
23:50〜6:00 と、今日の朝刊が本番に無い時は配信を動かさない（送った後なら次の自動配信に任せて終わる）。
push した後に失敗しても、勝手に元に戻さない（何が起きたかと、次にすることを出す）。

隠しの引数: --dry-run（3 の確認と朝刊の時間の確認まで。送信・配信をしない）、--repo <フォルダ>（試す時に別のフォルダを対象にする）。
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
import argparse
import hashlib
import html
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
JST = timezone(timedelta(hours=9))
SITE = 'https://ai-navigator.dev'
SITE_HOSTS = {'ai-navigator.dev', 'www.ai-navigator.dev'}
VAULT_REPO = 'suzutomo-organization/my-vault'
NAV_REPO = 'suzutomo1984/ai-navigator'
WORKFLOW = 'personal-pick.yml'
COLLECT_WORKFLOW = 'auto-news.yml'
LIVE_POST = re.compile(r'^posts/本番/([^/]+)\.md$')
ASSET_FILE = re.compile(r'^assets/([^/]+\.webp)$')
PREP_PREFIX = 'posts/準備中/'
# GitHub の実行の状態のうち「まだ終わっていない」もの。同じ concurrency の待ちは新しい実行に置き換えられるので、
# これが1つでもある間は配信を動かさない。
ACTIVE = {'queued', 'in_progress', 'waiting', 'pending', 'requested'}
ASK_HELP = 'ナビ育て係に、この窓の文をそのまま貼って頼んでください。'
LINE = '-' * 60
# 本番の HTML に Cloudflare が足す計測用の1行（Web Analytics）。手元で作った HTML には無いので、比べる前にこれだけ外す。
# 2026-12-12 に、本番の記事ページ10枚がこの1行を除いて手元の --publish の出力と一字ずつ同じことを確かめた。
BEACON = re.compile(r'<script\b[^>]*\bsrc="https://static\.cloudflareinsights\.com/beacon\.min\.js[^"]*"[^>]*>\s*</script>\s*')
SITEMAP_STUB = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n</urlset>\n'

# 待つ長さ（秒）。配信は 2〜4 分で終わる（2026-12-11 の実行）。
POLL = 20
WAIT_IDLE = 60 * 60
WAIT_RUN_APPEAR = 3 * 60
WAIT_RUN = 40 * 60
WAIT_CLOUDFLARE = 6 * 60
WAIT_PAGE = 6 * 60
# 動かした実行を探す時の、PC と GitHub の時計のずれの見込み。
CLOCK_SKEW = timedelta(minutes=2)


class Defer(Exception):
    """push は済んだが、今は配信を動かさない（次の自動配信に任せる）。"""


class Stop(Exception):
    """ここで止める。help=True なら、ナビ育て係に頼む一文を添える。"""

    def __init__(self, message, help=True):
        super().__init__(message)
        self.help = help


# ---------- 外とのやり取り（テストで差し替える） ----------

def now():
    """今の時刻（日本時間）。PC の地域の設定に頼らず、UTC から UTC+9 にする。"""
    return datetime.now(timezone.utc).astimezone(JST)


def sleep(seconds):
    time.sleep(seconds)


def ask(prompt):
    return input(prompt)


def run(cmd, cwd=None, env=None, text=True):
    if text:
        return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True)


def gh(*args):
    return run(['gh', *args])


# Cloudflare は Python-urllib の名乗りを 403 で弾く（README ⑤）。ブラウザに近い名乗りにする。
def fetch(url):
    request = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) ai-navigator-publish-edits',
        'Cache-Control': 'no-cache',
    })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read(), response.headers.get('Content-Type', '')
    except urllib.error.HTTPError as exc:
        return exc.code, b'', ''
    except (urllib.error.URLError, OSError):
        return 0, b'', ''


# ---------- 日付（配信のワークフローと同じ決め方） ----------

def jst_day(moment):
    """news_delivery.py の jst_date と同じ: 日本時間の日付。手で動かした配信は、これでその日の朝刊を決める。"""
    return moment.astimezone(JST).date().isoformat()


def jst_hour(moment):
    return moment.astimezone(JST).hour


# ---------- 表示 ----------

def say(text=''):
    print(text, flush=True)


def head(number, title):
    say()
    say(f'[{number}] {title}')


def show_list(items, limit=12, indent='    '):
    for item in items[:limit]:
        say(indent + item)
    if len(items) > limit:
        say(indent + f'ほか {len(items) - limit} 件')


# ---------- git ----------

def git(root, *args, check=True, env=None, text=True):
    result = run(['git', '-C', str(root), '-c', 'core.quotepath=false', *args], env=env, text=text)
    if check and result.returncode != 0:
        err = result.stderr if text else result.stderr.decode('utf-8', 'replace')
        raise Stop(f'git {" ".join(args)} が失敗しました:\n{err.strip()}')
    return result


def parse_status(raw):
    """git status --porcelain=v1 -z の出力を [(XY, パス, 元のパス or None)] にする。"""
    fields = raw.split('\0')
    entries = []
    i = 0
    while i < len(fields):
        field = fields[i]
        i += 1
        if len(field) < 4:
            continue
        xy, path = field[:2], field[3:]
        orig = None
        if xy[0] in 'RC' and i < len(fields):
            orig = fields[i]
            i += 1
        entries.append((xy, path, orig))
    return entries


UNMERGED = {'DD', 'AU', 'UD', 'UA', 'DU', 'AA', 'UU'}


def select(entries):
    """git status の結果を、記事の原稿・画像の候補・出さない物に分ける。

    画像は、ここでは候補にするだけ。出すかどうかは 3 で、本番と同じ作り方で作った記事の HTML が
    実際に使っているかで決める（pick_images）。
    戻り値: dict(posts=[(パス, 'new'|'changed')], images=[(パス, 種類)], hold=[(パス, 理由)], removed_live=[パス], unmerged=[パス])
    """
    posts, images, hold, removed_live, unmerged = [], [], [], [], []

    def removed(path):
        hold.append((path, '消した・名前を変えたファイル（このボタンでは出しません）'))
        if LIVE_POST.match(path):
            removed_live.append(path)

    for xy, path, orig in entries:
        if xy in UNMERGED or 'U' in xy:
            unmerged.append(path)
            hold.append((path, '取り込みの途中（ぶつかっている）'))
            continue
        if orig is not None and xy[0] == 'R':
            removed(orig)
        if 'D' in xy:
            removed(path)
            continue
        kind = 'new' if xy == '??' or 'A' in xy or xy[0] in 'RC' else 'changed'
        post = LIVE_POST.match(path)
        if post and not post[1].startswith('_'):
            posts.append((path, kind))
        elif post:
            hold.append((path, '名前が _ で始まるので記事ではないファイル'))
        elif ASSET_FILE.match(path):
            images.append((path, kind))
        elif path.startswith(PREP_PREFIX):
            hold.append((path, 'まだ出さない原稿（posts/準備中/）'))
        else:
            hold.append((path, '記事・画像ではないファイル'))
    return {'posts': posts, 'images': images, 'hold': hold, 'removed_live': removed_live, 'unmerged': unmerged}


# 記事の HTML の属性（src・href・content）にある、このサイトの /assets/ の参照。本文の文字やコメントは属性ではないので拾わない。
ATTR = re.compile(r'\b(?:src|href|content)\s*=\s*"([^"]*)"')
COMMENT = re.compile(r'<!--.*?-->', re.S)


def site_assets(page):
    """HTML が使っている、このサイトの /assets/ のファイル名（assets/ からの相対・日本語もそのまま）。外の URL は数えない。"""
    names = set()
    for value in ATTR.findall(COMMENT.sub('', page)):
        url = urlsplit(html.unescape(value))
        if url.scheme and url.scheme not in ('http', 'https'):
            continue
        if url.netloc and (url.hostname or '').lower() not in SITE_HOSTS:
            continue
        path = unquote(url.path)
        if path.startswith('/assets/') and len(path) > len('/assets/'):
            names.add(path[len('/assets/'):])
    return names


def pick_images(images, used):
    """画像の候補のうち、本番の記事が使っている物だけを出す。戻り値: (出す, 出さない)"""
    chosen, unused = [], []
    for path, kind in images:
        (chosen if path[len('assets/'):] in used else unused).append((path, kind))
    return chosen, unused


def normalize_page(raw):
    """本番と手元の HTML を比べる形にそろえる: 改行（手元の Windows は CRLF）と、Cloudflare の計測の1行。"""
    return BEACON.sub('', raw.replace('\r\n', '\n'))


def first_difference(expected, actual):
    a, b = expected.splitlines(), actual.splitlines()
    for number, (x, y) in enumerate(zip(a, b), 1):
        if x != y:
            return f'{number} 行目（手元: {x.strip()[:60]} / 本番: {y.strip()[:60]}）'
    return f'行の数（手元 {len(a)} 行 / 本番 {len(b)} 行）'


# ---------- 候補の commit を作る・本番と同じ作り方で記事を作る ----------

def make_commit(root, base, files, message):
    """控えた HEAD（base）に、控えた blob（files: {パス: (mode, blob)}）だけを重ねた commit を作る。

    一時の index（GIT_INDEX_FILE）で作るので、本物の index と手元のファイルには触らない。
    """
    with tempfile.TemporaryDirectory(prefix='publish-index-') as folder:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / 'index'))
        git(root, 'read-tree', base, env=env)
        for path, (mode, blob) in sorted(files.items()):
            git(root, 'update-index', '--add', '--cacheinfo', mode, blob, path, env=env)
        tree = git(root, 'write-tree', env=env).stdout.strip()
    return git(root, 'commit-tree', tree, '-p', base, '-m', message).stdout.strip()


def export_commit(root, sha, dest):
    """commit の中身を dest に書き出す（clone と同じ中身。手元のフォルダ・未追跡のファイルは入らない）。"""
    data = git(root, 'archive', '--format=tar', sha, text=False).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(dest, filter='data')


def build_publish(root, sha, dest):
    """候補の commit を dest に書き出し、配信と同じ build_articles.py --publish で記事を作る。

    sitemap.xml は配信では parse_news.py が先に作る生成物（git で追跡しない）ので、空の物を置く。記事の HTML には効かない。
    """
    export_commit(root, sha, dest)
    (Path(dest) / 'sitemap.xml').write_text(SITEMAP_STUB, encoding='utf-8')
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    result = run([sys.executable, 'build_articles.py', '--publish'], cwd=str(dest), env=env)
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        raise Stop('本番と同じ作り方（build_articles.py --publish）で記事を作れませんでした:\n    ' + output.replace('\n', '\n    '))
    pages = {}
    for page in sorted((Path(dest) / 'articles').glob('*.html')):
        pages[page.stem] = normalize_page(page.read_bytes().decode('utf-8'))
    warnings = [line[len('警告: '):] for line in output.splitlines() if line.startswith('警告: ')]
    return pages, warnings


def load_builder(folder):
    """書き出したフォルダの build_articles.py を読み込む（このファイルのある場所のものではなく）。"""
    spec = importlib.util.spec_from_file_location('target_build_articles', Path(folder) / 'build_articles.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------- 各段 ----------

def step_ready(root, dry_run, state):
    head(1, '準備の確認')
    if git(root, 'rev-parse', '--is-inside-work-tree', check=False).returncode != 0:
        raise Stop(f'{root} は git のフォルダではありません。')
    branch = git(root, 'branch', '--show-current').stdout.strip()
    if branch != 'main':
        raise Stop(f'今のブランチが main ではありません（今: {branch or "ブランチなし"}）。')
    say('    ブランチ: main')
    if git(root, 'fetch', '--quiet', 'origin', check=False).returncode != 0:
        raise Stop('GitHub から最新を取れませんでした。ネットにつながっているかを見てから、もう一度押してください。')
    counts = git(root, 'rev-list', '--left-right', '--count', 'HEAD...origin/main').stdout.split()
    ahead, behind = int(counts[0]), int(counts[1])
    if ahead:
        raise Stop(f'手元に、まだ GitHub に送っていない記録（commit）が {ahead} 個あります。'
                   'このまま送ると、記事以外の物まで本番の main に出てしまうので止めます。')
    if git(root, 'diff', '--cached', '--quiet', check=False).returncode != 0:
        staged = git(root, 'diff', '--cached', '--name-only').stdout.split('\n')
        raise Stop('すでに「git add」された物があります。混ざらないように止めます:\n    ' + '\n    '.join(s for s in staged if s))
    if behind and dry_run:
        say(f'    GitHub の main が {behind} 件進んでいます（試しなので取り込みません。確認は GitHub の main の上で作ります）')
    elif behind:
        fast_forward(root, behind)
        say(f'    GitHub の main の新しい変更を {behind} 件取り込みました')
    else:
        say('    GitHub の main と同じです')
    # 候補の commit の親は、ここで確かめた GitHub の main に固定する。この後で手元に commit ができても、
    # 親を手元の HEAD に採り直さない（確かめていない commit を本番の main に混ぜないため）。
    state['base'] = git(root, 'rev-parse', 'origin/main').stdout.strip()
    # gh auth status の出力にはアカウント名とトークンの伏せ字が出るので、窓には出さない。
    if gh('auth', 'status').returncode != 0:
        raise Stop('gh（GitHub のコマンド）にログインしていません。')
    result = gh('api', f'repos/{VAULT_REPO}')
    try:
        can_push = json.loads(result.stdout).get('permissions', {}).get('push') is True
    except ValueError:
        can_push = False
    if result.returncode != 0 or not can_push:
        raise Stop(f'gh で配信（{VAULT_REPO}）を動かす権限が確かめられません。')
    state['me'] = gh_json('api', 'user').get('login')
    if not state['me']:
        raise Stop('gh のログインユーザーが分かりません。')
    say('    gh: ログイン済み・配信を動かせます')


def tree_entries(root, rev, paths):
    """rev の中の paths の {パス: (mode, blob)}。無いパスは入らない。"""
    entries = {}
    if not paths:
        return entries
    for record in git(root, 'ls-tree', '-z', rev, '--', *paths).stdout.split('\0'):
        if record:
            meta, path = record.split('\t', 1)
            mode, _, blob = meta.split()
            entries[path] = (mode, blob)
    return entries


def index_entries(root, paths):
    """本物の index の中の paths の {パス: (mode, blob, stage)}。"""
    entries = {}
    if not paths:
        return entries
    for record in git(root, 'ls-files', '-s', '-z', '--', *paths).stdout.split('\0'):
        if record:
            meta, path = record.split('\t', 1)
            mode, blob, stage = meta.split()
            entries[path] = (mode, blob, stage)
    return entries


def fast_forward(root, behind):
    """手元の main を origin/main まで進める（git pull --ff-only と同じ。1 で fetch 済み）。

    前に 本番に反映.bat で出したファイルが手元に「変更」「新しいファイル」のまま残っていて（送った後に手元の main を
    進めなかった回）、その中身が origin/main と同じなら、git は「上書きされる」として断る。だからその行だけ、
    index を origin/main の中身にそろえてから進める（1 で add 済みの物が無いことは確かめてある）。
    取り込めなかった時は、そろえた index の行を元に戻す。
    """
    target = git(root, 'rev-parse', 'origin/main').stdout.strip()
    incoming = [p for p in git(root, 'diff', '--name-only', '-z', 'HEAD', target).stdout.split('\0') if p]
    dirty = {p for p in git(root, 'diff', '--name-only', '-z').stdout.split('\0') if p}
    dirty |= {p for p in git(root, 'ls-files', '--others', '--exclude-standard', '-z').stdout.split('\0') if p}
    wanted = tree_entries(root, target, [p for p in incoming if p in dirty])
    same = {p: e for p, e in wanted.items() if git(root, 'hash-object', '--', p, check=False).stdout.strip() == e[1]}
    before = tree_entries(root, 'HEAD', list(same))
    for path, (mode, blob) in sorted(same.items()):
        git(root, 'update-index', '--add', '--cacheinfo', mode, blob, path)
    result = git(root, 'merge', '--ff-only', '--quiet', target, check=False)
    if result.returncode == 0:
        return
    for path in sorted(same):
        if path in before:
            git(root, 'update-index', '--cacheinfo', before[path][0], before[path][1], path, check=False)
        else:
            git(root, 'update-index', '--force-remove', '--', path, check=False)
    raise Stop(f'GitHub の main が {behind} 件進んでいますが、手元に取り込めませんでした:\n{(result.stderr or result.stdout).strip()}')


def step_collect(root):
    head(2, '出す物を集める')
    raw = git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all').stdout
    chosen = select(parse_status(raw))
    prep = sorted(p.relative_to(root).as_posix() for p in (Path(root) / 'posts' / '準備中').glob('*.md'))
    if chosen['posts']:
        say('  出す記事の原稿:')
        show_list([f'{path}（{"新しい" if kind == "new" else "変更"}）' for path, kind in chosen['posts']], limit=50)
    if chosen['images']:
        say('  画像の候補（本番の記事が使っている物だけを出します。3 で決めます）:')
        show_list([f'{path}（{"新しい" if kind == "new" else "変更"}）' for path, kind in chosen['images']], limit=50)
    say('  出さない物（触りません）:')
    reasons = {}
    for path, reason in chosen['hold']:
        reasons.setdefault(reason, []).append(path)
    prep_reason = 'まだ出さない原稿（posts/準備中/）'
    for path in prep:
        if path not in reasons.get(prep_reason, []):
            reasons.setdefault(prep_reason, []).append(path)
    if not reasons:
        say('    なし')
    for reason, paths in reasons.items():
        say(f'    {reason}:')
        show_list(paths, limit=8, indent='      ')
    if chosen['unmerged']:
        raise Stop('取り込みの途中でぶつかっているファイルがあります。')
    if chosen['removed_live']:
        raise Stop('本番の原稿を消した・名前を変えた・準備中へ戻した変更があります（'
                   + '、'.join(chosen['removed_live']) + '）。このボタンでは出せません。')
    return chosen


def snapshot(root, base, paths):
    """今のファイルの中身を blob として控える（git add と同じ変換）。戻り値: {パス: (mode, blob)}"""
    files = {}
    for path in paths:
        blob = git(root, 'hash-object', '-w', '--', path).stdout.strip()
        listed = git(root, 'ls-tree', '-z', base, '--', path).stdout
        mode = listed.split(' ', 1)[0] if listed else '100644'
        files[path] = (mode, blob)
    return files


def commit_message(posts, images):
    slugs = [p['slug'] for p in posts]
    shown = '、'.join(slugs[:3]) + (f' ほか{len(slugs) - 3}本' if len(slugs) > 3 else '')
    if any(p['kind'] == 'new' for p in posts):
        return f'feat: 記事の公開・手直し（{shown}）'
    if posts and all(p['kind'] == 'image' for p in posts):
        return f'fix: 記事の画像の差し替え（{shown}）'
    if not posts:
        return 'fix: 記事の画像の差し替え（' + '、'.join(Path(a).name for a, _ in images[:3]) + '）'
    return f'fix: 記事の手直し（{shown}）'


def step_check(root, chosen, state):
    """候補の commit を作り、本番と同じ作り方で記事を作って確かめる。戻り値は送る物の一式（plan）。"""
    head(3, '中身の確認')
    base = state['base']  # 1 で確かめた GitHub の main。手元の HEAD は見ない。
    work = Path(state['tmp'])
    files = snapshot(root, base, [p for p, _ in chosen['posts']] + [p for p, _ in chosen['images']])
    post_files = {p: files[p] for p, _ in chosen['posts']}
    # まず原稿だけを重ねた commit で記事を作り、記事が実際に使っている画像を調べる。
    first = make_commit(root, base, post_files, 'publish_edits: 候補（原稿だけ）')
    pages, _ = build_publish(root, first, work / 'first')
    used = set()
    for page in pages.values():
        used |= site_assets(page)
    images, unused = pick_images(chosen['images'], used)
    if unused:
        say('  出さない画像（本番の記事が使っていない）:')
        show_list([p for p, _ in unused], limit=12)
    sent = dict(post_files, **{p: files[p] for p, _ in images})
    if not sent:
        return None
    # 送った後に手元の main を進めてよいかを決めるため、確認の時の HEAD と、出すファイルの index の行を控える。
    state['head_at_check'] = git(root, 'rev-parse', 'HEAD').stdout.strip()
    state['index_at_check'] = index_entries(root, sorted(sent))
    # 送る commit（原稿＋使われている画像）で、もう一度、本番と同じ作り方で記事を作る。7 ではこの HTML と本番を比べる。
    builder = load_builder(work / 'first')
    today = now().astimezone(JST).date()
    posts, problems = [], []
    for path, kind in chosen['posts']:
        meta, _ = builder.load_post(work / 'first' / path)
        meta['_stage'] = builder.LIVE_DIR
        if builder.is_draft(meta, today):
            problems.append(f'{path}: published が {meta.get("published") or "空"} なので、本番に出ません（今日以前の日付にします）')
        if kind == 'changed':
            old = git(root, 'show', f'{base}:{path}', check=False).stdout
            m = re.search(r'^slug:(.*)$', old, re.M)
            if m and m[1].strip() != meta['slug']:
                problems.append(f'{path}: slug（URL の末尾）が {m[1].strip()} から {meta["slug"]} に変わっています')
        posts.append({'path': path, 'kind': kind, 'slug': meta['slug'], 'title': meta['title']})
    if problems:
        raise Stop('このままでは出せません:\n    ' + '\n    '.join(problems))
    message = commit_message(posts, images)
    candidate = make_commit(root, base, sent, message)
    pages, warnings = build_publish(root, candidate, work / 'candidate')
    tree = set(git(root, 'ls-tree', '-r', '-z', '--name-only', candidate, '--', 'assets').stdout.split('\0'))
    for post in posts:
        page = pages.get(post['slug'])
        if page is None:
            problems.append(f'{post["path"]}: 本番と同じ作り方で作ると、記事ページができません')
            continue
        for name in sorted(site_assets(page)):
            if not name.endswith('.webp'):
                problems.append(f'{post["path"]}: /assets/{name} は .webp ではないので本番に出ません')
            elif f'assets/{name}' not in tree:
                problems.append(f'{post["path"]}: 使っている画像 assets/{name} がありません（送る物にも入っていません）')
    paths = set(sent)
    for warning in warnings:
        if any(path in warning for path in paths):
            problems.append(warning)
    if problems:
        raise Stop('このままでは出せません:\n    ' + '\n    '.join(problems))
    # 画像を差し替えると、その画像を使う記事（と記事一覧）も変わる。確かめるページに入れる。
    names = {p[len('assets/'):] for p, _ in images}
    slugs = {p['slug'] for p in posts}
    for slug, page in sorted(pages.items()):
        if slug != 'index' and slug not in slugs and names & site_assets(page):
            posts.append({'path': None, 'kind': 'image', 'slug': slug, 'title': page_title(page)})
            slugs.add(slug)
    check_pages = {slug: pages[slug] for slug in sorted(slugs) + ['index']}
    show_plan(root, base, candidate, posts, images, warnings, paths)
    return {'base': base, 'candidate': candidate, 'message': message, 'files': sent, 'posts': posts,
            'images': images, 'pages': check_pages}


def page_title(page):
    m = re.search(r'<title>(.*?)</title>', page, re.S)
    title = html.unescape(m[1]).strip() if m else ''
    return title[:-len(' | AI Navigator')] if title.endswith(' | AI Navigator') else title


def show_plan(root, base, candidate, posts, images, warnings, paths):
    numstat = {}
    for line in git(root, 'diff', '--numstat', base, candidate).stdout.splitlines():
        parts = line.split('\t')
        if len(parts) == 3:
            numstat[parts[2]] = (parts[0], parts[1])
    say('  出す記事:')
    for post in posts:
        say(f'    「{post["title"]}」')
        say(f'      {SITE}/articles/{post["slug"]}')
        if post['kind'] == 'new':
            plus = numstat.get(post['path'], ('?', '?'))[0]
            say(f'      新しい記事（{plus} 行）。初めて本番に出ます')
        elif post['kind'] == 'image':
            say('      この記事が使う画像を差し替えます')
        else:
            plus, minus = numstat.get(post['path'], ('?', '?'))
            say(f'      変わった行: +{plus} -{minus}')
    if images:
        say('  出す画像:')
        for path, kind in images:
            size = len(git(root, 'cat-file', 'blob', f'{candidate}:{path}', text=False).stdout)
            say(f'    {path}（{"新しい" if kind == "new" else "差し替え"}・{size:,} バイト）')
    say('  git diff --stat（送る物の全部）:')
    stat = git(root, 'diff', '--stat', base, candidate).stdout.rstrip()
    say('    ' + stat.replace('\n', '\n    '))
    others = [w for w in warnings if not any(path in w for path in paths)]
    if others:
        say('  参考（今回出す物には関係しない警告）:')
        show_list(others, limit=10)


def check_delivery_time(pushed=False):
    """手で動かす配信が朝刊を作ってしまう時間なら、動かさない。

    personal-pick.yml は、手で動かした時の日付を日本時間で決め（news_delivery.py の now_jst・jst_date）、
    その日の朝刊（daily/<日付>-am.html）が gh-pages に無いと朝刊も作る。朝刊を止める入力は無い
    （generate_morning=false でも作る）。0時〜5時台はその日のニュースがまだ無いので「朝刊候補が0件」で失敗し
    Slack に知らせが出る（2026-12-12 00:39）。作れた時も、手で動かした回は朝刊の SNS 投稿をしないうえ、
    後の自動配信は「朝刊はもうある」として作らないので、その日の朝刊の投稿が抜ける。
    だから 23:50〜6:00（0時をまたぐ前に余裕を持たせる）と、今日の朝刊が本番に無い時は動かさない。
    送る前（pushed=False）なら何も送らずに止める（Stop）。送った後なら配信を次の自動配信に任せる（Defer）。
    """
    moment = now().astimezone(JST)
    if moment.hour < 6 or (moment.hour, moment.minute) >= (23, 50):
        reason = (f'今は {moment:%H:%M}（日本時間）です。23:50〜6:00 は配信を動かしません'
                  '（0時を過ぎてから手で動かすと、朝刊が作れずに失敗の知らせが出るため）。')
        if pushed:
            raise Defer(reason)
        raise Stop(reason + '\n朝刊の配信（5:00）が終わってから（6時以降に）押してください。まだ何も送っていません。', help=False)
    day = jst_day(moment)
    result = gh('api', f'repos/{NAV_REPO}/contents/daily/{day}-am.html?ref=gh-pages', '--silent')
    if result.returncode == 0:
        return
    if 'HTTP 404' in (result.stderr + result.stdout):
        reason = f'今日（{day}）の朝刊がまだ本番にありません。今配信を動かすと、朝刊づくりも一緒に走ってしまいます。'
        later = '\n昼を過ぎても朝刊が出ていなければ、ナビ育て係に、この窓の文をそのまま貼って知らせてください。'
        if pushed:
            raise Defer(reason + later)
        raise Stop(reason + '\n朝刊の配信（5:00）が終わってから押してください。まだ何も送っていません。' + later, help=False)
    raise Stop('本番に今日の朝刊があるかを確かめられませんでした:\n' + (result.stderr or result.stdout).strip())


def confirm():
    head(4, '確認')
    answer = unicodedata.normalize('NFKC', ask('本番に出しますか? (y/N): ') or '').strip().lower()
    return answer in ('y', 'yes')


def remote_main(root):
    """GitHub の main の今の SHA。分からなければ None。"""
    result = git(root, 'ls-remote', 'origin', 'refs/heads/main', check=False)
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return result.stdout.split()[0]


def step_push(root, plan, state):
    head(5, 'GitHub に送る')
    changed = [p for p, (_, blob) in plan['files'].items()
               if git(root, 'hash-object', '--', p, check=False).stdout.strip() != blob]
    if changed:
        say('    確認した後に書き換わったファイルがあります。送るのは確認した時点の中身です（書き換えた分は、次に押した時に出ます）:')
        show_list(changed, indent='      ')
    candidate = plan['candidate']
    state['commit'] = candidate
    say(f'    送る記録: {candidate[:7]} {plan["message"]}')
    result = git(root, 'push', '--quiet', 'origin', f'{candidate}:refs/heads/main', check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        remote = remote_main(root)
        if remote is None:
            state['stage'] = 'push_unknown'
            raise Stop(f'GitHub に送れたかどうか分かりません（送る途中で失敗し、GitHub の main も読めませんでした）:\n{detail}')
        # 届いた直後に、ほかの人が上に重ねて push していることもある。候補が GitHub の main の祖先なら届いている。
        # 取り直し（fetch）や祖先の判定ができなければ、届いたかは分からない。
        landed = remote == candidate
        if not landed and remote != plan['base']:
            if git(root, 'fetch', '--quiet', 'origin', check=False).returncode != 0:
                state['stage'] = 'push_unknown'
                raise Stop(f'GitHub に送れたかどうか分かりません（送る途中で失敗し、その後 GitHub の main が進んでいますが、取り直せませんでした）:\n{detail}')
            ancestor = git(root, 'merge-base', '--is-ancestor', candidate, remote, check=False).returncode
            if ancestor not in (0, 1):
                state['stage'] = 'push_unknown'
                raise Stop(f'GitHub に送れたかどうか分かりません（送る途中で失敗し、その後 GitHub の main が進んでいますが、届いたかを判定できませんでした）:\n{detail}')
            landed = ancestor == 0
        if not landed:
            if remote != plan['base']:
                raise Stop('確かめている間に、GitHub の main がほかの変更で進みました。送らずに止めます。\n'
                           'もう一度 本番に反映.bat を押してください（新しい main を取り込んで、確認からやり直します）。', help=False)
            raise Stop(f'GitHub に送れませんでした:\n{detail}')
        say('    送る途中で失敗と出ましたが、GitHub の main には届いていました')
    state['stage'] = 'pushed'
    if remote_main(root) not in (candidate, None):
        say('    （GitHub の main は、この後さらにほかの変更で進んでいます）')
    say('    GitHub の main に届きました')
    try:
        follow_local(root, plan, state)
    except Stop as exc:
        # 手元を合わせられなくても、本番に出すことには関係しないので、配信へ進む。
        say('    手元の main を送った記録に合わせられませんでした（本番に出すことには関係しません）:')
        say('      ' + str(exc).replace('\n', '\n      '))
        say('    手元を GitHub に合わせるのは、ナビ育て係に頼んでください。')
        state['local_note'] = '手元の main は送った記録に合わせられませんでした。手元をそろえるのはナビ育て係に頼んでください。'


def follow_local(root, plan, state):
    """手元の main を送った commit に進める。確認の時から HEAD と、出したファイルの index の行がどちらも変わっていない時だけ。

    進める時も、index は出したファイルの行だけを送った中身にそろえる（ほかの行・手元のファイルには触らない）。
    変わっていたら手元には何もしない（誰かが stage した内容を上書きしないため）。
    """
    paths = sorted(plan['files'])
    base_entries = {p: (mode, blob, '0') for p, (mode, blob) in tree_entries(root, plan['base'], paths).items()}
    head_now = git(root, 'rev-parse', 'HEAD').stdout.strip()
    branch = git(root, 'branch', '--show-current').stdout.strip()
    index_now = index_entries(root, paths)
    if branch != 'main' or head_now != plan['base'] or state.get('head_at_check') != plan['base']:
        state['local_note'] = ('手元の main には触っていません（確認の後で、手元に別の記録（commit）ができていたため）。'
                               '手元をそろえるのはナビ育て係に頼んでください（その記録が GitHub に無いうちは、次に押しても止まります）。')
    elif index_now != state.get('index_at_check') or index_now != base_entries:
        state['local_note'] = ('手元の main と index には触っていません（確認の後で、出したファイルが git add されていたため）。'
                               '手元の main は、その add を取り消してから次に 本番に反映.bat を押した時の git pull でそろいます。')
    else:
        git(root, 'update-ref', '-m', 'publish_edits: 本番に反映', 'refs/heads/main', plan['candidate'], plan['base'])
        for path, (mode, blob) in sorted(plan['files'].items()):
            git(root, 'update-index', '--add', '--cacheinfo', mode, blob, path)
        git(root, 'fetch', '--quiet', 'origin', check=False)
        say('    手元の main も、送った記録に合わせました')
        return
    git(root, 'fetch', '--quiet', 'origin', check=False)
    say('    ' + state['local_note'])


def gh_json(*args):
    result = gh(*args)
    if result.returncode != 0:
        raise Stop(f'gh {" ".join(args[:3])} が失敗しました:\n{(result.stderr or result.stdout).strip()}')
    try:
        return json.loads(result.stdout)
    except ValueError:
        raise Stop(f'gh {" ".join(args[:3])} の返事を読めませんでした。')


def runs(workflow):
    data = gh_json('api', f'repos/{VAULT_REPO}/actions/workflows/{workflow}/runs?per_page=30')
    return data.get('workflow_runs', [])


def run_actor(run):
    return ((run.get('triggering_actor') or run.get('actor') or {}).get('login'))


def parse_time(text):
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


def pages_head():
    data = gh_json('api', f'repos/{NAV_REPO}/commits/gh-pages')
    return data['sha'], data['commit']['author']['date']


def wait_idle():
    """personal-pick と auto-news の実行が、queued・in_progress・waiting などに1つも無くなるまで待つ。"""
    waited = 0
    while True:
        busy = [r for wf in (COLLECT_WORKFLOW, WORKFLOW) for r in runs(wf) if r.get('status') in ACTIVE]
        if not busy:
            return
        if waited >= WAIT_IDLE:
            raise Stop('自動の配信が1時間たっても終わりません。')
        if waited == 0:
            say('    自動の配信が動いています（または待っています）。終わるまで待ちます。'
                '今動かすと、待っている自動の配信を押しのけてしまうためです')
        sleep(POLL)
        waited += POLL


def find_my_run(before, since, me):
    """動かした実行を探す: 前に無かった・workflow_dispatch・自分が動かした・動かした時刻より後に作られた物。"""
    waited = 0
    while True:
        found = [r for r in runs(WORKFLOW)
                 if r['id'] not in before and r.get('event') == 'workflow_dispatch'
                 and run_actor(r) == me and parse_time(r['created_at']) >= since - CLOCK_SKEW]
        if len(found) > 1:
            raise Stop('動かした配信の候補が2つ以上あり、どれが自分の物か決められません:\n    '
                       + '\n    '.join(r.get('html_url', str(r['id'])) for r in found))
        if found:
            return found[0]
        if waited >= WAIT_RUN_APPEAR:
            raise Stop('動かした配信が GitHub の一覧に出てきません。')
        sleep(5)
        waited += 5


RUN_URL = re.compile(r'https://github\.com/' + re.escape(VAULT_REPO) + r'/actions/runs/(\d+)')


def dispatched_run(output, me):
    """gh workflow run が返した実行（gh 2.99 は、出力を読む時は作った実行の URL を1行出す。GitHub が返さない時は出ない）。"""
    m = RUN_URL.search(output or '')
    if not m:
        return None
    info = gh_json('api', f'repos/{VAULT_REPO}/actions/runs/{m[1]}')
    if info.get('event') != 'workflow_dispatch' or run_actor(info) != me:
        raise Stop(f'gh が返した実行（{m[0]}）が、自分が手で動かした物に見えません。')
    return info


def step_deliver(state):
    head(6, '配信を動かす')
    while True:
        wait_idle()
        # 待った後は時刻も朝刊も変わっているかもしれないので、動かす直前に確かめる。
        # 動かさない時は、送った記事を次の自動配信に任せる（Defer）。
        check_delivery_time(pushed=True)
        personal = runs(WORKFLOW)
        if not any(r.get('status') in ACTIVE for r in personal + runs(COLLECT_WORKFLOW)):
            break
    before = {r['id'] for r in personal}
    old_sha, _ = pages_head()
    since = now()
    result = gh('workflow', 'run', WORKFLOW, '--repo', VAULT_REPO, '--ref', 'master')
    if result.returncode != 0:
        raise Stop('配信を動かせませんでした:\n' + (result.stderr or result.stdout).strip())
    state['stage'] = 'delivering'
    say('    配信（パーソナルピック）を動かしました。2〜4分かかります')
    mine = dispatched_run(result.stdout, state['me']) or find_my_run(before, since, state['me'])
    state['run'] = mine.get('html_url')
    say(f'    実行: {state["run"]}')
    waited = 0
    while True:
        info = gh_json('api', f'repos/{VAULT_REPO}/actions/runs/{mine["id"]}')
        if info.get('status') == 'completed':
            break
        if waited >= WAIT_RUN:
            raise Stop('配信が40分たっても終わりません。')
        sleep(POLL)
        waited += POLL
    if info.get('conclusion') != 'success':
        raise Stop(f'配信が {info.get("conclusion")} で終わりました（success ではありません）。')
    say('    配信が終わりました（success）')
    # success でも、配信の段だけ失敗していることがある（continue-on-error）。gh-pages が書き換わったかで確かめる。
    sha, date = pages_head()
    if sha == old_sha or parse_time(date) < parse_time(info['created_at']):
        raise Stop('配信は success でしたが、本番（gh-pages）が書き換わっていません。配信の段が失敗しています。')
    say(f'    本番（gh-pages）が書き換わりました: {parse_time(date).astimezone(JST):%H:%M}（日本時間）')
    waited = 0
    while True:
        checks = gh_json('api', f'repos/{NAV_REPO}/commits/{sha}/check-runs')
        done = [c for c in checks.get('check_runs', []) if c.get('name') == 'Cloudflare Pages' and c.get('status') == 'completed']
        if done:
            if done[0].get('conclusion') != 'success':
                raise Stop(f'Cloudflare の作り直しが {done[0].get("conclusion")} で終わりました。')
            say('    Cloudflare の作り直しが終わりました')
            return
        if waited >= WAIT_CLOUDFLARE:
            say('    Cloudflare の作り直しの結果が出ないので、本番のページを直接確かめます')
            return
        sleep(POLL)
        waited += POLL


def page_url(slug):
    return f'{SITE}/articles/' if slug == 'index' else f'{SITE}/articles/{slug}'


def check_page(slug, expected, stamp):
    url = page_url(slug)
    status, body, _ = fetch(f'{url}?nc={stamp}')
    if status != 200:
        return url, f'本番が {status or "応答なし"} を返しました'
    actual = normalize_page(body.decode('utf-8', errors='replace'))
    if actual != expected:
        return url, '3 で作った HTML と違います: ' + first_difference(expected, actual)
    return url, None


def check_asset(root, path, blob, stamp):
    url = f'{SITE}/{quote(path)}'
    status, body, _ = fetch(f'{url}?nc={stamp}')
    local = git(root, 'cat-file', 'blob', blob, text=False).stdout
    if status != 200 or hashlib.sha256(body).hexdigest() != hashlib.sha256(local).hexdigest():
        return url, '本番の画像が、送った画像と違います'
    return url, None


def step_verify(root, plan, state):
    head(7, '本番の確認')
    state['stage'] = 'verifying'
    waited = 0
    while True:
        stamp = int(now().timestamp())
        results = [check_page(slug, page, stamp) for slug, page in plan['pages'].items()]
        results += [check_asset(root, path, plan['files'][path][1], stamp) for path, _ in plan['images']]
        failed = [(url, why) for url, why in results if why]
        if not failed:
            break
        if waited >= WAIT_PAGE:
            note = ''
            if remote_main(root) not in (plan['candidate'], None):
                note = '\n（GitHub の main は、送った後さらにほかの変更で進んでいます。本番がその変更を含むと、同じにはなりません）'
            raise Stop('本番の反映を確かめられませんでした:\n    ' + '\n    '.join(f'{url}: {why}' for url, why in failed) + note)
        sleep(POLL)
        waited += POLL
    for slug in plan['pages']:
        say(f'    OK {page_url(slug)}（3 で作った HTML と同じ）')
    for path, _ in plan['images']:
        say(f'    OK {SITE}/{path}（送った画像と同じ）')
    state['stage'] = 'done'
    say()
    say('本番に出ました。')
    for post in plan['posts']:
        say(f'    {SITE}/articles/{post["slug"]}')
    if state.get('local_note'):
        say(state['local_note'])
    if any(p['kind'] == 'new' for p in plan['posts']):
        say('新しい記事なので、Google への案内（サイトマップ・URL 検査）はナビ育て係に頼んでください。')


def main(argv=None):
    parser = argparse.ArgumentParser(description='直した記事を本番に出します。')
    parser.add_argument('--dry-run', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--repo', default=str(ROOT), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = Path(args.repo).resolve()
    say('AI Navigator: 直した記事を本番に出します' + ('（試し: 送信・配信はしません）' if args.dry_run else ''))
    say(f'フォルダ: {root}')
    say(f'時刻: {now().astimezone(JST):%Y-%m-%d %H:%M}（日本時間）')
    state = {'stage': 'prepare', 'commit': None, 'run': None, 'me': None, 'dry_run': args.dry_run}
    with tempfile.TemporaryDirectory(prefix='publish-edits-') as folder:
        state['tmp'] = folder
        try:
            step_ready(root, args.dry_run, state)
            chosen = step_collect(root)
            plan = step_check(root, chosen, state) if chosen['posts'] or chosen['images'] else None
            if plan is None:
                say()
                say('直した記事が見つかりません。出す物はありません。')
                return 0
            check_delivery_time()
            if args.dry_run:
                say()
                say('（試し）ここで止めます。送信・配信はしていません。')
                return 0
            if not confirm():
                say('出すのをやめました。何も変えていません。')
                return 0
            check_delivery_time()
            step_push(root, plan, state)
            step_deliver(state)
            step_verify(root, plan, state)
            return 0
        except Defer as exc:
            say()
            say(LINE)
            say('配信は動かさずに終わります。')
            say(str(exc))
            say()
            say('push は済んでいます（送った記録: ' + state['commit'][:7] + '）。次の自動配信（5:00 か 15:45）で本番に出ます。')
            say('本番のページの確認はしていません。')
            if state.get('local_note'):
                say(state['local_note'])
            say(LINE)
            return 0
        except Stop as exc:
            fail(str(exc), exc.help, state)
        except Exception as exc:  # 想定外でも、窓に何が起きたかを残す
            fail(f'思わぬエラーで止まりました: {type(exc).__name__}: {exc}', True, state)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
    return 1


# 止まった段ごとの「本番はどうなっているか」と「次に何をすればよいか」。
AFTERMATH = {
    'prepare': ('何も変わっていません。GitHub にも送っていません。',
                '上に書いた理由を直してから（または時間をおいて）、もう一度 本番に反映.bat を押してください。'),
    'push_unknown': ('変わっていません（配信は動かしていません）。GitHub に届いたかは確かめられませんでした。',
                     'もう一度押さずに、' + ASK_HELP),
    'pushed': ('まだ前のままです。直した記事は GitHub の main に送ってあります。元には戻していません。',
               '何もしなくても、次の自動配信（毎日 5:00・15:45 ごろ）で本番に出ます。急ぐときは、' + ASK_HELP),
    'delivering': ('配信が途中で止まったので、前のままか、確かめられていません。直した記事は GitHub の main に送ってあります。',
                   'もう一度押しても「直した記事が見つかりません」になります。' + ASK_HELP),
    'verifying': ('配信は終わりましたが、直した記事が本番のページに出たかを確かめられませんでした。',
                  '数分たってから記事の URL を開いて、直した所が変わっているかを見てください。変わっていなければ、' + ASK_HELP),
}


def fail(message, help, state):
    stage = state.get('stage', 'prepare')
    production, next_step = AFTERMATH.get(stage, AFTERMATH['prepare'])
    say()
    say(LINE)
    say('止まりました。')
    say(message)
    say()
    say('本番はいま: ' + production)
    if state.get('commit') and stage != 'prepare':
        say(f'送った記録: {state["commit"][:7]}')
    if state.get('run'):
        say(f'配信の実行: {state["run"]}')
    if state.get('local_note'):
        say(state['local_note'])
    if help or stage != 'prepare':
        say('次にすること: ' + next_step)
    else:
        say('次にすること: 上に書いたとおりにしてください。')
    if help and ASK_HELP not in next_step:
        say(ASK_HELP)
    say(LINE)


if __name__ == '__main__':
    sys.exit(main())

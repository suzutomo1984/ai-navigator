"""友也が直した記事を本番に出す（本番に反映.bat の中身）。

出すのは posts/本番/*.md の変更・追加と、本番の原稿が使う assets/*.webp の変更・追加だけ。
ほかのファイル（README・posts/準備中/・使われていない画像など）は「出さない物」として見せるだけで、add も削除もしない。
流れ: 1 準備の確認 → 2 出す物を集める → 3 中身の確認 → 4 y/N → 5 commit・push → 6 配信を手で動かす → 7 本番の本文で確かめる。
push した後に失敗しても、勝手に元に戻さない（何が起きたかを出して、ナビ育て係に頼んでもらう）。

隠しの引数: --dry-run（3 の確認まで。commit・push・配信をしない）、--repo <フォルダ>（試す時に別のフォルダを対象にする）。
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import hashlib
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
JST = timezone(timedelta(hours=9))
SITE = 'https://ai-navigator.dev'
VAULT_REPO = 'suzutomo-organization/my-vault'
NAV_REPO = 'suzutomo1984/ai-navigator'
WORKFLOW = 'personal-pick.yml'
COLLECT_WORKFLOW = 'auto-news.yml'
LIVE_PREFIX = 'posts/本番/'
PREP_PREFIX = 'posts/準備中/'
# 原稿の中の画像の参照（/assets/x.webp と https://ai-navigator.dev/assets/x.webp の両方）。
ASSET_REF = re.compile(r'/assets/([A-Za-z0-9_.\-]+)')
LIVE_POST = re.compile(r'^posts/本番/([^/]+)\.md$')
ASSET_FILE = re.compile(r'^assets/([^/]+\.webp)$')
ACTIVE = {'queued', 'in_progress', 'waiting', 'pending', 'requested'}
ASK_HELP = 'ナビ育て係に、この窓の文をそのまま貼って頼んでください。'
LINE = '-' * 60

# 待つ長さ（秒）。配信は 2〜4 分で終わる（2026-12-11 の実行）。
POLL = 20
WAIT_IDLE = 60 * 60
WAIT_RUN_APPEAR = 3 * 60
WAIT_RUN = 40 * 60
WAIT_CLOUDFLARE = 6 * 60
WAIT_PAGE = 6 * 60


class Stop(Exception):
    """ここで止める。help=True なら、ナビ育て係に頼む一文を添える。"""

    def __init__(self, message, help=True):
        super().__init__(message)
        self.help = help


# ---------- 外とのやり取り（テストで差し替える） ----------

def now():
    return datetime.now(JST)


def sleep(seconds):
    time.sleep(seconds)


def ask(prompt):
    return input(prompt)


def run(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')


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

def git(root, *args, check=True):
    result = run(['git', '-C', str(root), '-c', 'core.quotepath=false', *args])
    if check and result.returncode != 0:
        raise Stop(f'git {" ".join(args)} が失敗しました:\n{(result.stderr or result.stdout).strip()}')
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


def select(entries, live_texts):
    """出す物と出さない物を分ける。

    entries: parse_status の結果。live_texts: {posts/本番/x.md: 中身}（今の手元の原稿）。
    戻り値: dict(publish=[(パス, 'new'|'changed')], hold=[(パス, 理由)], removed_live=[パス], unmerged=[パス])
    """
    used = set()
    for text in live_texts.values():
        used.update(ASSET_REF.findall(text))
    publish, hold, removed_live, unmerged = [], [], [], []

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
        asset = ASSET_FILE.match(path)
        if post and not post[1].startswith('_'):
            publish.append((path, kind))
        elif post:
            hold.append((path, '名前が _ で始まるので記事ではないファイル'))
        elif asset and asset[1] in used:
            publish.append((path, kind))
        elif asset:
            hold.append((path, '本番の原稿から使われていない画像'))
        elif path.startswith(PREP_PREFIX):
            hold.append((path, 'まだ出さない原稿（posts/準備中/）'))
        else:
            hold.append((path, '記事・画像ではないファイル'))
    return {'publish': publish, 'hold': hold, 'removed_live': removed_live, 'unmerged': unmerged}


# ---------- 本番の確認に使う文の選び方 ----------

def front_matter_end(lines):
    """頭の設定の終わり（2つ目の ---）の行番号（1から）。無ければ 0。"""
    if not lines or lines[0].strip() != '---':
        return 0
    for number in range(2, len(lines) + 1):
        if lines[number - 1].strip() == '---':
            return number
    return 0


SKIP_LINE = re.compile(r'^(```|!\[|【画像|\|[\s:|\-]+\|$|---$)')
LEAD = re.compile(r'^(#{1,6}\s+|[-*]\s+|\d+\.\s+|>\s*)')
# 本文を HTML にする時に形が変わる所（リンク・太字・コード・表の区切り）で切る。切った後の各片は本番の本文にそのまま入る。
MARKUP = re.compile(r'!\[[^\]]*\]\([^)]*\)|\[[^\]]*\]\([^)]*\)|\*\*|`|\|')


def collapse(text):
    return re.sub(r'\s+', ' ', text).strip()


def pick_snippet(text, added, old=''):
    """足された本文の行から、本番のページで探す文を1つ選ぶ（最長60字）。無ければ None。

    直す前の原稿（old）にもある文を選ぶと、直す前のページでも見つかってしまうので、old に無い部分を選ぶ。
    長い片は60字の窓をずらして、old に無い窓を探す。
    """
    lines = text.splitlines()
    end = front_matter_end(lines)
    pieces = []
    for number in sorted(added):
        if number <= end or number > len(lines):
            continue
        line = lines[number - 1].strip()
        if not line or SKIP_LINE.match(line):
            continue
        line = LEAD.sub('', line)
        for piece in MARKUP.split(line):
            piece = collapse(piece)
            if len(piece) >= 6 and len(re.sub(r'[\W_]', '', piece)) >= 4:
                pieces.append(piece)
    before = collapse(old)
    for piece in sorted(pieces, key=len, reverse=True):
        for i in range(0, max(1, len(piece) - 59)):
            window = piece[i:i + 60]
            if window not in before and len(re.sub(r'[\W_]', '', window)) >= 4:
                return window
    return None


def added_lines(root, path, kind):
    """足された行の行番号（1から）。新しいファイルは全部の行。"""
    if kind == 'new':
        text = (Path(root) / path).read_text(encoding='utf-8-sig')
        return set(range(1, len(text.splitlines()) + 1))
    diff = git(root, 'diff', '--no-color', '-U0', 'HEAD', '--', path).stdout
    numbers = set()
    for m in re.finditer(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@', diff, re.M):
        start, count = int(m[1]), int(m[2]) if m[2] is not None else 1
        numbers.update(range(start, start + count))
    return numbers


def page_text(raw):
    return collapse(html.unescape(re.sub(r'<[^>]+>', '', raw)))


def page_title(raw):
    m = re.search(r'<title>(.*?)</title>', raw, re.S)
    return html.unescape(m[1]).strip() if m else None


# 本番の記事ページのうち、原稿から決まる部品。手元の下書きモードで作ったページと一字ずつ同じになる
# （2026-12-12、公開中の9本すべてで本番と手元が一致することを確かめた）。関連記事の欄などは比べない。
PARTS = (('題', r'<title>(.*?)</title>'),
         ('説明文', r'<meta name="description" content="([^"]*)">'),
         ('先に結論', r'<aside class="answer">(.*?)</aside>'),
         ('本文', r'<article class="article-body">(.*?)</article>'))


def page_parts(raw):
    # 手元（Windows）で書いたページは改行が CRLF、本番（Linux で作る）は LF なので、そろえてから比べる。
    raw = raw.replace('\r\n', '\n')
    parts = {}
    for name, pattern in PARTS:
        m = re.search(pattern, raw, re.S)
        parts[name] = m[1] if m else None
    return parts


# ---------- 各段 ----------

def load_builder(root):
    """対象フォルダの build_articles.py を読み込む（このファイルのある場所のものではなく）。"""
    spec = importlib.util.spec_from_file_location('target_build_articles', Path(root) / 'build_articles.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def step_ready(root, dry_run):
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
        say(f'    GitHub の main が {behind} 件進んでいます（試しなので取り込みません）')
    elif behind:
        result = git(root, 'pull', '--ff-only', '--quiet', 'origin', 'main', check=False)
        if result.returncode != 0:
            raise Stop(f'GitHub の main が {behind} 件進んでいますが、手元に取り込めませんでした:\n{(result.stderr or result.stdout).strip()}')
        say(f'    GitHub の main の新しい変更を {behind} 件取り込みました')
    else:
        say('    GitHub の main と同じです')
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
    say('    gh: ログイン済み・配信を動かせます')


def step_collect(root):
    head(2, '出す物を集める')
    raw = git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all').stdout
    entries = parse_status(raw)
    live = {}
    for path in sorted((Path(root) / 'posts' / '本番').glob('*.md')):
        live[path.relative_to(root).as_posix()] = path.read_text(encoding='utf-8-sig')
    chosen = select(entries, live)
    prep = sorted(p.relative_to(root).as_posix() for p in (Path(root) / 'posts' / '準備中').glob('*.md'))
    if chosen['publish']:
        say('  出す物:')
        show_list([f'{path}（{"新しい" if kind == "new" else "変更"}）' for path, kind in chosen['publish']], limit=50)
    say('  出さない物（触りません）:')
    reasons = {}
    for path, reason in chosen['hold']:
        reasons.setdefault(reason, []).append(path)
    if prep:
        reasons.setdefault('まだ出さない原稿（posts/準備中/）', []).extend(p for p in prep if p not in reasons.get('まだ出さない原稿（posts/準備中/）', []))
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


def step_check(root, publish):
    head(3, '中身の確認')
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    result = run([sys.executable, 'build_articles.py'], cwd=str(root), env=env)
    output = (result.stdout + result.stderr).strip()
    warnings = [line[len('警告: '):] for line in output.splitlines() if line.startswith('警告: ')]
    if result.returncode != 0:
        raise Stop('記事を作れませんでした（下書きモード）:\n    ' + output.replace('\n', '\n    '))
    say('    記事を作れました（下書きモード）')
    builder = load_builder(root)
    today = now().date()
    paths = {path for path, _ in publish}
    posts, assets, problems = [], [], []
    for path, kind in publish:
        if not LIVE_POST.match(path):
            assets.append((path, kind))
            continue
        meta, _ = builder.load_post(Path(root) / path)
        meta['_stage'] = builder.LIVE_DIR
        if builder.is_draft(meta, today):
            when = meta.get('published') or '空'
            problems.append(f'{path}: published が {when} なので、本番に出ません（今日以前の日付にします）')
        if kind == 'changed':
            old = git(root, 'show', f'HEAD:{path}').stdout
            m = re.search(r'^slug:(.*)$', old, re.M)
            if m and m[1].strip() != meta['slug']:
                problems.append(f'{path}: slug（URL の末尾）が {m[1].strip()} から {meta["slug"]} に変わっています')
        text = (Path(root) / path).read_text(encoding='utf-8-sig')
        for name in sorted(set(ASSET_REF.findall(text))):
            asset = f'assets/{name}'
            if not name.endswith('.webp'):
                problems.append(f'{path}: {asset} は .webp ではないので本番に出ません')
            elif not (Path(root) / asset).is_file():
                problems.append(f'{path}: 使っている画像 {asset} がありません')
            elif asset not in paths and git(root, 'ls-files', '--error-unmatch', asset, check=False).returncode != 0:
                problems.append(f'{path}: 使っている画像 {asset} を出せません')
        added = added_lines(root, path, kind)
        old = git(root, 'show', f'HEAD:{path}').stdout if kind == 'changed' else ''
        posts.append({'path': path, 'kind': kind, 'meta': meta, 'snippet': pick_snippet(text, added, old), 'added': len(added)})
    for warning in warnings:
        if any(path in warning for path in paths):
            problems.append(warning)
    # 画像だけを直した時は、その画像を使う本番の記事も、題で本番を確かめる。
    names = {Path(path).name for path, _ in assets}
    for path in sorted((Path(root) / 'posts' / '本番').glob('*.md')):
        rel = path.relative_to(root).as_posix()
        if rel in paths or path.name.startswith('_'):
            continue
        if names & set(ASSET_REF.findall(path.read_text(encoding='utf-8-sig'))):
            meta, _ = builder.load_post(path)
            posts.append({'path': rel, 'kind': 'image', 'meta': meta, 'snippet': None, 'added': 0})
    if problems:
        raise Stop('このままでは出せません:\n    ' + '\n    '.join(problems))
    for post in posts:
        page = Path(root) / 'articles' / f'{post["meta"]["slug"]}.html'
        post['expected'] = page_parts(page.read_text(encoding='utf-8')) if page.is_file() else None
        if not post['expected'] or None in post['expected'].values():
            raise Stop(f'手元で作った記事ページ（articles/{post["meta"]["slug"]}.html）を読めませんでした。')
    numstat = {}
    tracked = [path for path, kind in publish if kind == 'changed']
    if tracked:
        for line in git(root, 'diff', '--numstat', 'HEAD', '--', *tracked).stdout.splitlines():
            parts = line.split('\t')
            if len(parts) == 3:
                numstat[parts[2]] = (parts[0], parts[1])
    say('  出す記事:')
    for post in posts:
        meta = post['meta']
        say(f'    「{meta["title"]}」')
        say(f'      {SITE}/articles/{meta["slug"]}')
        if post['kind'] == 'new':
            say(f'      新しい記事（{post["added"]} 行）。初めて本番に出ます')
        elif post['kind'] == 'image':
            say('      この記事が使う画像を差し替えます')
        else:
            plus, minus = numstat.get(post['path'], ('?', '?'))
            say(f'      変わった行: +{plus} -{minus}')
    if assets:
        say('  出す画像:')
        for path, kind in assets:
            size = (Path(root) / path).stat().st_size
            say(f'    {path}（{"新しい" if kind == "new" else "差し替え"}・{size:,} バイト）')
    if tracked:
        say('  git diff --stat:')
        stat = git(root, 'diff', '--stat', 'HEAD', '--', *tracked).stdout.rstrip()
        say('    ' + stat.replace('\n', '\n    '))
    others = [w for w in warnings if not any(path in w for path in paths)]
    if others:
        say('  参考（今回出す物には関係しない警告）:')
        show_list(others, limit=10)
    return posts, assets


def check_delivery_time(pushed=False):
    """手で動かす配信が朝刊を作ってしまう時間なら止める。

    personal-pick.yml は、その日の朝刊（daily/<日付>-am.html）が gh-pages に無いと、手で動かした回でも朝刊を作る。
    朝刊を止める入力は無い（generate_morning=false でも作る）。0時〜5時台はその日のニュースがまだ無いので
    「朝刊候補が0件」で失敗し Slack に知らせが出る（2026-12-12 00:39）。作れた時も、手で動かした回は朝刊の SNS 投稿を
    しないうえ、後の自動配信は「朝刊はもうある」として作らないので、その日の朝刊の投稿が抜ける。だから両方で止める。
    """
    moment = now()
    nothing = '' if pushed else 'まだ何も送っていません。'
    if moment.hour < 6:
        raise Stop(f'今は {moment:%H:%M} です。0時〜5時台に配信を動かすと、朝刊が作れずに失敗の知らせが出ます。\n'
                   '朝刊の配信（5:00）が終わってから（6時以降に）押してください。' + nothing, help=False)
    day = moment.date().isoformat()
    result = gh('api', f'repos/{NAV_REPO}/contents/daily/{day}-am.html?ref=gh-pages', '--silent')
    if result.returncode == 0:
        return
    if 'HTTP 404' in (result.stderr + result.stdout):
        raise Stop(f'今日（{day}）の朝刊がまだ本番にありません。このまま配信を動かすと朝刊づくりも一緒に走ってしまいます。\n'
                   '朝刊の配信（5:00）が終わってから押してください。' + nothing + '\n'
                   '昼を過ぎても朝刊が出ていなければ、ナビ育て係に、この窓の文をそのまま貼って知らせてください。', help=False)
    raise Stop('本番に今日の朝刊があるかを確かめられませんでした:\n' + (result.stderr or result.stdout).strip())


def confirm():
    head(4, '確認')
    answer = unicodedata.normalize('NFKC', ask('本番に出しますか? (y/N): ') or '').strip().lower()
    return answer in ('y', 'yes')


def commit_message(posts, assets):
    slugs = [p['meta']['slug'] for p in posts]
    shown = '、'.join(slugs[:3]) + (f' ほか{len(slugs) - 3}本' if len(slugs) > 3 else '')
    if any(p['kind'] == 'new' for p in posts):
        return f'feat: 記事の公開・手直し（{shown}）'
    if posts and all(p['kind'] == 'image' for p in posts):
        return f'fix: 記事の画像の差し替え（{shown}）'
    if not posts:
        return 'fix: 記事の画像の差し替え（' + '、'.join(Path(a).name for a, _ in assets[:3]) + '）'
    return f'fix: 記事の手直し（{shown}）'


def step_push(root, publish, posts, assets, state):
    head(5, 'GitHub に送る')
    paths = [path for path, _ in publish]
    git(root, 'add', '--', *paths)
    message = commit_message(posts, assets)
    git(root, 'commit', '--quiet', '-m', message, '--', *paths)
    state['commit'] = git(root, 'rev-parse', 'HEAD').stdout.strip()
    say(f'    記録しました: {state["commit"][:7]} {message}')
    result = git(root, 'push', '--quiet', 'origin', 'HEAD:main', check=False)
    if result.returncode != 0:
        raise Stop(f'GitHub に送れませんでした（記録 {state["commit"][:7]} は手元に残っています）:\n{(result.stderr or result.stdout).strip()}')
    state['pushed'] = True
    git(root, 'fetch', '--quiet', 'origin')
    local, remote = git(root, 'rev-parse', 'HEAD', 'origin/main').stdout.split()
    if local != remote:
        raise Stop(f'送った後の GitHub の main が手元と違います（手元 {local[:7]} / GitHub {remote[:7]}）。')
    say('    GitHub の main に届きました')


def gh_json(*args):
    result = gh(*args)
    if result.returncode != 0:
        raise Stop(f'gh {" ".join(args[:3])} が失敗しました:\n{(result.stderr or result.stdout).strip()}')
    try:
        return json.loads(result.stdout)
    except ValueError:
        raise Stop(f'gh {" ".join(args[:3])} の返事を読めませんでした。')


def runs(workflow, *extra):
    return gh_json('run', 'list', '--repo', VAULT_REPO, '--workflow', workflow, '--limit', '20',
                   '--json', 'databaseId,status,conclusion,createdAt,event,url', *extra)


def pages_head():
    data = gh_json('api', f'repos/{NAV_REPO}/commits/gh-pages')
    return data['sha'], data['commit']['author']['date']


def step_deliver(state):
    head(6, '配信を動かす')
    waited = 0
    while True:
        busy = [r for wf in (COLLECT_WORKFLOW, WORKFLOW) for r in runs(wf) if r.get('status') in ACTIVE]
        if not busy:
            break
        if waited >= WAIT_IDLE:
            raise Stop('自動の配信が1時間たっても終わりません。')
        if waited == 0:
            say('    自動の配信が動いています。終わるまで待ちます（同時には動かせません）')
        sleep(POLL)
        waited += POLL
    # y の後に時間がたっていることがあるので、動かす直前にもう一度確かめる（ここで止まっても送った記事は次の自動配信で出る）。
    check_delivery_time(pushed=True)
    before = {r['databaseId'] for r in runs(WORKFLOW)}
    old_sha, _ = pages_head()
    result = gh('workflow', 'run', WORKFLOW, '--repo', VAULT_REPO, '--ref', 'master')
    if result.returncode != 0:
        raise Stop('配信を動かせませんでした:\n' + (result.stderr or result.stdout).strip())
    say('    配信（パーソナルピック）を動かしました。2〜4分かかります')
    run_info, waited = None, 0
    while run_info is None:
        new = [r for r in runs(WORKFLOW, '--event', 'workflow_dispatch') if r['databaseId'] not in before]
        if new:
            run_info = min(new, key=lambda r: r['databaseId'])
            break
        if waited >= WAIT_RUN_APPEAR:
            raise Stop('動かした配信が GitHub の一覧に出てきません。')
        sleep(5)
        waited += 5
    state['run'] = run_info['url']
    say(f'    実行: {run_info["url"]}')
    waited = 0
    while True:
        info = gh_json('run', 'view', str(run_info['databaseId']), '--repo', VAULT_REPO, '--json', 'status,conclusion,createdAt,url')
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
    if sha == old_sha or date < info.get('createdAt', run_info['createdAt']):
        raise Stop('配信は success でしたが、本番（gh-pages）が書き換わっていません。配信の段が失敗しています。')
    shown = datetime.fromisoformat(date.replace('Z', '+00:00')).astimezone(JST)
    say(f'    本番（gh-pages）が書き換わりました: {shown:%H:%M}（日本時間）')
    waited = 0
    while True:
        checks = gh_json('api', f'repos/{NAV_REPO}/commits/{sha}/check-runs')
        cloudflare = [c for c in checks.get('check_runs', []) if c.get('name') == 'Cloudflare Pages']
        done = [c for c in cloudflare if c.get('status') == 'completed']
        if done:
            if done[0].get('conclusion') != 'success':
                raise Stop(f'Cloudflare の作り直しが {done[0].get("conclusion")} で終わりました。')
            say('    Cloudflare の作り直しが終わりました')
            break
        if waited >= WAIT_CLOUDFLARE:
            say('    Cloudflare の作り直しの結果が出ないので、本番のページを直接確かめます')
            break
        sleep(POLL)
        waited += POLL


def check_page(post, stamp):
    meta = post['meta']
    url = f'{SITE}/articles/{meta["slug"]}'
    status, body, _ = fetch(f'{url}?nc={stamp}')
    raw = body.decode('utf-8', errors='replace')
    title = page_title(raw)
    expected = f'{meta["title"]} | AI Navigator'
    if status != 200 or title != expected:
        return url, f'題が違います（本番: {title or "なし"}）'
    actual = page_parts(raw)
    differ = [name for name, value in post['expected'].items() if actual.get(name) != value]
    if differ:
        return url, '、'.join(differ) + ' が手元で作ったものと違います'
    snippet = post['snippet']
    if snippet and collapse(snippet) not in page_text(raw) and collapse(snippet) not in collapse(html.unescape(raw)):
        return url, f'直した文「{snippet}」がまだページにありません'
    return url, None


def check_asset(path, root, stamp):
    url = f'{SITE}/{path}'
    status, body, _ = fetch(f'{url}?nc={stamp}')
    local = hashlib.sha256((Path(root) / path).read_bytes()).hexdigest()
    if status != 200 or hashlib.sha256(body).hexdigest() != local:
        return url, '本番の画像が手元のものと違います'
    return url, None


def step_verify(root, posts, assets):
    head(7, '本番の確認')
    waited = 0
    while True:
        stamp = int(now().timestamp())
        results = [check_page(p, stamp) for p in posts] + [check_asset(a, root, stamp) for a, _ in assets]
        failed = [(url, why) for url, why in results if why]
        if not failed:
            break
        if waited >= WAIT_PAGE:
            raise Stop('本番のページに、直した物が出てきません:\n    ' + '\n    '.join(f'{url}: {why}' for url, why in failed))
        sleep(POLL)
        waited += POLL
    for post in posts:
        url, _ = check_page(post, int(now().timestamp()))
        detail = '題・説明文・先に結論・本文が手元と同じ' + (f'。直した文「{post["snippet"]}」もあります' if post['snippet'] else '')
        say(f'    OK {url}（{detail}）')
    for path, _ in assets:
        say(f'    OK {SITE}/{path}（手元の画像と同じ）')
    say()
    say('本番に出ました。')
    for post in posts:
        say(f'    {SITE}/articles/{post["meta"]["slug"]}')
    if any(p['kind'] == 'new' for p in posts):
        say('新しい記事なので、Google への案内（サイトマップ・URL 検査）はナビ育て係に頼んでください。')


def main(argv=None):
    parser = argparse.ArgumentParser(description='直した記事を本番に出します。')
    parser.add_argument('--dry-run', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--repo', default=str(ROOT), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = Path(args.repo).resolve()
    say('AI Navigator: 直した記事を本番に出します' + ('（試し: commit・送信・配信はしません）' if args.dry_run else ''))
    say(f'フォルダ: {root}')
    say(f'時刻: {now():%Y-%m-%d %H:%M}（日本時間）')
    state = {'pushed': False, 'commit': None, 'run': None}
    try:
        step_ready(root, args.dry_run)
        chosen = step_collect(root)
        if not chosen['publish']:
            say()
            say('直した記事が見つかりません。出す物はありません。')
            return 0
        posts, assets = step_check(root, chosen['publish'])
        check_delivery_time()
        if args.dry_run:
            say()
            say('（試し）ここで止めます。commit・送信・配信はしていません。')
            return 0
        if not confirm():
            say('出すのをやめました。何も変えていません。')
            return 0
        check_delivery_time()
        step_push(root, chosen['publish'], posts, assets, state)
        step_deliver(state)
        step_verify(root, posts, assets)
        return 0
    except Stop as exc:
        fail(str(exc), exc.help, state)
    except Exception as exc:  # 想定外でも、窓に何が起きたかを残す
        fail(f'思わぬエラーで止まりました: {type(exc).__name__}: {exc}', True, state)
    return 1


def fail(message, help, state):
    say()
    say(LINE)
    say('止まりました。')
    say(message)
    if state['pushed']:
        say(f'記事は GitHub の main に送ってあります（記録 {state["commit"][:7]}）。元には戻していません。')
        say('ふつうは次の自動配信（毎日 5:00・15:45 ごろ）で本番に出ます。')
    elif state['commit']:
        say(f'記録（commit {state["commit"][:7]}）は手元にだけあります。GitHub には送っていません。')
    if state['run']:
        say(f'配信の実行: {state["run"]}')
    if help:
        say(ASK_HELP)
    say(LINE)


if __name__ == '__main__':
    sys.exit(main())

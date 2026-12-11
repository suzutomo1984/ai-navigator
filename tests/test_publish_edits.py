"""本番に反映.bat（publish_edits.py）のテスト。

前半は「何を出す・出さない」を選ぶ処理などの単体テスト。
後半は一時フォルダに偽の origin（bare リポジトリ）と clone を作り、gh・本番・時刻・y/N を偽物に差し替えて、
1〜7 の流れを通しで試す。偽の配信は、動かされた時点の偽の origin の main を書き出して build_articles.py --publish で
記事を作り、Cloudflare の計測の1行を足して「本番」として返す。本物の GitHub と本番には一度も触らない。
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote
import json
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish_edits as pe

ROOT = Path(__file__).resolve().parents[1]
UTC = timezone.utc
BEACON_LINE = ('<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/vcd15cbe" '
               'integrity="sha512-x" data-cf-beacon=\'{"token":"t"}\' crossorigin="anonymous"></script>\n')


# ---------- 選ぶ処理など ----------

def test_parse_status_reads_japanese_paths_and_renames():
    raw = ' M posts/本番/a.md\0?? assets/x.webp\0R  posts/本番/new.md\0posts/本番/old.md\0'
    assert pe.parse_status(raw) == [
        (' M', 'posts/本番/a.md', None),
        ('??', 'assets/x.webp', None),
        ('R ', 'posts/本番/new.md', 'posts/本番/old.md'),
    ]


def test_select_sorts_posts_image_candidates_and_others():
    entries = [
        (' M', 'posts/本番/a.md', None),
        ('??', 'posts/本番/c.md', None),
        ('??', 'assets/画面-日本語.webp', None),
        (' M', 'assets/ogp.webp', None),
        (' M', 'README.md', None),
        ('??', 'posts/_drafts/memo.md', None),
        ('??', 'posts/本番/_memo.md', None),
        ('??', 'posts/準備中/x.md', None),
        ('??', 'assets/used.png', None),
        ('??', 'scratch/a.txt', None),
    ]
    chosen = pe.select(entries)
    assert chosen['posts'] == [('posts/本番/a.md', 'changed'), ('posts/本番/c.md', 'new')]
    assert chosen['images'] == [('assets/画面-日本語.webp', 'new'), ('assets/ogp.webp', 'changed')]
    held = dict(chosen['hold'])
    assert set(held) == {'README.md', 'posts/_drafts/memo.md', 'posts/本番/_memo.md', 'posts/準備中/x.md',
                         'assets/used.png', 'scratch/a.txt'}
    assert held['posts/準備中/x.md'] == 'まだ出さない原稿（posts/準備中/）'
    assert chosen['removed_live'] == [] and chosen['unmerged'] == []


def test_select_never_publishes_deletions_and_flags_removed_live_posts():
    entries = [(' D', 'posts/本番/a.md', None), ('D ', 'assets/a.webp', None),
               ('R ', 'posts/本番/b2.md', 'posts/本番/b.md'), ('UU', 'posts/本番/c.md', None)]
    chosen = pe.select(entries)
    assert chosen['posts'] == [('posts/本番/b2.md', 'new')] and chosen['images'] == []
    assert chosen['removed_live'] == ['posts/本番/a.md', 'posts/本番/b.md']
    assert chosen['unmerged'] == ['posts/本番/c.md']


def test_site_assets_reads_only_attributes_of_this_site():
    page = ('<img src="/assets/a.webp"><meta property="og:image" content="https://ai-navigator.dev/assets/b.webp">'
            '<a href="/assets/%E7%94%BB%E9%9D%A2.webp">x</a><img src="/assets/&#x65e5;.webp">'
            '<img src="https://example.com/assets/ext.webp"><!-- <img src="/assets/commented.webp"> -->'
            '<p>&lt;!-- ![x](/assets/text.webp) --&gt;</p><code>/assets/code.webp</code>'
            '<script type="application/json">{"image":"/assets/json.webp"}</script><a href="/assets/">x</a>')
    assert pe.site_assets(page) == {'a.webp', 'b.webp', '画面.webp', '日.webp'}


def test_pick_images():
    images = [('assets/a.webp', 'new'), ('assets/画面.webp', 'changed'), ('assets/unused.webp', 'new')]
    assert pe.pick_images(images, {'a.webp', '画面.webp', 'other.webp'}) == (
        [('assets/a.webp', 'new'), ('assets/画面.webp', 'changed')], [('assets/unused.webp', 'new')])


def test_normalize_page_strips_only_the_cloudflare_line_and_crlf():
    built = '<html>\r\n<body>\r\n<p>本文</p>\r\n</body>\r\n</html>\r\n'
    served = '<html>\n<body>\n<p>本文</p>\n' + BEACON_LINE + '</body>\n</html>\n'
    assert pe.normalize_page(built) == pe.normalize_page(served) == '<html>\n<body>\n<p>本文</p>\n</body>\n</html>\n'
    other = '<script src="https://example.com/beacon.min.js"></script>\n'
    assert other in pe.normalize_page(other)


def test_commit_message():
    post = lambda slug, kind: {'slug': slug, 'kind': kind}
    assert pe.commit_message([post('a', 'changed'), post('b', 'changed')], []) == 'fix: 記事の手直し（a、b）'
    assert pe.commit_message([post('a', 'new')], []) == 'feat: 記事の公開・手直し（a）'
    assert pe.commit_message([], [('assets/x.webp', 'changed')]) == 'fix: 記事の画像の差し替え（x.webp）'


def test_now_is_japan_time_whatever_the_pc_region():
    assert pe.now().utcoffset() == timedelta(hours=9)
    moment = datetime(2026, 12, 11, 21, 30, tzinfo=UTC)  # 日本時間 12/12 06:30
    assert pe.jst_day(moment) == '2026-12-12' and pe.jst_hour(moment) == 6
    assert pe.jst_hour(datetime(2026, 12, 11, 20, 59, tzinfo=UTC)) == 5


# ---------- 通しの試し（偽の origin・偽の gh・偽の配信と本番） ----------

POST = '''---
slug: {slug}
title: {title}
description: テスト用の記事です。
eyebrow: AI実録
answer: 先に結論を書きます。
published: {published}
checked: 2026-10-01
pr: false
{image}sources:
---
## はじめに

最初の段落です。ここは元の文章のままです。
{body}'''


def write_post(folder, slug, title, published='2026-10-01', image='', body='', stage='本番'):
    image_line = f'image: {image}\n' if image else ''
    (folder / 'posts' / stage).mkdir(parents=True, exist_ok=True)
    (folder / 'posts' / stage / f'{slug}.md').write_text(
        POST.format(slug=slug, title=title, published=published, image=image_line, body=body), encoding='utf-8')


def append(path, text):
    path.write_text(path.read_text(encoding='utf-8') + text, encoding='utf-8')


def sh(cwd, *args):
    result = subprocess.run(['git', '-C', str(cwd), '-c', 'core.quotepath=false', *args], capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr
    return result.stdout


def deploy(bare, dest):
    """偽の配信: origin の main を書き出し、配信と同じ --publish で記事を作り、本番（Linux なので LF・計測の1行つき）にする。"""
    pe.export_commit(bare, 'main', dest)
    (dest / 'sitemap.xml').write_text(pe.SITEMAP_STUB, encoding='utf-8')
    subprocess.run([sys.executable, 'build_articles.py', '--publish'], cwd=dest, check=True, capture_output=True,
                   env=dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8'))
    site = {}
    for page in (dest / 'articles').glob('*.html'):
        text = page.read_bytes().decode('utf-8').replace('\r\n', '\n').replace('</body>', BEACON_LINE + '</body>')
        site['articles/' if page.stem == 'index' else f'articles/{page.stem}'] = text.encode('utf-8')
    for image in (dest / 'assets').glob('*'):
        site[f'assets/{image.name}'] = image.read_bytes()
    return site


@pytest.fixture
def repo(tmp_path):
    seed = tmp_path / 'seed'
    (seed / 'assets').mkdir(parents=True)
    for name in ('build_articles.py', 'publish_edits.py', 'about.html', '.gitignore', 'llms.txt'):
        shutil.copy(ROOT / name, seed / name)
    (seed / 'README.md').write_text('# 手順書\n', encoding='utf-8')
    write_post(seed, 'alpha', 'アルファの記事', image='/assets/alpha-ogp.webp', body='\n![画面](/assets/alpha-shot.webp)\n')
    write_post(seed, 'beta', 'ベータの記事')
    (seed / 'assets/alpha-ogp.webp').write_bytes(b'RIFF-ogp-1')
    (seed / 'assets/alpha-shot.webp').write_bytes(b'RIFF-shot-1')
    sh(tmp_path, 'init', '--quiet', '-b', 'main', str(seed))
    sh(seed, 'config', 'user.name', 'テスト'); sh(seed, 'config', 'user.email', 't@example.com')
    sh(seed, 'add', '-A'); sh(seed, 'commit', '--quiet', '-m', 'init')
    bare = tmp_path / 'origin.git'
    sh(tmp_path, 'clone', '--quiet', '--bare', str(seed), str(bare))
    sh(seed, 'remote', 'add', 'origin', str(bare))
    work = tmp_path / 'work'
    sh(tmp_path, 'clone', '--quiet', str(bare), str(work))
    sh(work, 'config', 'user.name', 'テスト'); sh(work, 'config', 'user.email', 't@example.com')
    # 本物の GitHub に向いていないことを最初に確かめる。
    assert Path(sh(work, 'remote', 'get-url', 'origin').strip()).resolve() == bare.resolve()
    return {'work': work, 'bare': bare, 'seed': seed, 'tmp': tmp_path}


def ok(stdout=''):
    return subprocess.CompletedProcess([], 0, stdout, '')


def utc(moment):
    return moment.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


class FakeGH:
    """gh の偽物。配信を動かすと、新しい実行が success で終わり、偽の本番が origin の main から作り直される。"""

    def __init__(self, env):
        self.env = env
        self.calls = []
        self.morning = True
        self.busy = []            # 動いている（待っている）実行を返す回数ぶんの [(workflow, status)]
        self.conclusion = 'success'
        self.update_pages = True  # gh-pages を書き換えるか
        self.rebuild = True       # 書き換えた時に、記事を作り直すか（False = 前回の記事に戻された回）
        self.extra_on_dispatch = []
        self.print_url = True     # gh 2.99 は、出力を読む時は作った実行の URL を1行出す（GitHub が返した時だけ）
        self.on_list = None
        self.dispatched = 0
        self.next_id = 200
        old = utc(env['state']['now'] - timedelta(hours=1))
        self.runs = {'personal-pick.yml': [{'id': 100, 'status': 'completed', 'conclusion': 'success', 'event': 'workflow_run',
                                            'created_at': old, 'html_url': 'https://github.com/suzutomo-organization/my-vault/actions/runs/100',
                                            'triggering_actor': {'login': 'tomoya'}}],
                     'auto-news.yml': []}
        self.sha, self.date = 'old', old

    def __call__(self, *args):
        self.calls.append(args)
        a = list(args)
        if a[:2] == ['auth', 'status']:
            return ok('Logged in')
        if a[:2] == ['api', 'user']:
            return ok(json.dumps({'login': 'tomoya'}))
        if a[0] == 'api':
            path = a[1]
            if path == 'repos/suzutomo-organization/my-vault':
                return ok(json.dumps({'permissions': {'push': True}}))
            if '/contents/daily/' in path:
                return ok() if self.morning else subprocess.CompletedProcess([], 1, '', 'gh: Not Found (HTTP 404)')
            if path.endswith('/commits/gh-pages'):
                return ok(json.dumps({'sha': self.sha, 'commit': {'author': {'date': self.date}}}))
            if path.endswith('/check-runs'):
                return ok(json.dumps({'check_runs': [{'name': 'Cloudflare Pages', 'status': 'completed', 'conclusion': 'success'}]}))
            if '/actions/workflows/' in path:
                if self.on_list:
                    self.on_list()
                workflow = path.split('/actions/workflows/')[1].split('/')[0]
                runs = list(self.runs[workflow])
                if self.busy and self.busy[0][0] == workflow:
                    runs.insert(0, {'id': 5, 'status': self.busy.pop(0)[1], 'conclusion': None, 'event': 'schedule',
                                    'created_at': utc(self.env['state']['now']), 'html_url': 'u', 'triggering_actor': None})
                return ok(json.dumps({'workflow_runs': runs}))
            if '/actions/runs/' in path:
                number = int(path.rsplit('/', 1)[1])
                return ok(json.dumps(next(r for r in self.runs['personal-pick.yml'] if r['id'] == number)))
        if a[:2] == ['workflow', 'run']:
            return self.dispatch()
        raise AssertionError(f'想定していない gh の呼び出し: {args}')

    def dispatch(self):
        self.dispatched += 1
        moment = self.env['state']['now']
        run = {'id': self.next_id, 'status': 'completed', 'conclusion': self.conclusion, 'event': 'workflow_dispatch',
               'created_at': utc(moment), 'html_url': f'https://github.com/suzutomo-organization/my-vault/actions/runs/{self.next_id}',
               'triggering_actor': {'login': 'tomoya'}}
        self.next_id += 1
        self.runs['personal-pick.yml'].insert(0, run)
        for extra in self.extra_on_dispatch:
            self.runs['personal-pick.yml'].insert(0, dict(run, id=self.next_id, html_url=f'https://github.com/suzutomo-organization/my-vault/actions/runs/{self.next_id}', **extra))
            self.next_id += 1
        if self.update_pages and self.conclusion == 'success':
            self.sha, self.date = f'new{self.dispatched}', utc(moment + timedelta(minutes=3))
            if self.rebuild:
                self.env['site'].update(deploy(self.env['bare'], self.env['tmp'] / f'deploy{self.dispatched}'))
        url = run['html_url'] if self.print_url is True else (self.print_url or '')
        return ok(url + '\n' if url else '')


@pytest.fixture
def env(repo, monkeypatch):
    """gh・本番・時刻・y/N・待ちを偽物にする。本番は、最初は origin の main から作った物。"""
    state = {'answer': 'y', 'now': datetime(2026, 12, 12, 10, 30, tzinfo=pe.JST), 'asked': 0, 'on_ask': None}
    env = {**repo, 'state': state, 'site': deploy(repo['bare'], repo['tmp'] / 'deploy0')}
    fake = FakeGH(env)
    env['gh'] = fake

    def fetch(url):
        path = unquote(url.split('ai-navigator.dev/', 1)[1].split('?', 1)[0])
        if path in env['site']:
            return 200, env['site'][path], 'text/html'
        return 404, b'', ''

    def ask(prompt):
        state['asked'] += 1
        if state['on_ask']:
            state['on_ask']()
        return state['answer']

    monkeypatch.setattr(pe, 'gh', fake)
    monkeypatch.setattr(pe, 'fetch', fetch)
    monkeypatch.setattr(pe, 'ask', ask)
    monkeypatch.setattr(pe, 'sleep', lambda seconds: None)
    monkeypatch.setattr(pe, 'now', lambda: state['now'])
    return env


def go(env, capsys, *extra):
    code = pe.main(['--repo', str(env['work']), *extra])
    return code, capsys.readouterr().out


def origin_log(env):
    return sh(env['bare'], 'log', '--format=%s', 'main').splitlines()


def origin_changed(env):
    return sorted(sh(env['bare'], 'show', '--name-only', '--format=', 'main').split('\n')[:-1])


def edit_beta(env, text='\n友也が手で書き足した、新しい説明の段落です。\n'):
    append(env['work'] / 'posts/本番/beta.md', text)


def status(env):
    return sh(env['work'], 'status', '--porcelain=v1', '--untracked-files=all').splitlines()


def test_nothing_changed(env, capsys):
    code, out = go(env, capsys)
    assert code == 0 and '直した記事が見つかりません' in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0 and env['state']['asked'] == 0


def test_live_post_only_goes_to_production(env, capsys):
    work = env['work']
    edit_beta(env)
    (work / 'README.md').write_text('# 手順書\n他の人の書きかけ\n', encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_log(env) == ['fix: 記事の手直し（beta）', 'init']
    assert origin_changed(env) == ['posts/本番/beta.md']
    assert ('workflow', 'run', 'personal-pick.yml', '--repo', 'suzutomo-organization/my-vault', '--ref', 'master') in env['gh'].calls
    assert '本番に出ました' in out and 'OK https://ai-navigator.dev/articles/beta（3 で作った HTML と同じ）' in out
    assert 'OK https://ai-navigator.dev/articles/（3 で作った HTML と同じ）' in out
    assert 'README.md' in out.split('出さない物')[1]
    # 手元: main は送った記録に進み、index には何も残らず、他人の README の変更はそのまま。
    assert sh(work, 'rev-parse', 'HEAD') == sh(env['bare'], 'rev-parse', 'main')
    assert status(env) == [' M README.md'] and sh(work, 'diff', '--cached', '--name-only') == ''
    assert '手元の main も、送った記録に合わせました' in out
    assert not (work / 'articles').exists()  # 本物のフォルダで記事を作らない


def test_images_used_by_live_posts_go_with_them(env, capsys):
    work = env['work']
    (work / 'assets/alpha-shot.webp').write_bytes(b'RIFF-shot-2')
    (work / 'assets/alpha-new.webp').write_bytes(b'RIFF-new')
    (work / 'assets/画面-日本語.webp').write_bytes(b'RIFF-ja')
    (work / 'assets/gemini-task-excel.webp').write_bytes(b'RIFF-unused')
    append(work / 'posts/本番/alpha.md', '\n![新しい画面](/assets/alpha-new.webp)\n\n![日本語の名前](/assets/画面-日本語.webp)\n')
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_changed(env) == ['assets/alpha-new.webp', 'assets/alpha-shot.webp', 'assets/画面-日本語.webp', 'posts/本番/alpha.md']
    assert status(env) == ['?? assets/gemini-task-excel.webp']
    assert 'assets/gemini-task-excel.webp' in out.split('出さない画像（本番の記事が使っていない）')[1]
    assert 'OK https://ai-navigator.dev/assets/alpha-shot.webp' in out
    assert 'OK https://ai-navigator.dev/assets/画面-日本語.webp' in out


@pytest.mark.parametrize('where', ['prep', 'comment', 'external', 'code'])
def test_images_not_really_used_by_live_pages_stay(env, capsys, where):
    work = env['work']
    (work / 'assets/maybe.webp').write_bytes(b'RIFF-maybe')
    if where == 'prep':
        write_post(work, 'draft', '準備中の記事', image='/assets/maybe.webp', body='\n![x](/assets/maybe.webp)\n', stage='準備中')
    elif where == 'comment':
        edit_beta(env, '\n<!-- ![x](/assets/maybe.webp) -->\n')
    elif where == 'external':
        edit_beta(env, '\n![外](https://example.com/assets/maybe.webp)\n')
    else:
        edit_beta(env, '\n書き方の例: `/assets/maybe.webp`\n')
    code, out = go(env, capsys)
    assert code == 0, out
    assert 'assets/maybe.webp' not in origin_changed(env)
    assert '?? assets/maybe.webp' in status(env)
    if where == 'prep':
        assert origin_log(env) == ['init'] and '直した記事が見つかりません' in out


def test_image_only_change_checks_the_article_using_it(env, capsys):
    (env['work'] / 'assets/alpha-ogp.webp').write_bytes(b'RIFF-ogp-2')
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_log(env)[0] == 'fix: 記事の画像の差し替え（alpha-ogp.webp）'
    assert 'OK https://ai-navigator.dev/articles/alpha（3 で作った HTML と同じ）' in out
    assert 'OK https://ai-navigator.dev/assets/alpha-ogp.webp（送った画像と同じ）' in out


def test_prep_only_publishes_nothing(env, capsys):
    write_post(env['work'], 'draft', '準備中の記事', stage='準備中')
    code, out = go(env, capsys)
    assert code == 0 and '直した記事が見つかりません' in out and 'posts/準備中/draft.md' in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0


def test_readme_only_publishes_nothing(env, capsys):
    (env['work'] / 'README.md').write_text('# 変えた\n', encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 0 and '直した記事が見つかりません' in out and 'README.md' in out
    assert origin_log(env) == ['init'] and status(env) == [' M README.md']


@pytest.mark.parametrize('published', ['', '2027-01-01'])
def test_live_post_that_would_not_go_out_stops(env, capsys, published):
    write_post(env['work'], 'beta', 'ベータの記事', published=published, body='\n書き足した文です。\n')
    code, out = go(env, capsys)
    assert code == 1 and 'このままでは出せません' in out and 'posts/本番/beta.md' in out
    assert '本番はいま: 何も変わっていません' in out and pe.ASK_HELP in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0 and env['state']['asked'] == 0


def test_build_error_stops(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8').replace('checked: 2026-10-01', 'checked: 10/1'), encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 1 and '記事を作れませんでした' in out and 'checked は YYYY-MM-DD' in out
    assert origin_log(env) == ['init']


def test_slug_change_stops(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8').replace('slug: beta', 'slug: beta-2'), encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 1 and 'slug（URL の末尾）が beta から beta-2' in out


def test_missing_image_stops(env, capsys):
    edit_beta(env, '\n![無い](/assets/nothing.webp)\n')
    code, out = go(env, capsys)
    assert code == 1 and '使っている画像 assets/nothing.webp がありません' in out


def test_removed_live_post_stops(env, capsys):
    (env['work'] / 'posts/本番/beta.md').unlink()
    code, out = go(env, capsys)
    assert code == 1 and 'このボタンでは出せません' in out and origin_log(env) == ['init']


def test_answer_no_changes_nothing(env, capsys):
    edit_beta(env)
    env['state']['answer'] = 'n'
    code, out = go(env, capsys)
    assert code == 0 and '出すのをやめました' in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0
    assert sh(env['work'], 'log', '--format=%s').splitlines() == ['init']
    assert status(env) == [' M posts/本番/beta.md']


def test_fullwidth_y_is_yes(env, capsys):
    edit_beta(env)
    env['state']['answer'] = 'ｙ'
    code, out = go(env, capsys)
    assert code == 0 and env['gh'].dispatched == 1


# --- 1. 確認した物と送る物を同じにする ---

def test_file_edited_after_check_sends_what_was_checked(env, capsys):
    work = env['work']
    edit_beta(env, '\n確認した時の文です。\n')
    env['state']['on_ask'] = lambda: append(work / 'posts/本番/beta.md', '\ny を押す前に足した文です。\n')
    code, out = go(env, capsys)
    assert code == 0, out
    sent = sh(env['bare'], 'show', 'main:posts/本番/beta.md')
    assert '確認した時の文です。' in sent and 'y を押す前に足した文です。' not in sent
    assert '確認した後に書き換わったファイルがあります' in out
    assert status(env) == [' M posts/本番/beta.md']  # 後から足した分は、次に押した時に出る
    assert 'y を押す前に足した文です。' not in env['site']['articles/beta'].decode('utf-8')


def test_origin_moved_during_confirm_is_not_overwritten(env, capsys):
    seed = env['seed']
    edit_beta(env)

    def someone_pushes():
        (seed / 'README.md').write_text('# 手順書\n誰かが足した\n', encoding='utf-8')
        sh(seed, 'commit', '--quiet', '-am', 'docs: 誰かの変更'); sh(seed, 'push', '--quiet', 'origin', 'main')

    env['state']['on_ask'] = someone_pushes
    code, out = go(env, capsys)
    assert code == 1 and 'GitHub の main がほかの変更で進みました' in out and 'もう一度 本番に反映.bat を押してください' in out
    assert origin_log(env) == ['docs: 誰かの変更', 'init'] and env['gh'].dispatched == 0
    assert '本番はいま: 何も変わっていません' in out
    assert sh(env['work'], 'log', '--format=%s', 'main').splitlines() == ['init'] and status(env) == [' M posts/本番/beta.md']


def test_local_main_moved_during_confirm_is_left_alone(env, capsys):
    work = env['work']
    edit_beta(env)

    def local_commit():
        (work / 'README.md').write_text('# 手順書\n手元で別の作業\n', encoding='utf-8')
        sh(work, 'commit', '--quiet', '-m', 'wip', '--', 'README.md')

    env['state']['on_ask'] = local_commit
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_log(env) == ['fix: 記事の手直し（beta）', 'init'] and origin_changed(env) == ['posts/本番/beta.md']
    assert '手元に別の記録（commit）ができていたため' in out
    assert sh(work, 'log', '--format=%s', 'main').splitlines() == ['wip', 'init']
    assert status(env) == [' M posts/本番/beta.md'] and sh(work, 'diff', '--cached', '--name-only') == ''


def test_origin_ahead_is_fast_forwarded(env, capsys):
    seed = env['seed']
    (seed / 'README.md').write_text('# 手順書\n誰かが足した\n', encoding='utf-8')
    sh(seed, 'commit', '--quiet', '-am', 'docs: 誰かの変更'); sh(seed, 'push', '--quiet', 'origin', 'main')
    edit_beta(env)
    code, out = go(env, capsys)
    assert code == 0, out
    assert '新しい変更を 1 件取り込みました' in out
    assert origin_log(env) == ['fix: 記事の手直し（beta）', 'docs: 誰かの変更', 'init']


def test_local_unpushed_commit_stops(env, capsys):
    work = env['work']
    (work / 'README.md').write_text('# 別の作業\n', encoding='utf-8')
    sh(work, 'commit', '--quiet', '-am', 'wip')
    code, out = go(env, capsys)
    assert code == 1 and 'まだ GitHub に送っていない記録（commit）が 1 個' in out and origin_log(env) == ['init']


def test_staged_files_stop(env, capsys):
    work = env['work']
    (work / 'README.md').write_text('# 別の作業\n', encoding='utf-8')
    sh(work, 'add', 'README.md')
    code, out = go(env, capsys)
    assert code == 1 and 'すでに「git add」された物があります' in out


def test_not_main_stops(env, capsys):
    sh(env['work'], 'switch', '--quiet', '-c', 'other')
    code, out = go(env, capsys)
    assert code == 1 and 'ブランチが main ではありません（今: other）' in out


def test_dry_run_stops_before_sending(env, capsys):
    edit_beta(env)
    refs = sh(env['work'], 'show-ref')
    code, out = go(env, capsys, '--dry-run')
    assert code == 0 and '（試し）ここで止めます' in out and 'https://ai-navigator.dev/articles/beta' in out
    assert env['state']['asked'] == 0 and env['gh'].dispatched == 0
    assert sh(env['work'], 'show-ref') == refs and status(env) == [' M posts/本番/beta.md']
    assert origin_log(env) == ['init']


# --- 3. 配信の取り違えと、待っている自動配信を押しのけない ---

@pytest.mark.parametrize('workflow,state', [('auto-news.yml', 'in_progress'), ('personal-pick.yml', 'queued'),
                                            ('personal-pick.yml', 'waiting')])
def test_waits_for_running_or_queued_delivery(env, capsys, workflow, state):
    edit_beta(env)
    env['gh'].busy = [(workflow, state)] * 3
    code, out = go(env, capsys)
    assert code == 0, out
    assert '終わるまで待ちます' in out and env['gh'].dispatched == 1


def test_two_candidate_runs_stop_instead_of_guessing(env, capsys):
    edit_beta(env)
    env['gh'].print_url = False  # gh が URL を返さない時の探し方
    env['gh'].extra_on_dispatch = [{}]
    code, out = go(env, capsys)
    assert code == 1 and '候補が2つ以上あり' in out
    assert 'https://github.com/suzutomo-organization/my-vault/actions/runs/200' in out and 'https://github.com/suzutomo-organization/my-vault/actions/runs/201' in out
    assert '本番はいま: 配信が途中で止まったので' in out and 'もう一度押しても' in out


def test_other_peoples_and_older_runs_are_not_mistaken(env, capsys):
    edit_beta(env)
    env['gh'].print_url = False  # gh が URL を返さない時の探し方
    old = utc(env['state']['now'] - timedelta(minutes=30))
    env['gh'].extra_on_dispatch = [{'triggering_actor': {'login': 'someone'}, 'conclusion': 'failure'},
                                   {'event': 'schedule', 'conclusion': 'failure'},
                                   {'created_at': old, 'conclusion': 'failure'}]
    code, out = go(env, capsys)
    assert code == 0, out
    assert '実行: https://github.com/suzutomo-organization/my-vault/actions/runs/200' in out


def test_own_run_not_found_stops(env, capsys):
    edit_beta(env)
    env['gh'].print_url = False  # gh が URL を返さない時の探し方
    gh = env['gh']
    gh.extra_on_dispatch = [{'triggering_actor': {'login': 'someone'}}]
    original = gh.dispatch

    def dispatch_someone_elses():
        result = original()
        gh.runs['personal-pick.yml'] = [r for r in gh.runs['personal-pick.yml'] if r['id'] != 200]
        return result

    gh.dispatch = dispatch_someone_elses
    code, out = go(env, capsys)
    assert code == 1 and '一覧に出てきません' in out


def test_run_success_but_pages_not_updated_is_failure(env, capsys):
    edit_beta(env)
    env['gh'].update_pages = False
    code, out = go(env, capsys)
    assert code == 1 and '本番（gh-pages）が書き換わっていません' in out and 'https://github.com/suzutomo-organization/my-vault/actions/runs/200' in out
    assert '直した記事は GitHub の main に送ってあります' in out


def test_cancelled_run_is_failure(env, capsys):
    edit_beta(env)
    env['gh'].conclusion = 'cancelled'
    code, out = go(env, capsys)
    assert code == 1 and '配信が cancelled で終わりました' in out


# --- 4. 日付は日本時間で ---

def test_utc_clock_at_jst_early_morning_stops(env, capsys):
    edit_beta(env)
    env['state']['now'] = datetime(2026, 12, 11, 20, 30, tzinfo=UTC)  # 日本時間 05:30
    code, out = go(env, capsys)
    assert code == 1 and '今は 05:30（日本時間）です' in out and pe.ASK_HELP not in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0 and env['state']['asked'] == 0


def test_utc_clock_checks_the_japan_date_morning_edition(env, capsys):
    edit_beta(env)
    env['state']['now'] = datetime(2026, 12, 11, 21, 30, tzinfo=UTC)  # 日本時間 12/12 06:30
    code, out = go(env, capsys)
    assert code == 0, out
    asked = [c[1] for c in env['gh'].calls if c[0] == 'api' and '/contents/daily/' in c[1]]
    assert asked and all('daily/2026-12-12-am.html' in path for path in asked)


@pytest.mark.parametrize('hour', [0, 3, 5])
def test_early_morning_stops_before_anything(env, capsys, hour):
    edit_beta(env)
    env['state']['now'] = datetime(2026, 12, 12, hour, 39, tzinfo=pe.JST)
    code, out = go(env, capsys)
    assert code == 1 and '朝刊の配信（5:00）が終わってから' in out and pe.ASK_HELP not in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0 and env['state']['asked'] == 0


def test_morning_edition_missing_stops(env, capsys):
    edit_beta(env)
    env['gh'].morning = False
    code, out = go(env, capsys)
    assert code == 1 and '今日（2026-12-12）の朝刊がまだ本番にありません' in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0


def test_time_check_after_push_leaves_it_to_the_auto_delivery(env, capsys):
    edit_beta(env)
    env['gh'].on_list = lambda: env['state'].update(now=datetime(2026, 12, 13, 0, 5, tzinfo=pe.JST))
    code, out = go(env, capsys)
    assert code == 0, out
    assert '配信は動かさずに終わります' in out and '今は 00:05（日本時間）です' in out
    assert 'push は済んでいます' in out and '次の自動配信（5:00 か 15:45）で本番に出ます' in out
    assert 'まだ何も送っていません' not in out and '[7] 本番の確認' not in out
    assert env['gh'].dispatched == 0 and origin_log(env)[0] == 'fix: 記事の手直し（beta）'


@pytest.mark.parametrize('hour,minute,stops', [(23, 49, False), (23, 50, True), (23, 59, True), (5, 59, True), (6, 0, False)])
def test_window_before_sending(env, capsys, hour, minute, stops):
    edit_beta(env)
    env['state']['now'] = datetime(2026, 12, 12, hour, minute, tzinfo=pe.JST)
    code, out = go(env, capsys)
    if stops:
        assert code == 1 and '23:50〜6:00 は配信を動かしません' in out and 'まだ何も送っていません' in out
        assert origin_log(env) == ['init'] and env['state']['asked'] == 0
    else:
        assert code == 0 and env['gh'].dispatched == 1, out


def test_time_crossing_23_50_while_waiting_is_rechecked_just_before_dispatch(env, capsys):
    edit_beta(env)
    env['state']['now'] = datetime(2026, 12, 12, 23, 40, tzinfo=pe.JST)
    gh = env['gh']
    gh.busy = [('personal-pick.yml', 'in_progress')] * 3
    calls = {'n': 0}

    def tick():
        calls['n'] += 1
        if calls['n'] == 3:  # 待っている間に 23:51 になる
            env['state']['now'] = datetime(2026, 12, 12, 23, 51, tzinfo=pe.JST)

    gh.on_list = tick
    code, out = go(env, capsys)
    assert code == 0, out
    assert '終わるまで待ちます' in out and '今は 23:51（日本時間）です' in out and 'push は済んでいます' in out
    assert gh.dispatched == 0


def test_busy_again_after_the_time_check_waits_and_checks_again(env, capsys, monkeypatch):
    edit_beta(env)
    gh = env['gh']
    checks = []
    original = pe.check_delivery_time

    def counting(pushed=False):
        checks.append(pushed)
        if pushed and len([c for c in checks if c]) == 1:
            gh.busy = [('auto-news.yml', 'queued')]  # 時刻を確かめた直後に、自動配信が待ちに入る
        return original(pushed)

    monkeypatch.setattr(pe, 'check_delivery_time', counting)
    code, out = go(env, capsys)
    assert code == 0, out
    assert checks.count(True) == 2 and gh.dispatched == 1


def test_morning_missing_after_push_leaves_it_to_the_auto_delivery(env, capsys):
    edit_beta(env)
    gh = env['gh']
    gh.on_list = lambda: setattr(gh, 'morning', False)
    code, out = go(env, capsys)
    assert code == 0, out
    assert '今日（2026-12-12）の朝刊がまだ本番にありません' in out and 'push は済んでいます' in out
    assert gh.dispatched == 0


# --- 5. 本番の確認（ページ全体を、3 で作った HTML と比べる） ---

@pytest.mark.parametrize('old,new', [('checked: 2026-10-01', 'checked: 2026-12-12'),
                                     ('pr: false', 'pr: true'),
                                     ('sources:', 'sources:\n  - title: 公式の案内\n    url: https://example.com/doc'),
                                     ('pr: false', 'pr: false\nimage: /assets/alpha-ogp.webp')])
def test_front_matter_only_change_is_not_confirmed_by_an_old_page(env, capsys, old, new):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8').replace(old, new, 1), encoding='utf-8')
    env['gh'].rebuild = False  # 配信は success・gh-pages も書き換わったが、記事は前回のまま
    code, out = go(env, capsys)
    assert code == 1 and '本番の反映を確かめられませんでした' in out
    assert 'https://ai-navigator.dev/articles/beta: 3 で作った HTML と違います' in out
    assert '本番はいま: 配信は終わりましたが' in out


@pytest.mark.parametrize('old,new', [('checked: 2026-10-01', 'checked: 2026-12-12'),
                                     ('sources:', 'sources:\n  - title: 公式の案内\n    url: https://example.com/doc')])
def test_front_matter_only_change_is_confirmed_when_deployed(env, capsys, old, new):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8').replace(old, new, 1), encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 0, out
    assert 'OK https://ai-navigator.dev/articles/beta（3 で作った HTML と同じ）' in out


def test_other_differences_in_the_page_are_not_ignored(env, capsys):
    edit_beta(env)
    original = env['gh'].dispatch

    def deploy_then_change():
        result = original()
        page = env['site']['articles/beta'].decode('utf-8')
        env['site']['articles/beta'] = page.replace('<title>', '<title>x', 1).encode('utf-8')
        return result

    env['gh'].dispatch = deploy_then_change
    code, out = go(env, capsys)
    assert code == 1 and '本番の反映を確かめられませんでした' in out


def test_new_live_post_is_published_with_note(env, capsys):
    write_post(env['work'], 'gamma', 'ガンマの記事', body='\n新しく書いた記事の本文です。\n')
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_log(env)[0] == 'feat: 記事の公開・手直し（gamma）'
    assert '新しい記事' in out and 'Google への案内' in out


# --- 6. push の結果が分からない時と、段ごとの案内 ---

def fake_push(monkeypatch, push_lands, ls_remote_works=True, then=None):
    real = pe.run

    def run(cmd, cwd=None, env=None, text=True):
        if 'push' in cmd:
            if push_lands:
                real(cmd, cwd=cwd, env=env, text=text)
            if then:
                then()
            return subprocess.CompletedProcess(cmd, 128, '', 'fatal: unable to access: Could not resolve host')
        if 'ls-remote' in cmd and not ls_remote_works:
            return subprocess.CompletedProcess(cmd, 128, '', 'fatal: unable to access')
        return real(cmd, cwd=cwd, env=env, text=text)

    monkeypatch.setattr(pe, 'run', run)


def test_push_error_but_it_landed_goes_on(env, capsys, monkeypatch):
    edit_beta(env)
    fake_push(monkeypatch, push_lands=True)
    code, out = go(env, capsys)
    assert code == 0, out
    assert 'GitHub の main には届いていました' in out and '本番に出ました' in out
    assert origin_log(env)[0] == 'fix: 記事の手直し（beta）'


def test_push_error_and_not_landed_says_nothing_changed(env, capsys, monkeypatch):
    edit_beta(env)
    fake_push(monkeypatch, push_lands=False)
    code, out = go(env, capsys)
    assert code == 1 and 'GitHub に送れませんでした' in out
    assert '本番はいま: 何も変わっていません。GitHub にも送っていません。' in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0
    assert sh(env['work'], 'log', '--format=%s', 'main').splitlines() == ['init']


def test_push_result_unknown_says_do_not_press_again(env, capsys, monkeypatch):
    edit_beta(env)
    fake_push(monkeypatch, push_lands=False, ls_remote_works=False)
    code, out = go(env, capsys)
    assert code == 1 and 'GitHub に送れたかどうか分かりません' in out
    assert 'GitHub に届いたかは確かめられませんでした' in out and 'もう一度押さずに' in out
    assert env['gh'].dispatched == 0


def test_page_not_updated_is_failure_with_next_step(env, capsys):
    edit_beta(env)
    env['gh'].rebuild = False
    code, out = go(env, capsys)
    assert code == 1 and '本番の反映を確かめられませんでした' in out
    assert '本番はいま: 配信は終わりましたが、直した記事が本番のページに出たかを確かめられませんでした' in out
    assert '数分たってから記事の URL を開いて' in out and pe.ASK_HELP in out
    assert origin_log(env) == ['fix: 記事の手直し（beta）', 'init']  # 勝手に戻さない


def test_page_check_mentions_origin_that_moved_on(env, capsys, monkeypatch):
    edit_beta(env)
    env['gh'].rebuild = False
    seed = env['seed']
    original = pe.check_page

    def check_page(slug, expected, stamp):
        if 'docs: 後の変更' not in origin_log(env):
            sh(seed, 'pull', '--quiet', 'origin', 'main')
            (seed / 'README.md').write_text('# 後の変更\n', encoding='utf-8')
            sh(seed, 'commit', '--quiet', '-am', 'docs: 後の変更'); sh(seed, 'push', '--quiet', 'origin', 'main')
        return original(slug, expected, stamp)

    monkeypatch.setattr(pe, 'check_page', check_page)
    code, out = go(env, capsys)
    assert code == 1 and 'GitHub の main は、送った後さらにほかの変更で進んでいます' in out


def test_push_error_but_landed_under_someone_elses_push_goes_on(env, capsys, monkeypatch):
    seed = env['seed']
    edit_beta(env)

    def someone_pushes_on_top():
        sh(seed, 'pull', '--quiet', 'origin', 'main')
        (seed / 'README.md').write_text('# 手順書\n上に重ねた変更\n', encoding='utf-8')
        sh(seed, 'commit', '--quiet', '-am', 'docs: 上に重ねた変更'); sh(seed, 'push', '--quiet', 'origin', 'main')

    fake_push(monkeypatch, push_lands=True, then=someone_pushes_on_top)
    code, out = go(env, capsys)
    assert code == 0, out
    assert 'GitHub の main には届いていました' in out and '送らずに止めます' not in out
    assert origin_log(env) == ['docs: 上に重ねた変更', 'fix: 記事の手直し（beta）', 'init']


def test_local_follow_failure_does_not_stop_delivery(env, capsys, monkeypatch):
    edit_beta(env)
    real = pe.run

    def run(cmd, cwd=None, env=None, text=True):
        if 'update-ref' in cmd:
            return subprocess.CompletedProcess(cmd, 1, '', 'fatal: cannot lock ref')
        return real(cmd, cwd=cwd, env=env, text=text)

    monkeypatch.setattr(pe, 'run', run)
    code, out = go(env, capsys)
    assert code == 0, out
    assert '手元の main を送った記録に合わせられませんでした' in out and '本番に出ました' in out


# --- 再レビュー: 候補の親を固定する ---

def test_commit_made_locally_after_ready_never_goes_to_production(env, capsys, monkeypatch):
    work = env['work']
    edit_beta(env)
    original = pe.step_collect

    def bot_commits_then_collect(root):
        # 準備の確認の後で、ボットが手元に未承認の README を commit する
        (work / 'README.md').write_text('# 未承認の README\n', encoding='utf-8')
        sh(work, 'commit', '--quiet', '-m', 'bot: 未承認', '--', 'README.md')
        return original(root)

    monkeypatch.setattr(pe, 'step_collect', bot_commits_then_collect)
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_log(env) == ['fix: 記事の手直し（beta）', 'init'] and origin_changed(env) == ['posts/本番/beta.md']
    assert sh(env['bare'], 'show', 'main:README.md') == '# 手順書\n'
    assert sh(work, 'log', '--format=%s', 'main').splitlines() == ['bot: 未承認', 'init']  # 手元には何もしない
    assert '手元に別の記録（commit）ができていたため' in out.split('本番に出ました')[1]
    # 案内のとおり、次に押してもその記録があるうちは止まり、何も送らない
    code, out = go(env, capsys)
    assert code == 1 and 'まだ GitHub に送っていない記録（commit）が 1 個' in out
    assert origin_log(env) == ['fix: 記事の手直し（beta）', 'init']


# --- 再レビュー: 共有の index と手元を触らない ---

def test_file_staged_during_confirm_is_not_overwritten_and_next_press_pulls(env, capsys):
    work = env['work']
    edit_beta(env)
    env['state']['on_ask'] = lambda: sh(work, 'add', 'posts/本番/beta.md')
    code, out = go(env, capsys)
    assert code == 0, out
    assert 'git add されていたため' in out and '次に 本番に反映.bat を押した時の git pull でそろいます' in out
    assert sh(work, 'log', '--format=%s', 'main').splitlines() == ['init']
    assert sh(work, 'diff', '--cached', '--name-only').split() == ['posts/本番/beta.md']  # 誰かの stage はそのまま
    # add を取り消してから次に押すと、git pull が通って手元がそろう
    sh(work, 'reset', '--quiet', '--', 'posts/本番/beta.md')
    env['state']['on_ask'] = None
    code, out = go(env, capsys)
    assert code == 0, out
    assert '新しい変更を 1 件取り込みました' in out and '直した記事が見つかりません' in out
    assert sh(work, 'rev-parse', 'HEAD') == sh(env['bare'], 'rev-parse', 'main') and status(env) == []


def test_different_content_staged_during_confirm_is_kept(env, capsys):
    work = env['work']
    edit_beta(env, '\n確認した時の文です。\n')

    def stage_other_content():
        append(work / 'posts/本番/beta.md', '\n別の人が足して add した文です。\n')
        sh(work, 'add', 'posts/本番/beta.md')

    env['state']['on_ask'] = stage_other_content
    code, out = go(env, capsys)
    assert code == 0, out
    assert '別の人が足して add した文です。' not in sh(env['bare'], 'show', 'main:posts/本番/beta.md')
    assert '別の人が足して add した文です。' in sh(work, 'show', ':posts/本番/beta.md')
    assert sh(work, 'log', '--format=%s', 'main').splitlines() == ['init']


def test_other_file_staged_during_confirm_is_kept_and_main_follows(env, capsys):
    work = env['work']
    edit_beta(env)

    def stage_readme():
        (work / 'README.md').write_text('# 手順書\n誰かが add した\n', encoding='utf-8')
        sh(work, 'add', 'README.md')

    env['state']['on_ask'] = stage_readme
    code, out = go(env, capsys)
    assert code == 0, out
    assert '手元の main も、送った記録に合わせました' in out
    assert sh(work, 'rev-parse', 'HEAD') == sh(env['bare'], 'rev-parse', 'main')
    assert status(env) == ['M  README.md']  # README の stage は残り、出した beta.md は差分なし


def test_next_press_after_further_edit_does_not_lose_it(env, capsys):
    work = env['work']
    edit_beta(env)
    env['state']['on_ask'] = lambda: sh(work, 'add', 'posts/本番/beta.md')
    code, out = go(env, capsys)
    assert code == 0, out
    sh(work, 'reset', '--quiet', '--', 'posts/本番/beta.md')
    append(work / 'posts/本番/beta.md', '\nさらに書き足した文です。\n')
    env['state']['on_ask'] = None
    code, out = go(env, capsys)
    # 手元の変更を上書きしないよう取り込みを断り、index は元のまま（何も stage されていない）
    assert code == 1 and '手元に取り込めませんでした' in out
    assert sh(work, 'diff', '--cached', '--name-only') == '' and sh(work, 'log', '--format=%s', 'main').splitlines() == ['init']
    assert 'さらに書き足した文です。' in (work / 'posts/本番/beta.md').read_text(encoding='utf-8')


# --- 再レビュー: その他 ---

def test_run_url_returned_by_gh_is_used(env, capsys):
    edit_beta(env)
    gh = env['gh']
    # 自分の物に見える別の実行が並んでいても、gh が返した URL の実行を使う
    gh.extra_on_dispatch = [{}]
    code, out = go(env, capsys)
    assert code == 0, out
    assert '実行: https://github.com/suzutomo-organization/my-vault/actions/runs/200' in out


def test_run_url_that_is_not_mine_stops(env, capsys):
    edit_beta(env)
    gh = env['gh']
    gh.extra_on_dispatch = [{'triggering_actor': {'login': 'someone'}}]
    gh.print_url = 'https://github.com/suzutomo-organization/my-vault/actions/runs/201'
    code, out = go(env, capsys)
    assert code == 1 and '自分が手で動かした物に見えません' in out


@pytest.mark.parametrize('broken', ['fetch', 'merge-base'])
def test_push_error_then_origin_moved_and_cannot_tell_is_unknown(env, capsys, monkeypatch, broken):
    seed = env['seed']
    edit_beta(env)
    real = pe.run
    pushed = {'done': False}

    def run(cmd, cwd=None, env=None, text=True):
        if 'push' in cmd and str(seed) not in ' '.join(map(str, cmd)):
            pushed['done'] = True
            sh(seed, 'pull', '--quiet', 'origin', 'main')
            (seed / 'README.md').write_text('# 手順書\n別の変更\n', encoding='utf-8')
            sh(seed, 'commit', '--quiet', '-am', 'docs: 別の変更'); sh(seed, 'push', '--quiet', 'origin', 'main')
            return subprocess.CompletedProcess(cmd, 128, '', 'fatal: the remote end hung up unexpectedly')
        if pushed['done'] and broken in cmd:
            return subprocess.CompletedProcess(cmd, 128, '', 'fatal: unable to access')
        return real(cmd, cwd=cwd, env=env, text=text)

    monkeypatch.setattr(pe, 'run', run)
    code, out = go(env, capsys)
    assert code == 1 and 'GitHub に送れたかどうか分かりません' in out
    assert 'もう一度押さずに' in out and env['gh'].dispatched == 0


def test_new_files_staged_during_confirm_then_next_press_pulls(env, capsys):
    work = env['work']
    (work / 'assets/gamma-shot.webp').write_bytes(b'RIFF-gamma')
    write_post(work, 'gamma', 'ガンマの記事', body='\n![画面](/assets/gamma-shot.webp)\n')
    env['state']['on_ask'] = lambda: sh(work, 'add', 'posts/本番/gamma.md', 'assets/gamma-shot.webp')
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_changed(env) == ['assets/gamma-shot.webp', 'posts/本番/gamma.md'] and 'git add されていたため' in out
    sh(work, 'reset', '--quiet', '--', 'posts/本番/gamma.md', 'assets/gamma-shot.webp')
    assert sorted(status(env)) == ['?? assets/gamma-shot.webp', '?? posts/本番/gamma.md']
    env['state']['on_ask'] = None
    code, out = go(env, capsys)
    assert code == 0, out
    assert '新しい変更を 1 件取り込みました' in out and '直した記事が見つかりません' in out
    assert status(env) == [] and sh(work, 'rev-parse', 'HEAD') == sh(env['bare'], 'rev-parse', 'main')


def test_failed_pull_restores_the_index_lines_it_aligned(env, capsys):
    work = env['work']
    edit_beta(env)
    append(work / 'posts/本番/alpha.md', '\nアルファにも書き足した文です。\n')
    env['state']['on_ask'] = lambda: sh(work, 'add', 'posts/本番/beta.md')
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_changed(env) == ['posts/本番/alpha.md', 'posts/本番/beta.md']
    sh(work, 'reset', '--quiet', '--', 'posts/本番/beta.md')
    append(work / 'posts/本番/beta.md', '\nさらに書き足した文です。\n')  # alpha は GitHub と同じ・beta だけ違う
    env['state']['on_ask'] = None
    code, out = go(env, capsys)
    assert code == 1 and '手元に取り込めませんでした' in out
    assert sh(work, 'diff', '--cached', '--name-only') == ''  # alpha でそろえた index の行も戻っている
    assert sorted(status(env)) == [' M posts/本番/alpha.md', ' M posts/本番/beta.md']
    assert sh(work, 'log', '--format=%s', 'main').splitlines() == ['init']

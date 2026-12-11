"""本番に反映.bat（publish_edits.py）のテスト。

前半は「何を出す・出さない」を選ぶ処理の単体テスト。
後半は一時フォルダに偽の origin（bare リポジトリ）と clone を作り、gh・本番の取得・時刻・y/N を偽物に差し替えて、
1〜7 の流れを通しで試す。本物の GitHub と本番には一度も触らない。
"""
from datetime import datetime
from pathlib import Path
import json
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish_edits as pe

ROOT = Path(__file__).resolve().parents[1]


# ---------- 選ぶ処理 ----------

def test_parse_status_reads_japanese_paths_and_renames():
    raw = ' M posts/本番/a.md\0?? assets/x.webp\0R  posts/本番/new.md\0posts/本番/old.md\0'
    assert pe.parse_status(raw) == [
        (' M', 'posts/本番/a.md', None),
        ('??', 'assets/x.webp', None),
        ('R ', 'posts/本番/new.md', 'posts/本番/old.md'),
    ]


def test_select_picks_live_posts_and_used_images_only():
    live = {'posts/本番/a.md': '![x](/assets/used.webp)\nimage: /assets/ogp.webp',
            'posts/本番/b.md': 'https://ai-navigator.dev/assets/full.webp'}
    entries = [
        (' M', 'posts/本番/a.md', None),
        ('??', 'posts/本番/c.md', None),
        ('??', 'assets/used.webp', None),
        (' M', 'assets/ogp.webp', None),
        ('??', 'assets/full.webp', None),
        ('??', 'assets/gemini-task-excel.webp', None),
        (' M', 'README.md', None),
        ('??', 'posts/_drafts/memo.md', None),
        ('??', 'posts/本番/_memo.md', None),
        ('??', 'assets/used.png', None),
        ('??', 'scratch/a.txt', None),
    ]
    chosen = pe.select(entries, live)
    assert chosen['publish'] == [
        ('posts/本番/a.md', 'changed'), ('posts/本番/c.md', 'new'), ('assets/used.webp', 'new'),
        ('assets/ogp.webp', 'changed'), ('assets/full.webp', 'new'),
    ]
    held = dict(chosen['hold'])
    assert held['assets/gemini-task-excel.webp'] == '本番の原稿から使われていない画像'
    assert set(held) == {'assets/gemini-task-excel.webp', 'README.md', 'posts/_drafts/memo.md',
                         'posts/本番/_memo.md', 'assets/used.png', 'scratch/a.txt'}
    assert chosen['removed_live'] == [] and chosen['unmerged'] == []


def test_select_never_publishes_deletions_and_flags_removed_live_posts():
    entries = [(' D', 'posts/本番/a.md', None), ('D ', 'assets/a.webp', None),
               ('R ', 'posts/本番/b2.md', 'posts/本番/b.md'), ('UU', 'posts/本番/c.md', None)]
    chosen = pe.select(entries, {'posts/本番/b2.md': ''})
    assert chosen['publish'] == [('posts/本番/b2.md', 'new')]
    assert chosen['removed_live'] == ['posts/本番/a.md', 'posts/本番/b.md']
    assert chosen['unmerged'] == ['posts/本番/c.md']


def test_select_ignores_prep_and_nothing_when_clean():
    assert pe.select([], {})['publish'] == []
    chosen = pe.select([('??', 'posts/準備中/x.md', None)], {})
    assert chosen['publish'] == [] and chosen['hold'][0][1] == 'まだ出さない原稿（posts/準備中/）'


def test_pick_snippet_skips_front_matter_and_markup():
    text = '---\ntitle: 題\n---\n## 見出し\n\n- これは **太字** と [リンク](https://x.example/) の入った新しい説明の文です\n![画像](/assets/a.webp)\n'
    lines = set(range(1, 8))
    assert pe.pick_snippet(text, {2}) is None  # 頭の設定だけ
    assert pe.pick_snippet(text, {7}) is None  # 画像の行
    assert pe.pick_snippet(text, lines) == 'の入った新しい説明の文です'


def test_pick_snippet_avoids_text_that_was_already_there():
    old = '---\nslug: s\n---\n' + 'あ' * 70 + '、ここの言葉を少し直した。\n'
    new = '---\nslug: s\n---\n' + 'あ' * 70 + '、ここの言葉を少しだけ直した。\n'
    snippet = pe.pick_snippet(new, {4}, old)
    assert snippet and snippet not in old and snippet in new
    assert pe.pick_snippet(old, {4}, old) is None  # 何も変わっていない行からは選ばない


def test_pick_snippet_found_in_rendered_page(tmp_path):
    import build_articles as builder
    body = '| 項目 | 内容 |\n|---|---|\n| A&B | 「引用」と `code` を含む行の説明です |\n\n段落の一行目で、\n二行目に続く長めの文章を書きました。'
    meta = {'slug': 's', 'title': '題', 'description': 'd', 'eyebrow': 'e', 'answer': 'a', 'checked': '2026-10-01', 'sources': [], 'published': '2026-10-01'}
    page = builder.render_article(meta, body)
    text = '---\nslug: s\n---\n' + body
    for number in range(4, len(text.splitlines()) + 1):
        snippet = pe.pick_snippet(text, {number})
        if snippet:
            assert pe.collapse(snippet) in pe.page_text(page), snippet


def test_commit_message():
    post = lambda slug, kind: {'meta': {'slug': slug}, 'kind': kind}
    assert pe.commit_message([post('a', 'changed'), post('b', 'changed')], []) == 'fix: 記事の手直し（a、b）'
    assert pe.commit_message([post('a', 'new')], []) == 'feat: 記事の公開・手直し（a）'
    assert pe.commit_message([post('a', 'image')], [('assets/x.webp', 'changed')]) == 'fix: 記事の画像の差し替え（a）'


# ---------- 通しの試し（偽の origin・偽の gh・偽の本番） ----------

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


def write_post(work, slug, title, published='2026-10-01', image='', body=''):
    image_line = f'image: {image}\n' if image else ''
    (work / 'posts/本番' / f'{slug}.md').write_text(
        POST.format(slug=slug, title=title, published=published, image=image_line, body=body), encoding='utf-8')


def sh(cwd, *args):
    result = subprocess.run(['git', '-C', str(cwd), '-c', 'core.quotepath=false', *args], capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.fixture
def repo(tmp_path):
    seed = tmp_path / 'seed'
    (seed / 'posts/本番').mkdir(parents=True)
    (seed / 'assets').mkdir()
    for name in ('build_articles.py', 'publish_edits.py', 'about.html', '.gitignore'):
        shutil.copy(ROOT / name, seed / name)
    (seed / 'README.md').write_text('# 手順書\n', encoding='utf-8')
    write_post(seed, 'alpha', 'アルファの記事', image='/assets/alpha-ogp.webp', body='\n![画面](/assets/alpha-shot.webp)\n')
    write_post(seed, 'beta', 'ベータの記事')
    (seed / 'assets/alpha-ogp.webp').write_bytes(b'RIFF-ogp-1')
    (seed / 'assets/alpha-shot.webp').write_bytes(b'RIFF-shot-1')
    sh(tmp_path, 'init', '--quiet', '-b', 'main', str(seed))
    for cwd in (seed,):
        sh(cwd, 'config', 'user.name', 'テスト'); sh(cwd, 'config', 'user.email', 't@example.com')
    sh(seed, 'add', '-A'); sh(seed, 'commit', '--quiet', '-m', 'init')
    bare = tmp_path / 'origin.git'
    sh(tmp_path, 'clone', '--quiet', '--bare', str(seed), str(bare))
    work = tmp_path / 'work'
    sh(tmp_path, 'clone', '--quiet', str(bare), str(work))
    sh(work, 'config', 'user.name', 'テスト'); sh(work, 'config', 'user.email', 't@example.com')
    # 本物の GitHub に向いていないことを最初に確かめる。
    assert Path(sh(work, 'remote', 'get-url', 'origin').strip()).resolve() == bare.resolve()
    return {'work': work, 'bare': bare, 'seed': seed, 'tmp': tmp_path}


def ok(stdout=''):
    return subprocess.CompletedProcess([], 0, stdout, '')


class FakeGH:
    """gh の偽物。配信を動かすと、新しい実行が success で終わり gh-pages が書き換わったことにする。"""

    def __init__(self):
        self.calls = []
        self.morning = True
        self.busy_polls = 0
        self.conclusion = 'success'
        self.update_pages = True
        self.dispatched = 0
        self.on_list = None
        self.runs = [{'databaseId': 100, 'status': 'completed', 'conclusion': 'success',
                      'createdAt': '2026-12-12T00:00:00Z', 'event': 'workflow_run', 'url': 'https://example/run/100'}]
        self.sha, self.date = 'old', '2026-12-12T00:00:30Z'

    def __call__(self, *args):
        self.calls.append(args)
        a = list(args)
        if a[:2] == ['auth', 'status']:
            return ok('Logged in')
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
        if a[:2] == ['run', 'list']:
            if self.on_list:
                self.on_list()
            if self.busy_polls and a[a.index('--workflow') + 1] == 'auto-news.yml':
                self.busy_polls -= 1
                return ok(json.dumps([{'databaseId': 5, 'status': 'in_progress', 'conclusion': None,
                                       'createdAt': '2026-12-12T00:50:00Z', 'event': 'schedule', 'url': 'u'}]))
            return ok(json.dumps(self.runs))
        if a[:2] == ['workflow', 'run']:
            self.dispatched += 1
            self.runs.insert(0, {'databaseId': 200, 'status': 'completed', 'conclusion': self.conclusion,
                                 'createdAt': '2026-12-12T01:30:00Z', 'event': 'workflow_dispatch', 'url': 'https://example/run/200'})
            if self.update_pages:
                self.sha, self.date = 'new', '2026-12-12T01:33:00Z'
            return ok()
        if a[:2] == ['run', 'view']:
            run = self.runs[0]
            return ok(json.dumps({'status': run['status'], 'conclusion': run['conclusion'], 'createdAt': run['createdAt'], 'url': run['url']}))
        raise AssertionError(f'想定していない gh の呼び出し: {args}')


@pytest.fixture
def env(repo, monkeypatch):
    """gh・本番の取得・時刻・y/N・待ちを偽物にする。本番は「手元で作った記事ページ」をそのまま返す。"""
    fake = FakeGH()
    state = {'answer': 'y', 'now': datetime(2026, 12, 12, 10, 30, tzinfo=pe.JST), 'stale': False, 'asked': 0, 'serve': {}}
    work = repo['work']

    def fetch(url):
        path = url.split('ai-navigator.dev/', 1)[1].split('?', 1)[0]
        if path.startswith('articles/'):
            page = work / 'articles' / (path.split('/', 1)[1] + '.html')
            if path.split('/', 1)[1] in state['serve']:
                return 200, state['serve'][path.split('/', 1)[1]], 'text/html'
            if state['stale'] or not page.is_file():
                return 200, '<title>AI Navigator</title>'.encode(), 'text/html'
            return 200, page.read_bytes(), 'text/html'
        return 200, (work / path).read_bytes(), 'image/webp'

    def ask(prompt):
        state['asked'] += 1
        return state['answer']

    monkeypatch.setattr(pe, 'gh', fake)
    monkeypatch.setattr(pe, 'fetch', fetch)
    monkeypatch.setattr(pe, 'ask', ask)
    monkeypatch.setattr(pe, 'sleep', lambda seconds: None)
    monkeypatch.setattr(pe, 'now', lambda: state['now'])
    return {**repo, 'gh': fake, 'state': state}


def go(env, capsys, *extra):
    code = pe.main(['--repo', str(env['work']), *extra])
    return code, capsys.readouterr().out


def origin_log(env):
    return sh(env['bare'], 'log', '--format=%s', 'main').splitlines()


def origin_files(env, rev='main'):
    return set(sh(env['bare'], 'ls-tree', '-r', '--name-only', rev).splitlines())


def test_nothing_changed(env, capsys):
    code, out = go(env, capsys)
    assert code == 0 and '直した記事が見つかりません' in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0 and env['state']['asked'] == 0


def test_live_post_only_goes_to_production(env, capsys):
    work = env['work']
    post = work / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n友也が手で書き足した、新しい説明の段落です。\n', encoding='utf-8')
    (work / 'README.md').write_text('# 手順書\n他の人の書きかけ\n', encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_log(env) == ['fix: 記事の手直し（beta）', 'init']
    changed = sh(env['bare'], 'show', '--name-only', '--format=', 'main').split()
    assert changed == ['posts/本番/beta.md']
    assert 'M README.md' in sh(work, 'status', '--short')  # 他人の変更は残る・add もしない
    assert env['gh'].dispatched == 1
    assert ('workflow', 'run', 'personal-pick.yml', '--repo', 'suzutomo-organization/my-vault', '--ref', 'master') in env['gh'].calls
    assert '本番に出ました' in out and 'https://ai-navigator.dev/articles/beta' in out
    assert '「友也が手で書き足した、新しい説明の段落です。」' in out
    assert 'README.md' in out.split('出さない物')[1]


def test_images_used_by_live_posts_go_with_them(env, capsys):
    work = env['work']
    (work / 'assets/alpha-shot.webp').write_bytes(b'RIFF-shot-2')
    (work / 'assets/alpha-new.webp').write_bytes(b'RIFF-new')
    (work / 'assets/gemini-task-excel.webp').write_bytes(b'RIFF-unused')
    post = work / 'posts/本番/alpha.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n![新しい画面](/assets/alpha-new.webp)\n', encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 0, out
    files = sh(env['bare'], 'show', '--name-only', '--format=', 'main').split()
    assert sorted(files) == ['assets/alpha-new.webp', 'assets/alpha-shot.webp', 'posts/本番/alpha.md']
    assert '?? assets/gemini-task-excel.webp' in sh(work, 'status', '--short', '--untracked-files=all')
    assert 'OK https://ai-navigator.dev/assets/alpha-shot.webp' in out


def test_image_only_change_checks_the_article_using_it(env, capsys):
    (env['work'] / 'assets/alpha-ogp.webp').write_bytes(b'RIFF-ogp-2')
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_log(env)[0] == 'fix: 記事の画像の差し替え（alpha）'
    assert 'OK https://ai-navigator.dev/articles/alpha（題・説明文・先に結論・本文が手元と同じ）' in out


def test_prep_only_publishes_nothing(env, capsys):
    prep = env['work'] / 'posts/準備中'
    prep.mkdir()
    (prep / 'draft.md').write_text((env['work'] / 'posts/本番/beta.md').read_text(encoding='utf-8').replace('slug: beta', 'slug: draft'), encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 0 and '直した記事が見つかりません' in out and 'posts/準備中/draft.md' in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0


def test_readme_only_publishes_nothing(env, capsys):
    (env['work'] / 'README.md').write_text('# 変えた\n', encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 0 and '直した記事が見つかりません' in out and 'README.md' in out
    assert origin_log(env) == ['init'] and 'M README.md' in sh(env['work'], 'status', '--short')


@pytest.mark.parametrize('published', ['', '2027-01-01'])
def test_live_post_that_would_not_go_out_stops(env, capsys, published):
    write_post(env['work'], 'beta', 'ベータの記事', published=published, body='\n書き足した文です。とても長い説明。\n')
    code, out = go(env, capsys)
    assert code == 1 and 'このままでは出せません' in out and 'posts/本番/beta.md' in out
    assert pe.ASK_HELP in out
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
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n![無い](/assets/nothing.webp)\n', encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 1 and '使っている画像 assets/nothing.webp がありません' in out


def test_removed_live_post_stops(env, capsys):
    (env['work'] / 'posts/本番/beta.md').unlink()
    code, out = go(env, capsys)
    assert code == 1 and 'このボタンでは出せません' in out and origin_log(env) == ['init']


def test_answer_no_changes_nothing(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    env['state']['answer'] = 'n'
    code, out = go(env, capsys)
    assert code == 0 and '出すのをやめました' in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0
    assert sh(env['work'], 'log', '--format=%s').splitlines() == ['init']
    assert sh(env['work'], 'diff', '--cached', '--name-only') == ''


def test_fullwidth_y_is_yes(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    env['state']['answer'] = 'ｙ'
    code, out = go(env, capsys)
    assert code == 0 and env['gh'].dispatched == 1


@pytest.mark.parametrize('hour', [0, 3, 5])
def test_early_morning_stops_before_anything(env, capsys, hour):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    env['state']['now'] = datetime(2026, 12, 12, hour, 39, tzinfo=pe.JST)
    code, out = go(env, capsys)
    assert code == 1 and '朝刊の配信（5:00）が終わってから' in out and pe.ASK_HELP not in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0 and env['state']['asked'] == 0


def test_morning_edition_missing_stops(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    env['gh'].morning = False
    code, out = go(env, capsys)
    assert code == 1 and '今日（2026-12-12）の朝刊がまだ本番にありません' in out
    assert origin_log(env) == ['init'] and env['gh'].dispatched == 0


def test_waits_for_running_auto_delivery(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    env['gh'].busy_polls = 3
    code, out = go(env, capsys)
    assert code == 0 and '終わるまで待ちます' in out and env['gh'].dispatched == 1


def test_origin_ahead_is_fast_forwarded(env, capsys):
    seed = env['seed']
    sh(seed, 'remote', 'add', 'origin', str(env['bare']))
    (seed / 'README.md').write_text('# 手順書\n誰かが足した\n', encoding='utf-8')
    sh(seed, 'commit', '--quiet', '-am', 'docs: 誰かの変更'); sh(seed, 'push', '--quiet', 'origin', 'main')
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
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


def test_dry_run_stops_before_commit(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    code, out = go(env, capsys, '--dry-run')
    assert code == 0 and '（試し）ここで止めます' in out and 'https://ai-navigator.dev/articles/beta' in out
    assert env['state']['asked'] == 0 and env['gh'].dispatched == 0
    assert sh(env['work'], 'log', '--format=%s').splitlines() == ['init']


def test_failure_after_push_does_not_revert(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    env['state']['stale'] = True
    code, out = go(env, capsys)
    assert code == 1 and '本番のページに、直した物が出てきません' in out
    assert '記事は GitHub の main に送ってあります' in out and pe.ASK_HELP in out
    assert origin_log(env) == ['fix: 記事の手直し（beta）', 'init']


def test_run_success_but_pages_not_updated_is_failure(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    env['gh'].update_pages = False
    code, out = go(env, capsys)
    assert code == 1 and '本番（gh-pages）が書き換わっていません' in out and 'https://example/run/200' in out


def test_cancelled_run_is_failure(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    env['gh'].conclusion = 'cancelled'
    code, out = go(env, capsys)
    assert code == 1 and '配信が cancelled で終わりました' in out


def test_new_live_post_is_published_with_note(env, capsys):
    write_post(env['work'], 'gamma', 'ガンマの記事', body='\n新しく書いた記事の本文です。読みやすく。\n')
    code, out = go(env, capsys)
    assert code == 0, out
    assert origin_log(env)[0] == 'feat: 記事の公開・手直し（gamma）'
    assert '新しい記事' in out and 'Google への案内' in out


def test_snippets_of_every_real_live_post_are_found_in_its_page(tmp_path):
    # 実際の公開中の原稿の、本文のどの行が足されても、選んだ文が作った記事ページに入っていること。
    import build_articles as builder
    shutil.copytree(ROOT / 'posts/本番', tmp_path / 'posts/本番')
    builder.build(root=tmp_path)
    checked = 0
    for path in sorted((tmp_path / 'posts/本番').glob('*.md')):
        meta, _ = builder.load_post(path)
        page = pe.page_text((tmp_path / 'articles' / f'{meta["slug"]}.html').read_text(encoding='utf-8'))
        text = path.read_text(encoding='utf-8-sig')
        for number in range(1, len(text.splitlines()) + 1):
            snippet = pe.pick_snippet(text, {number})
            if snippet:
                assert pe.collapse(snippet) in page, f'{path.name} {number} 行目: {snippet}'
                checked += 1
    assert checked > 100


def test_old_page_with_same_title_is_not_success(env, capsys):
    # 配信側で記事の生成に失敗して前回の記事に戻された回（題は同じ・本文は直す前）を「出ました」にしない。
    import build_articles as builder
    work = env['work']
    builder.build(root=work)
    env['state']['serve']['beta'] = (work / 'articles/beta.html').read_bytes()
    post = work / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8').replace('ここは元の文章のままです。', 'ここは元の文章のままでした。'), encoding='utf-8')
    code, out = go(env, capsys)
    assert code == 1 and '本文 が手元で作ったものと違います' in out
    assert '記事は GitHub の main に送ってあります' in out


def test_time_check_after_push_does_not_say_nothing_was_sent(env, capsys):
    post = env['work'] / 'posts/本番/beta.md'
    post.write_text(post.read_text(encoding='utf-8') + '\n書き足した文です。とても長い説明。\n', encoding='utf-8')
    env['gh'].on_list = lambda: env['state'].update(now=datetime(2026, 12, 13, 0, 5, tzinfo=pe.JST))
    code, out = go(env, capsys)
    assert code == 1 and '朝刊の配信（5:00）が終わってから' in out
    assert 'まだ何も送っていません' not in out and '記事は GitHub の main に送ってあります' in out
    assert env['gh'].dispatched == 0 and origin_log(env)[0] == 'fix: 記事の手直し（beta）'

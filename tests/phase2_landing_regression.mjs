import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";


const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const appSource = fs.readFileSync(path.join(root, "app.js"), "utf8");
const indexSource = fs.readFileSync(path.join(root, "index.html"), "utf8");
const styleSource = fs.readFileSync(path.join(root, "style.css"), "utf8");
const data = JSON.parse(fs.readFileSync(path.join(root, "articles.json"), "utf8"));

const context = {
  console,
  document: { addEventListener() {} },
  window: {},
};
vm.createContext(context);
vm.runInContext(
  `${appSource}\n;globalThis.__phase2TestApi = { compareArticlesNewestFirst, getLandingContent, landingThumbnail, topBenefitLabel, parseArticleIndex, topArticleItems, renderTopArticleItems, topArticlesMoreLabel };`,
  context,
  { filename: "app.js" },
);

const { getLandingContent, landingThumbnail, topBenefitLabel, parseArticleIndex, topArticleItems, renderTopArticleItems, topArticlesMoreLabel } = context.__phase2TestApi;
const expected = getLandingContent(data.articles, data.categories);

// 入力順を反転しても、トップのカテゴリ順が変わらないことを保証する。
const shuffled = getLandingContent([...data.articles].reverse(), data.categories);
assert.deepEqual(
  Array.from(shuffled.topCategories, category => category.id),
  Array.from(expected.topCategories, category => category.id),
);

// 「最近のリリース」はトップから外した（2026-11-29）。リリースノートのページとフッターのリンクは残す。
assert.equal(expected.recentReleases, undefined);
assert.doesNotMatch(indexSource, /id=["']top-recent-releases["']|最近のリリース/);

// 記事の欄は build_articles.py が articles/index.html に埋めた一覧を読む。
const indexPage = rows => `<main><a class="article-card" href="/articles/x"></a><script type="application/json" id="article-index-data">${JSON.stringify(rows)}</script></main>`;
const articleRows = [
  { slug: "old", title: "古い記事", description: "説明A", eyebrow: "AI実録", published: "2026-10-31", checked: "2026-10-27" },
  { slug: "new-b", title: "新しい記事B", description: "説明<B>", eyebrow: "", published: "2026-11-25", checked: "2026-11-20" },
  { slug: "new-a", title: "新しい記事A", description: "", eyebrow: "AI実録", published: "2026-11-25", checked: "2026-11-24" },
  { slug: "Bad Slug", title: "壊れた行", published: "2026-11-26" },
  { slug: "no-date", title: "日付なし", published: "" },
];
const slugsOf = html => Array.from(topArticleItems(parseArticleIndex(html)), row => row.slug);
// 公開日の新しい順。同じ日は確認日の新しい順。入力順に依らない。
assert.deepEqual(slugsOf(indexPage(articleRows)), ["new-a", "new-b", "old"]);
assert.deepEqual(slugsOf(indexPage([...articleRows].reverse())), ["new-a", "new-b", "old"]);
assert.equal(topArticleItems(Array.from({ length: 9 }, (_, i) => ({ slug: `a${i}`, title: "t", published: "2026-11-01" }))).length, 6);
// 本番は無いパスにも TOP の HTML を 200 で返す。目印が無い・壊れている時は0本（欄を隠す）。
assert.equal(parseArticleIndex(indexSource).length, 0);
assert.equal(parseArticleIndex('<script type="application/json" id="article-index-data">{broken</script>').length, 0);
assert.equal(parseArticleIndex('<script type="application/json" id="article-index-data">{"a":1}</script>').length, 0);
const articleHtml = renderTopArticleItems(topArticleItems(parseArticleIndex(indexPage(articleRows))));
assert.match(articleHtml, /href="\/articles\/new-a"/);
assert.match(articleHtml, /説明&lt;B&gt;/);
assert.match(articleHtml, /<time datetime="2026-11-25">公開 2026\.11\.25<\/time>/);
assert.doesNotMatch(articleHtml, /target="_blank"/);
// official と other を除く全カテゴリを出す（実データは7種）。
assert.ok(expected.topCategories.length >= 5 && expected.topCategories.length <= 9, `topCategories should be 6-9, got ${expected.topCategories.length}`);
assert.match(landingThumbnail({ thumbnail: "" }, "test-thumb"), /top-thumb-placeholder/);

assert.deepEqual([
  "productivity", "strategy", "sales-marketing", "back-office", "info-mgmt",
  "side-business", "ai-tech", "official", "other",
].map(category => topBenefitLabel({ category })), [
  "【仕事が速くなる】", "【経営の判断材料】", "【売上につながる】", "【事務が楽になる】", "【情報整理に効く】",
  "【個人で稼ぐ】", "【新しい道具】", "【道具の更新】", "【今週の話題】",
]);
assert.equal(topBenefitLabel({ category: "unknown" }), "【今週の話題】");

// Phase 2の静的構造と、Phase 4で追加した統計更新契約。
for (const id of [
  "landing-main",
  "top-new-arrivals",
  "top-new-arrivals-articles",
  "top-category-tiles",
  "top-articles",
  "top-articles-list",
  "site-footer",
]) {
  assert.equal((indexSource.match(new RegExp(`id=["']${id}["']`, "g")) || []).length, 1, `${id} must exist exactly once`);
}
assert.equal((indexSource.match(/<footer\b/gi) || []).length, 1);
// TOP_STATS_COUNT はサイト説明バーの記事数。指標バーと同じ実測値を維持する。
for (const marker of ["TOP_STATS_BAR", "TOP_STATS_COUNT", "JSON_LD"]) {
  assert.equal((indexSource.match(new RegExp(`<!-- ${marker}:start -->`, "g")) || []).length, 1);
  assert.equal((indexSource.match(new RegExp(`<!-- ${marker}:end -->`, "g")) || []).length, 1);
}
// 旧トップヒーローとPICK固定枠は、朝刊カードと新着を主役にする新デザインで置き換えた。
assert.match(indexSource, /<section id="top-morning-edition" class="top-morning-edition"/);
const newArrivalsSection = indexSource.match(/<section id="top-new-arrivals"[\s\S]*?<\/section>/)?.[0] || "";
assert.match(newArrivalsSection, /aria-labelledby="new-arrivals-title"[^>]*hidden/);
assert.match(newArrivalsSection, /<h2 id="new-arrivals-title">新着<\/h2>/);
assert.match(newArrivalsSection, /id="top-new-arrivals-meta"/);
assert.match(newArrivalsSection, /id="top-new-arrivals-articles" class="top-pickup"/);
assert.match(newArrivalsSection, /href="\/news">すべて見る →<\/a>/);
assert.doesNotMatch(indexSource, /id=["']top-pickup["']/);
assert.doesNotMatch(indexSource, /id=["']top-latest-news["']/);
const morningAt = indexSource.indexOf('id="top-morning-edition"');
const newArrivalsAt = indexSource.indexOf('id="top-new-arrivals"');
const layoutAt = indexSource.indexOf('class="top-editorial-layout"');
const statsAt = indexSource.indexOf('class="top-stats-bar"');
assert.ok(morningAt < newArrivalsAt && newArrivalsAt < layoutAt && layoutAt < statsAt, "top order must place new arrivals after the morning edition and before the remaining sections");
// 記事の欄は検索の入口なので、案内のすぐ下・朝刊の上に置く（2026-12-05）。記事が読めるまで隠しておく。
const introAt = indexSource.indexOf('class="top-intro"');
const articlesAt = indexSource.indexOf('id="top-articles"');
assert.ok(introAt < articlesAt && articlesAt < morningAt, "articles section must sit between the intro and the morning edition");
assert.match(indexSource, /<section id="top-articles"[^>]*hidden>/);
// SNS から TOP に来た人がニュースへ迷わず行けるよう、案内の行に朝刊（同じページ）と最新ニュースへのリンクを置く（2026-12-05）。
const introSection = indexSource.match(/<section class="top-intro"[\s\S]*?<\/section>/)?.[0] || "";
assert.match(introSection, /<a href="#top-morning-edition">今日の朝刊 ↓<\/a>/);
assert.match(introSection, /<a href="\/news">最新ニュース →<\/a>/);
assert.match(introSection, /<a href="\/about">このサイトについて<\/a>/);
assert.match(styleSource, /#top-morning-edition\s*\{[^}]*scroll-margin-top:\s*calc\(var\(--header-h\)/, "the morning edition must not hide under the fixed header after the jump");
assert.match(indexSource, /href="\/articles\/">すべて見る →/);
// 記事を読み終えた人向けに、最後の記事の下・朝刊の手前にも一覧へのボタンを置く（2026-12-10 友也）。
// 見出し下の「すべて見る →」は残す。本数は TOP に出す6本ではなく一覧の全部。
const articlesSection = indexSource.match(/<section id="top-articles"[\s\S]*?<\/section>/)?.[0] || "";
assert.match(articlesSection, /<a id="top-articles-more" class="top-action top-action-subtle top-articles-more" href="\/articles\/">/);
assert.ok(articlesSection.indexOf('id="top-articles-list"') < articlesSection.indexOf('id="top-articles-more"'), "the more button must come after the article list");
assert.ok(indexSource.indexOf('id="top-articles-more"') < morningAt, "the more button must sit before the morning edition");
assert.ok(appSource.includes(`getOptionalById("top-articles-list"), getOptionalById("top-articles-more"))`), "renderTopArticles must receive the more button");
const nineRows = Array.from({ length: 9 }, (_, i) => ({ slug: `a${i}`, title: "t", published: "2026-11-01" }));
assert.equal(topArticlesMoreLabel(parseArticleIndex(indexPage(nineRows)).length), "記事をすべて見る（9本）→");
assert.equal(topArticlesMoreLabel(0), "記事をすべて見る →");
assert.match(styleSource, /#top-articles \.top-articles-more\s*\{[^}]*width:\s*100%;/);
assert.doesNotMatch(indexSource, /<h2 id="latest-news-title">最新のAIニュース<\/h2>/);
const footer = indexSource.match(/<footer\b[^>]*>(.*?)<\/footer>/s)?.[1] || "";
assert.match(footer, />このサイトの作り方<\/a>/);
// キャッチと TOP の記事欄の言葉（2026-12-06 友也が Cockpit で選んだ）。
// 記事欄の名前は 2026-12-07 に「AIと仕事の道具ガイド」へ広げた（仕事の道具の困りごとの記事も入るため）。
const tagline = "AIを仕事で使いこなすための情報マガジン";
assert.match(indexSource, new RegExp(`<span id="logo-tagline">${tagline}</span>`));
assert.match(footer, new RegExp(`<p>${tagline}</p>`));
assert.match(indexSource, /<h2 id="top-articles-title">AIと仕事の道具ガイド<\/h2>/);
assert.match(indexSource, /<p class="top-articles-subtitle">実際に仕事で使って分かった、AIと仕事の道具の使い方・困った時の直し方<\/p>/);
for (const page of ["index.html", "news.html", "official.html", "about.html", "privacy.html"]) {
  const source = fs.readFileSync(path.join(root, page), "utf8");
  const body = source.slice(source.indexOf("<body"));
  assert.match(body, new RegExp(`id="logo-tagline">${tagline}<`), `${page} must show the new tagline next to the logo`);
  assert.doesNotMatch(body, /AIニュースを、現場の言葉に。/, `${page} must not show the old tagline on screen`);
}
assert.match(styleSource, /\.top-morning-edition\s*\{/);
assert.match(styleSource, /\.top-pickup-card\s*\{/);
assert.match(styleSource, /@media \(max-width: 768px\)[\s\S]*?\.top-pickup-card \{[^}]*grid-template-columns: 104px minmax\(0, 1fr\)/);
assert.doesNotMatch(indexSource, /TOP_STATS_GRID/);
assert.doesNotMatch(indexSource, /top-number-grid/);
assert.equal((indexSource.match(/id=["']top-github-trending["']/g) || []).length, 1);

console.log(JSON.stringify({
  topCategories: expected.topCategories.map(category => category.id),
}, null, 2));

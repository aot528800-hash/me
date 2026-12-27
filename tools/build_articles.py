#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 assets/articles.html 的文章模板生成独立静态文章页、sitemap 与 robots。

设计原则：
1. assets/articles.html 中的 <template data-art="..."> 是唯一内容源，不在别处维护正文；
   index.html 提供页面外壳与自动生成的轻量文章索引，无运行时整库请求；
2. 生成页仍是完整站点副本，只改 head 元信息、默认路由与正文占位，
   这样 CSS / 灯箱 / 导航全部复用，不引入第二套样式；
3. 生成页地址为 /me/blog/<slug>/，每页有独立 title、description、OG、canonical，
   解决 hash 路由在微信转发与搜索引擎中只显示首页卡片的问题。
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SRC = BASE / "index.html"
ARTICLES_SRC = BASE / "assets" / "articles.html"
OUT = BASE / "blog"
SITE = "https://aot528800-hash.github.io/me"

# 注释里的示例模板，不是真文章
FAKE_SLUGS = {"唯一英文短名", "slug"}


def esc(value: str) -> str:
    """属性转义，避免标题/摘要中的引号破坏 HTML。"""
    return html.escape(value, quote=True)


def iso_date(value: str) -> str:
    """把 2026.11.15 转成 2026-11-15，用于 JSON-LD 与 sitemap。"""
    parts = value.split(".")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return "-".join(p.zfill(2) if i else p for i, p in enumerate(parts))
    return ""


def load_posts(source: str):
    """解析所有文章模板，返回按出现顺序排列的字典列表。"""
    posts = []
    seen = set()
    pattern = re.compile(r"<template\s+([^>]*)>(.*?)</template>", re.S)
    for attrs, body in pattern.findall(source):
        data = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
        slug = data.get("data-art", "")
        if not slug or slug in FAKE_SLUGS:
            continue
        if not re.fullmatch(r"[A-Za-z0-9_-]+", slug) or slug in seen:
            raise SystemExit(f"文章短名不合法或重复: {slug!r}")
        seen.add(slug)
        posts.append(
            {
                "slug": slug,
                "topic": data.get("data-topic", ""),
                "title": data.get("data-title", ""),
                "date": data.get("data-date", ""),
                "desc": data.get("data-desc", ""),
                "body": body.strip(),
            }
        )
    return posts


def first_image(body: str, fallback: str) -> str:
    """优先用文章首图做 OG 图，没有则用站点统一分享图。"""
    match = re.search(r'<img[^>]+src="assets/([^"]+)"', body)
    if match:
        return f"{SITE}/assets/{match.group(1)}"
    return fallback


def stamp_index(source: str, posts: list[dict]) -> str:
    """构建可直接访问的博客索引。不运行 JS 也能发现文章。"""
    years = sorted({p["date"][:4] for p in posts if p["date"]})
    count = f"{len(posts)} 篇 · {years[0]} – {years[-1]}" if years else f"{len(posts)} 篇"
    source = re.sub(r'(<p class="blog-count num" id="blog-count">).*?(</p>)',
                    lambda m: m[1] + esc(count) + m[2], source, count=1, flags=re.S)
    rows = []
    previous = None
    for post in posts:
        year = post["date"][:4]
        if year != previous:
            rows.append(f'<div class="blog-year num">{esc(year)}</div>')
            previous = year
        slug = esc(post["slug"])
        rows.append(f'<a class="blog-row" data-slug="{slug}" data-permalink="blog/{slug}/" href="blog/{slug}/">'
                    f'<span class="blog-meta"><span class="num">{esc(post["date"][5:])}</span></span>'
                    f'<h2 class="blog-title">{esc(post["title"])}</h2>'
                    f'<span class="blog-desc">{esc(post["desc"])}</span></a>')
    return re.sub(r'<!-- BLOG_INDEX_START -->.*?<!-- BLOG_INDEX_END -->',
                  lambda _: '<!-- BLOG_INDEX_START -->\n' + '\n'.join(rows) + '\n<!-- BLOG_INDEX_END -->',
                  source, count=1, flags=re.S)


def add_heading_ids(body: str) -> tuple[str, str]:
    """长文目录用独立锚点，不改变原文。已有 id 保留。"""
    matches = list(re.finditer(r'<h2(?:\s[^>]*)?>.*?</h2>', body, re.S))
    if len(matches) < 6:
        return body, ""
    entries = []
    def heading(m):
        text = m[0]
        found = re.search(r'\bid="([^"]+)"', text.partition(">")[0])
        ident = found[1] if found else f"chapter-{len(entries)+1}"
        title = html.unescape(re.sub(r"<[^>]*>", "", text))
        entries.append(f'<li><a href="#{esc(ident)}">{esc(title)}</a></li>')
        return text if found else text.replace("<h2", f'<h2 id="{ident}"', 1)
    body = re.sub(r'<h2(?:\s[^>]*)?>.*?</h2>', heading, body, flags=re.S)
    toc = '<nav class="article-toc" aria-label="本文目录"><details><summary>本文目录</summary><ol>' + ''.join(entries) + '</ol></details></nav>'
    return body, toc


def build_page(source: str, post: dict, posts: list[dict]) -> str:
    """把通用站点副本改造成某一篇文章的独立页面。"""
    page = source
    slug = post["slug"]
    url = f"{SITE}/blog/{slug}/"
    title = post["title"]
    desc = post["desc"]
    image = first_image(post["body"], f"{SITE}/assets/og-home.png")
    date_iso = iso_date(post["date"])

    # 1. 根标签加默认路由：生成页不带 # 也能直接落到文章视图
    page = page.replace(
        '<html lang="zh-CN" data-route="/">',
        f'<html lang="zh-CN" data-route="/post" '
        f'data-default-route="/post" data-default-slug="{esc(slug)}">',
        1,
    )

    # 2. head 元信息：标题、描述、OG、canonical、结构化数据全部文章级
    page = page.replace(
        "<title>Chew Teck Wai</title>",
        f"<title>{esc(title)} — Chew Teck Wai</title>",
        1,
    )
    page = re.sub(
        r'<meta name="description" content="[^"]*">',
        f'<meta name="description" content="{esc(desc)}">',
        page,
        count=1,
    )
    page = re.sub(
        r'(<meta property="og:title" content=")[^"]*(">)',
        lambda m: m.group(1) + esc(title) + m.group(2),
        page,
        count=1,
    )
    page = re.sub(
        r'(<meta property="og:description" content=")[^"]*(">)',
        lambda m: m.group(1) + esc(desc) + m.group(2),
        page,
        count=1,
    )
    page = re.sub(
        r'(<meta property="og:url" content=")[^"]*(">)',
        lambda m: m.group(1) + url + m.group(2),
        page,
        count=1,
    )
    page = re.sub(
        r'(<meta property="og:image" content=")[^"]*(">)',
        lambda m: m.group(1) + image + m.group(2),
        page,
        count=1,
    )
    page = re.sub(
        r'(<link rel="canonical" href=")[^"]*(">)',
        lambda m: m.group(1) + url + m.group(2),
        page,
        count=1,
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": title,
        "description": desc,
        "datePublished": date_iso,
        "author": {"@type": "Person", "name": "Chew Teck Wai"},
    }
    page = re.sub(
        r'<script type="application/ld\+json">.*?</script>',
        '<script type="application/ld+json">'
        + json.dumps(ld, ensure_ascii=False)
        + "</script>",
        page,
        count=1,
        flags=re.S,
    )

    # 3. 正文落位：写入真实文章，并打 data-slug 防止脚本二次渲染覆盖
    page = page.replace(
        '<h1 class="h1" id="post-h1">文章</h1>',
        f'<h1 class="h1" id="post-h1">{esc(title)}</h1>',
        1,
    )
    page = page.replace(
        '<p class="post-lede" id="post-lede"></p>',
        f'<p class="post-lede" id="post-lede">{esc(desc)}</p>',
        1,
    )
    plain = html.unescape(re.sub(r"<[^>]*>", "", post["body"]))
    chars = len(re.sub(r"\s+", "", plain))
    minutes = max(1, (chars + 200) // 400)
    meta_text = f'{post["date"]} · {chars:,} 字 · 约 {minutes} 分钟'
    body, toc = add_heading_ids(post["body"])
    # 横向滚动的表格/代码块可由键盘聚焦；静态模式同样可用。
    body = re.sub(r'<(pre|table)(?=[\s>])(?![^>]*\btabindex=)', r'<\1 tabindex="0"', body)
    page = page.replace(
        '<p class="post-meta" id="post-meta"></p>',
        f'<p class="post-meta" id="post-meta">{esc(meta_text)}</p>',
        1,
    )
    page = page.replace(
        '<div class="post-body" id="post-body"></div>',
        toc + f'<div class="post-body" id="post-body" data-slug="{esc(slug)}">'
        f'{body}</div>',
        1,
    )
    page = page.replace(
        '<span id="post-foot-note"></span>',
        f'<span id="post-foot-note">{esc(post["date"])}</span>',
        1,
    )

    others = [p for p in posts if p["slug"] != slug]
    related = ([p for p in others if p["topic"] == post["topic"]]
               + [p for p in others if p["topic"] != post["topic"]])[:2]
    links = "".join(
        f'<li><a class="post-more-link" href="blog/{esc(p["slug"])}/">'
        f'<span class="post-more-title">{esc(p["title"])}</span>'
        f'<span class="post-more-date num">{esc(p["date"][:7])}</span></a></li>'
        for p in related)
    if links:
        page = page.replace('id="post-more" hidden', 'id="post-more"')
        page = page.replace('<ol class="post-more-list" id="post-more-list"></ol>',
                            f'<ol class="post-more-list" id="post-more-list">{links}</ol>')
    page = page.replace('class="view is-active" data-view="/"', 'class="view" data-view="/"', 1)
    page = page.replace('class="view" data-view="/post"', 'class="view is-active" data-view="/post"', 1)

    # 4. 两层子目录使用相对资源路径，支持仓库更名或本地预览。
    page = page.replace('src="assets/', 'src="../../assets/')
    page = page.replace('srcset="assets/', 'srcset="../../assets/')
    page = re.sub(r"(,\s*)assets/", r"\1../../assets/", page)
    page = page.replace('href="assets/', 'href="../../assets/')
    page = page.replace('href="blog/', 'href="../../blog/')
    # 5. 永久文章链接、原有 hash 导航与联系人入口保持有效。
    for route in ('/', '/story', '/football', '/blog', '/tips', '/contact'):
        link = '../../' if route == '/' else '../../#' + route
        page = page.replace('href="#' + route + '"', 'href="' + link + '"')
    return page


def build_sitemap(posts: list[dict]) -> str:
    """站点地图：首页 + 全部文章独立页。"""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        f"  <url><loc>{SITE}/</loc></url>",
    ]
    for post in posts:
        lastmod = iso_date(post["date"])
        loc = f"{SITE}/blog/{post['slug']}/"
        if lastmod:
            lines.append(
                f"  <url><loc>{loc}</loc><lastmod>{lastmod}</lastmod></url>"
            )
        else:
            lines.append(f"  <url><loc>{loc}</loc></url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def asset_version(name: str) -> str:
    """用资产内容指纹做缓存失效参数，改了就变，不用手记版本号。"""
    return hashlib.md5((BASE / "assets" / name).read_bytes()).hexdigest()[:8]


def stamp_assets(source: str, write: bool) -> str:
    """把 CSS/JS 的 ?v= 统一成当前指纹；check 模式只算不落盘。"""
    pairs = (
        (r"assets/site\.css(?:\?v=[0-9a-z]+)?", f"assets/site.css?v={asset_version('site.css')}"),
        (r"assets/site\.js(?:\?v=[0-9a-z]+)?", f"assets/site.js?v={asset_version('site.js')}"),
    )
    stamped = source
    for pattern, repl in pairs:
        stamped = re.sub(pattern, repl, stamped)
    if write and stamped != source:
        SRC.write_text(stamped, encoding="utf-8")
    return stamped


def strip_ver(text: str) -> str:
    """比对时忽略版本戳，否则每次指纹变化都会被当成正文差异。"""
    return re.sub(r"\?v=[0-9a-z]+", "", text)


def main() -> None:
    check = "--check" in sys.argv
    source = stamp_assets(SRC.read_text(encoding="utf-8"), write=not check)
    posts = load_posts(ARTICLES_SRC.read_text(encoding="utf-8"))
    if not posts:
        raise SystemExit("未解析到任何文章，构建终止")

    stamped = stamp_index(source, posts)
    OUT.mkdir(parents=True, exist_ok=True)
    stale = []
    if check and (stamped != SRC.read_text(encoding="utf-8")):
        stale.append("index.html (静态文章索引/资产版本)")
    if not check:
        SRC.write_text(stamped, encoding="utf-8")
    source = stamped
    for post in posts:
        target = OUT / post["slug"] / "index.html"
        content = build_page(source, post, posts)
        if check:
            actual = target.read_text(encoding="utf-8") if target.exists() else ""
            if strip_ver(actual) != strip_ver(content):
                stale.append(str(target.relative_to(BASE)))
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            print(f"生成 {target.relative_to(BASE)}")

    sitemap = build_sitemap(posts)
    robots = f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n"

    if check:
        for name, content in (("sitemap.xml", sitemap), ("robots.txt", robots)):
            path = BASE / name
            actual = path.read_text(encoding="utf-8") if path.exists() else ""
            if actual != content:
                stale.append(name)
        if stale:
            print("以下产物与 index.html 不同步，请运行 python tools/build_articles.py：")
            for item in stale:
                print(" -", item)
            raise SystemExit(1)
        print(f"全部同步：{len(posts)} 篇文章 + sitemap + robots")
        return

    (BASE / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (BASE / "robots.txt").write_text(robots, encoding="utf-8")
    print(f"完成：{len(posts)} 篇文章，sitemap.xml，robots.txt")


if __name__ == "__main__":
    main()

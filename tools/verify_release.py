#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""个人站发稿全链路验证（可重复运行，标准库零依赖）。

用法：
  python tools/verify_release.py --slug six-prompts-workflow --live
  python tools/verify_release.py --slug six-prompts-workflow --live --prompts-source "G:\\...\\Claude高效协作-6组通用提示词-2026-12-30.md"
  python tools/verify_release.py --clean

复用现有工具：tools/build_articles.py --check、tools/check_site.py、node --check、privacy-check.yml 扫描口径。
证据默认写入 qa_evidence/（已在 .gitignore 中忽略，不会随站点发布），--clean 仅清理该目录下本脚本生成的报告。
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
SITE = "https://aot528800-hash.github.io/me"
EVIDENCE_DIR = BASE / "qa_evidence"
TOPICS = {"investment", "ai", "learning", "thinking"}
BANNED_SITE = ["追寻内心的声音", "听从内心的召唤", "跳出舒适区", "人生不设限", "破茧",
               "感恩", "体制内外", "稳定", "资深", "热爱", "赋能", "使命", "找到了自己"]
BANNED_HUMANIZE = ["赋能", "抓手", "闭环", "底层逻辑", "赛道", "心智", "沉淀", "对齐",
                   "拉通", "打通", "战略性", "结构性", "系统性", "隐性", "深层",
                   "全面", "精准", "重大", "严重", "我判断", "百分之", "——", "!" , "！"]
WHITELIST = {"p", "h2", "h3", "blockquote", "ul", "ol", "li", "hr", "strong", "em",
             "a", "img", "code", "pre", "table", "thead", "tbody", "tr", "th", "td",
             "figure", "figcaption", "svg", "rect", "line", "text"}

results: list[dict] = []


def record(name: str, status: str, detail: str = "") -> None:
    results.append({"item": name, "status": status, "detail": detail})
    print(f"[{status}] {name}" + (f" — {detail}" if detail else ""), flush=True)


def run_cmd(cmd: list[str], expect: str | None = None) -> tuple[bool, str]:
    try:
        p = subprocess.run(cmd, cwd=BASE, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        out = (p.stdout + p.stderr).strip()
        ok = p.returncode == 0 and (expect is None or expect in out)
        return ok, out
    except Exception as e:
        return False, str(e)


def fetch(url: str, timeout: int = 25) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "WorkBuddy-verify/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def check_local_build() -> None:
    ok, out = run_cmd([sys.executable, "tools/build_articles.py", "--check"], "全部同步：")
    record("构建产物一致性", "PASS" if ok else "FAIL", out.replace("\n", " | ")[:300])


def check_site_static() -> None:
    ok, out = run_cmd([sys.executable, "tools/check_site.py"], "通过：")
    record("静态链接/锚点/SEO", "PASS" if ok else "FAIL", out.replace("\n", " | ")[:300])


def check_js() -> None:
    try:
        subprocess.run(["node", "--version"], capture_output=True, check=True, timeout=15)
    except Exception:
        record("JS 语法", "SKIP", "本机无 node")
        return
    ok, out = run_cmd(["node", "--check", "assets/site.js"])
    record("JS 语法", "PASS" if ok else "FAIL", out[:200])


def check_privacy() -> None:
    patterns = {
        "手机号": re.compile(r"(?<![0-9.])1[3-9][0-9]{9}(?![0-9])"),
        "身份证": re.compile(r"(?<![0-9])[0-9]{17}[0-9Xx](?![0-9A-Za-z])"),
        "密钥": re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    }
    exts = {".html", ".js", ".json", ".md", ".css", ".yml", ".txt", ".py"}
    hits: list[str] = []
    for path in BASE.rglob("*"):
        rel = path.relative_to(BASE)
        if not path.is_file() or path.suffix.lower() not in exts:
            continue
        if any(part in {".git", "qa_evidence"} for part in rel.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for label, pat in patterns.items():
            if pat.search(text):
                hits.append(f"{label}:{rel}")
    record("隐私与密钥扫描", "PASS" if not hits else "FAIL", "0 命中" if not hits else "; ".join(hits[:10]))


def check_article(slug: str, prompts_source: str | None) -> None:
    src = (BASE / "assets" / "articles.html").read_text(encoding="utf-8")
    body = None
    attrs = {}
    for a, b in re.findall(r"<template\s+([^>]*)>(.*?)</template>", src, re.S):
        d = dict(re.findall(r'([\w-]+)="([^"]*)"', a))
        if d.get("data-art") == slug:
            attrs, body = d, b.strip()
            break
    if body is None:
        record("文章模板存在", "FAIL", slug)
        return
    required = ["data-art", "data-topic", "data-title", "data-date", "data-desc"]
    ok = all(attrs.get(k) for k in required) and attrs.get("data-topic") in TOPICS and len(attrs.get("data-desc", "")) <= 40
    record("五属性与分类/摘要", "PASS" if ok else "FAIL", f"topic={attrs.get('data-topic')}, desc_len={len(attrs.get('data-desc',''))}")

    tags = {t.lower() for t in re.findall(r"<([A-Za-z][A-Za-z0-9]*)[\s>/]", body)}
    bad_tags = tags - WHITELIST
    bad_inline = bool(re.search(r'style\s*=|<\s*script\b', body, re.I))
    offsite = bool(re.search(r'<(?:img|iframe)[^>]+https?://', body, re.I))
    ok = not bad_tags and not bad_inline and not offsite
    record("HTML 白名单与无内联样式/站外图", "PASS" if ok else "FAIL",
           "0 违规" if ok else f"tags={bad_tags}, inline={bad_inline}, offsite={offsite}")

    code_blocks = re.findall(r"<pre[^>]*><code>(.*?)</code></pre>", body, re.S)
    prose = re.sub(r"<pre[^>]*>.*?</code></pre>", "", body, flags=re.S)
    prose_plain = html.unescape(re.sub(r"<[^>]+>", "", prose))
    banned = [w for w in BANNED_SITE + BANNED_HUMANIZE if w in prose_plain]
    # 半角标点仅检查中文字符紧邻的半角逗号/分号/冒号
    if re.search(r"[\u4e00-\u9fff][,;:]", prose_plain):
        banned.append("中文旁半角标点")
    record("禁词与去 AI 味禁令", "PASS" if not banned else "FAIL", "0 命中" if not banned else ", ".join(dict.fromkeys(banned)))

    svgs = re.findall(r'<svg\b[^>]*>', body)
    svg_ok = all(('role="img"' in s and 'aria-label="' in s and 'class="art-fig"' in s) for s in svgs)
    record("内联 SVG 可访问性", "PASS" if not svgs or svg_ok else "FAIL", f"{len(svgs)} 张")
    record("代码块数量", "PASS", f"{len(code_blocks)} 个")

    if prompts_source:
        p = Path(prompts_source)
        if not p.exists():
            record("提示词原文逐字核对", "FAIL", f"源文件不存在: {p}")
            return
        src_text = p.read_text(encoding="utf-8")
        expected = [x.strip() for x in re.findall(r"```text\n(.*?)\n```", src_text, re.S)]
        advice = "\n".join(l for l in src_text.splitlines() if l.startswith("- "))
        if advice:
            expected.append(advice)
        actual = [html.unescape(x).strip() for x in code_blocks]
        good = len(expected) == 7 and all(e == a for e, a in zip(expected, actual))
        record("六组提示词与使用建议逐字一致", "PASS" if good else "FAIL", f"expected={len(expected)} actual={len(actual)}")


def check_live(slug: str, wait: int) -> None:
    url = f"{SITE}/blog/{slug}/"
    status, page = 0, ""
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        status, page = fetch(url)
        if status == 200:
            break
        time.sleep(5)
    record("线上文章页 HTTP 200", "PASS" if status == 200 else "FAIL", f"{status} {url}")

    title = re.findall(r"<title>.*?</title>", page)
    og = re.findall(r'<meta[^>]+property="og:title"[^>]*>', page)
    canon = re.findall(r'<link[^>]+rel="canonical"[^>]*>', page)
    ok = bool(title and og and canon and slug in canon[0] and re.search(r"<title>.+? — ", title[0]))
    record("文章级 title/og:title/canonical", "PASS" if ok else "FAIL", (title or [""])[0][:80])

    st, sitemap = fetch(f"{SITE}/sitemap.xml")
    record("sitemap 含新 URL", "PASS" if st == 200 and f"blog/{slug}/" in sitemap else "FAIL", f"HTTP {st}")

    st, articles = fetch(f"{SITE}/assets/articles.html")
    slugs = re.findall(r'data-art="([^"]+)"', articles) if st == 200 else []
    record("线上文章源含新模板且置顶", "PASS" if slugs and slugs[0] == slug else "FAIL", f"首条={slugs[:2]}")

    st, home = fetch(f"{SITE}/")
    block = re.search(r"<!-- BLOG_INDEX_START -->(.*?)<!-- BLOG_INDEX_END -->", home, re.S)
    first = re.findall(r'data-slug="([^"]+)"', block.group(1))[:1] if block else []
    record("首页列表首条", "PASS" if first == [slug] else "FAIL", f"首条={first}")

    # 线上静态资源抽样
    assets = ["/assets/site.css", "/assets/site.js", "/assets/og-home.png"]
    bad = [a for a in assets if fetch(SITE + a)[0] != 200]
    record("线上静态资源抽样", "PASS" if not bad else "FAIL", "3/3 200" if not bad else ", ".join(bad))


def save_evidence(ev_dir: Path, args: argparse.Namespace) -> tuple[Path, Path]:
    ev_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    payload = {
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "repo": str(BASE),
        "args": vars(args),
        "summary": {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "FAIL", "SKIP")},
        "results": results,
    }
    jf = ev_dir / f"verify_{stamp}.json"
    tf = ev_dir / f"verify_{stamp}.txt"
    jf.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tf.write_text("\n".join(f"[{r['status']}] {r['item']} — {r['detail']}" for r in results) + "\n", encoding="utf-8")
    return jf, tf


def clean_evidence(ev_dir: Path) -> None:
    if not ev_dir.exists():
        print("无需清理：证据目录不存在")
        return
    files = [p for p in ev_dir.glob("verify_*.json")] + [p for p in ev_dir.glob("verify_*.txt")]
    for p in files:
        p.unlink()
    print(f"已清理 {len(files)} 个验证报告；目录保留：{ev_dir}")


def main() -> None:
    ap = argparse.ArgumentParser(description="个人站发稿全链路验证")
    ap.add_argument("--slug", default="", help="要核对的文章短名；省略则跳过单篇内容核验")
    ap.add_argument("--live", action="store_true", help="核验线上页面与元信息")
    ap.add_argument("--wait", type=int, default=60, help="等待 Pages 构建的最长秒数")
    ap.add_argument("--prompts-source", default="", help="提示词原文路径，用于逐字核对")
    ap.add_argument("--evidence", default=str(EVIDENCE_DIR), help="证据输出目录")
    ap.add_argument("--clean", action="store_true", help="仅清理本脚本生成的证据报告")
    args = ap.parse_args()
    if args.clean:
        clean_evidence(Path(args.evidence))
        return

    check_local_build()
    check_site_static()
    check_js()
    check_privacy()
    if args.slug:
        check_article(args.slug, args.prompts_source)
    if args.live and args.slug:
        check_live(args.slug, args.wait)

    jf, tf = save_evidence(Path(args.evidence), args)
    fails = sum(1 for r in results if r["status"] == "FAIL")
    print(f"\n证据：{jf} / {tf}")
    print(f"结果：PASS {sum(1 for r in results if r['status']=='PASS')} · FAIL {fails} · SKIP {sum(1 for r in results if r['status']=='SKIP')}")
    if fails:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

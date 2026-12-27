"""无需外部依赖的站点链接与元信息回归检查。"""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import re
from build_articles import load_posts, BASE, ARTICLES_SRC

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
        self.ids = set()
        self.canonical = []
        self.descriptions = []
        self.rows = []
        self.toc = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        for key in ("href", "src"):
            if a.get(key):
                self.urls.append(a[key])
        if a.get("srcset"):
            self.urls.extend(x.strip().split()[0] for x in a["srcset"].split(",") if x.strip())
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical.append(a.get("href"))
        if tag == "meta" and a.get("name") == "description":
            self.descriptions.append(a.get("content"))
        if tag == "a" and "blog-row" in a.get("class", "").split():
            self.rows.append(a.get("data-slug"))
        if tag == "a" and a.get("href", "").startswith("#chapter-"):
            self.toc.append(a["href"][1:])

def main():
    posts = load_posts(ARTICLES_SRC.read_text(encoding="utf-8"))
    slugs = [p["slug"] for p in posts]
    files = [BASE / "index.html"] + [BASE / "blog" / slug / "index.html" for slug in slugs]
    assert len(slugs) == len(set(slugs))
    errors = []
    for path in files:
        p = Page()
        p.feed(path.read_text(encoding="utf-8"))
        if len(p.canonical) != 1 or len(p.descriptions) != 1:
            errors.append(f"{path.relative_to(BASE)}: 缺少唯一 canonical/description")
        if p.rows != slugs:
            errors.append(f"{path.relative_to(BASE)}: 文章索引不一致")
        for name in p.toc:
            if name not in p.ids:
                errors.append(f"{path.relative_to(BASE)}: 缺少目录锚点 {name}")
        for url in p.urls:
            u = urlsplit(url)
            if u.scheme or u.netloc or not u.path:
                continue
            if u.path.startswith("/me/"):
                target = BASE / unquote(u.path[4:])
            elif u.path.startswith("/"):
                continue
            else:
                target = path.parent / unquote(u.path)
            if not target.exists():
                errors.append(f"{path.relative_to(BASE)}: 不存在的本地链接 {url}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"通过：{len(files)} 个页面、{len(slugs)} 篇索引、相对链接/资源、目录锚点与 SEO 元信息")

if __name__ == "__main__":
    main()

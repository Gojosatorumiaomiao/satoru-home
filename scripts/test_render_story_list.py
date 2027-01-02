#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_story_list() 完整性自测：确认「继续读」展开后不漏字、不重字。

用法：
    python3 scripts/test_render_story_list.py

做法：在临时目录里生成三种样例故事（长首段多段、短首段多段、单段长文），
把 sync_content.OUT_STORIES 指向该临时目录，调用 render_story_list()，
再从渲染结果中取回首段与 details 内段落，与原始段落逐段比对。

覆盖 Issue #3 P1 的验收：长首段的尾部必须出现在页面上（以前只会出现在
段落之间被静默丢掉）。
"""
import html
import importlib.util
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))


def load_module():
    path = os.path.join(HERE, "sync_content.py")
    spec = importlib.util.spec_from_file_location("sync_content", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CASES = [
    # (文件名, 标题, 段落)
    (
        "2026-01-01",
        "长首段样例",
        [
            "首段故意写得超过八十八个字符，用来验证折叠之外的首段不会被截断，"
            "并且在展开之后整段都能读到，不会在中途少掉任何一句话。"
            "这里再补一句收尾，让首段明显长于旧实现里那个八十八字符的截断点。",
            "第二段也要出现，用来确认段落顺序没有被打乱。",
            "第三段：结束。",
        ],
    ),
    (
        "2026-01-02",
        "短首段多段样例",
        [
            "很短的首段。",
            "第二段，应当出现在展开正文里。",
            "第三段，也应当出现在展开正文里。",
        ],
    ),
    (
        "2026-01-03",
        "单段样例",
        [
            "整篇只有一段的长文本：没有第二段，所以页面不应该出现「继续读」，"
            "而这一段本身必须完整显示，同样不能因为超过八十八个字符就被截断或吞掉。",
        ],
    ),
]


def write_sample(root, date, title, paras):
    path = os.path.join(root, date + ".md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("# %s %s\n\n%s\n" % (date[:10], title, "\n\n".join(paras)))
    return path


def parse_articles(rendered):
    """从渲染结果里取回 (标题, 首段, 展开段落列表)。"""
    out = []
    for block in re.findall(r"<article class=\"story\".*?</article>", rendered, re.S):
        title = html.unescape(re.search(r'<h2 class="story-title" tabindex="-1">(.*?)</h2>', block, re.S).group(1))
        lead = html.unescape(re.search(r"</h2>\s*<p>(.*?)</p>", block, re.S).group(1))
        details = re.search(r"<details>.*?</details>", block, re.S)
        rest = []
        if details:
            rest = [html.unescape(x) for x in
                    re.findall(r"<p>(.*?)</p>", details.group(0), re.S)]
        out.append((title, lead, rest))
    return out


def verify_public_pages(mod):
    """实际仓库的公开归档逐篇比对，不输出正文、不触及私有源。"""
    root = Path(HERE).parent
    archive_dir = root / "stories"
    page = (root / "stories.html").read_text(encoding="utf-8")
    latest = (root / "index.html").read_text(encoding="utf-8")
    items = mod.story_archive_items(archive_dir)
    if not items:
        raise AssertionError("没有公开归档")
    assert page.split(mod.A_START, 1)[1].split(mod.A_END, 1)[0].strip() == mod.render_story_list(archive_dir).strip()
    assert latest.split(mod.L_START, 1)[1].split(mod.L_END, 1)[0].strip() == mod.render_latest_story(archive_dir).strip()

    # 独立比较原文（只除 Markdown 标题标记和排版空白）与生成页。
    normalize = lambda value: " ".join(value.split())
    ids = re.findall(r'<article class="story" id="story-([^"]+)">', page)
    assert ids == [f[:-3] for _, _, f in items]
    for date, _, filename in items:
        stem = filename[:-3]
        raw = (archive_dir / filename).read_text(encoding="utf-8")
        _, _, body = raw.partition("\n")
        plain = re.sub(r"(?m)^ {0,3}#{1,6}[ \t]+(.*)$",
                       lambda m: re.sub(r"[ \t]+#+[ \t]*$", "", m.group(1)), body)
        article = page.split('id="story-%s">' % stem, 1)[1].split("</article>", 1)[0]
        values = re.findall(r'<(h[3-6]|p)(?: class="story-section-title")?>(.*?)</\1>', article, re.S)
        assert normalize("\n".join(html.unescape(value) for _, value in values)) == normalize(plain), stem
        assert '<h2 class="story-title" tabindex="-1">' in article and '<time class="story-meta" datetime="%s">%s</time>' % (date, date) in article
        assert 'href="#story-%s"' % stem in article
        if "<details>" in article:
            assert 'aria-label="继续读《' in article
    print("[OK] %d 篇公开归档的全文、日期、顺序、永久链接及两页生成结果" % len(items))


def main():
    mod = load_module()
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        mod.OUT_STORIES = tmp
        for date, title, paras in CASES:
            write_sample(tmp, date, title, paras)
        rendered = mod.render_story_list()
        got = {t: (lead, rest) for t, lead, rest in parse_articles(rendered)}

        for date, title, paras in CASES:
            if title not in got:
                failures.append("%s：渲染结果里找不到该篇" % title)
                continue
            lead, rest = got[title]
            roundtrip = [lead] + rest
            status = "OK"
            if roundtrip != paras:
                status = "FAIL"
                failures.append(
                    "%s：段落不一致\n  原文(%d段)：%r\n  渲染(%d段)：%r" %
                    (title, len(paras), paras, len(roundtrip), roundtrip))
            if rest and len(paras) == 1:
                status = "FAIL"
                failures.append("%s：单段样例不该出现展开区" % title)
            print("[%s] %s 日期=%s 原文段落=%d 渲染段落=%d 首段字符=%d" %
                  (status, title, date, len(paras), len(roundtrip), len(lead)))

        # 额外：确认没有把整篇复制两遍（重字）
        for date, title, paras in CASES:
            lead, rest = got.get(title, ("", []))
            joined = lead + "".join(rest)
            if len(paras) > 1 and lead and lead in "".join(rest):
                failures.append("%s：首段在展开正文中重复出现" % title)

        # 无空行标题、特殊字符、同日序号与嵌套层级回归；全部虚构数据。
        special_title = '测试 "A" & <B>'
        write_sample(tmp, "2026-01-04", special_title, [
            "## 起始\n首段 <标签> & 字符", "##### 深层\n第二段",
            "## 回到小节\n### 子节\n尾段 # 不在行首",
        ])
        write_sample(tmp, "2026-01-04-2", "另一篇", ["### 开头深层\n正文"])
        rendered = mod.render_story_list()
        special = re.search(r'<article class="story" id="story-2026-01-04">(.*?)</article>', rendered, re.S).group(1)
        expected = [
            ("h3", "起始"), ("p", "首段 <标签> & 字符"),
            ("h4", "深层"), ("p", "第二段"), ("h3", "回到小节"),
            ("h4", "子节"), ("p", "尾段 # 不在行首"),
        ]
        actual = [(tag, html.unescape(value)) for tag, value in re.findall(
            r'<(h[3-6]|p)(?: class="story-section-title")?>(.*?)</\1>', special, re.S)]
        assert actual == expected, (actual, expected)
        assert 'aria-label="继续读《测试 &quot;A&quot; &amp; &lt;B&gt;》（2026-01-04）"' in special
        assert '<p>首段 &lt;标签&gt; &amp; 字符</p>\n        <details>' in special
        assert 'href="#story-2026-01-04"' in special
        assert 'href="stories/' not in rendered
        assert rendered.index('id="story-2026-01-04-2"') < rendered.index('id="story-2026-01-04"')
        latest = mod.render_latest_story()
        assert '<h3 class="story-title">另一篇</h3>' in latest
        assert '<h4 class="story-section-title">开头深层</h4>' in latest
        assert 'href="stories.html#story-2026-01-04-2"' in latest
        assert '<p>正文</p>' in latest

        # 闭合 ATX 标记与字面井号必须区分；连续同级标题不得逐次降级。
        heading_cases = [
            ("## 小约定 ##", "小约定"),
            ("## C#", "C#"),
            ("## 井号#", "井号#"),
            ("## 小约定##", "小约定##"),
            ("## 小约定 ###   ", "小约定"),
            ("## 记号 \\#", "记号 \\#"),
        ]
        for heading, expected_text in heading_cases:
            assert mod.story_blocks(heading + "\n正文。", 2) == [
                ("h3", expected_text), ("p", "正文。")
            ], heading
        nested = "### 甲\n甲正文\n### 乙\n乙正文\n##### 子节\n子正文\n##### 同级\n同正文\n### 丙\n丙正文"
        assert [tag for tag, _ in mod.story_blocks(nested, 2) if tag != "p"] == [
            "h3", "h3", "h4", "h4", "h3"
        ]
        assert [tag for tag, _ in mod.story_blocks(nested, 3) if tag != "p"] == [
            "h4", "h4", "h5", "h5", "h4"
        ]
        write_sample(tmp, "2026-01-05", "标题 #", ["## 小约定 ##\n正文。", "## C#\n第二段"])
        updated_list = mod.render_story_list()
        updated_latest = mod.render_latest_story()
        assert '<h2 class="story-title" tabindex="-1">标题</h2>' in updated_list
        assert '<h3 class="story-title">标题</h3>' in updated_latest
        assert '<h3 class="story-section-title">小约定</h3>\n        <p>正文。</p>' in updated_list
        assert '<h4 class="story-section-title">小约定</h4>\n      <p>正文。</p>' in updated_latest
        assert '<h3 class="story-section-title">C#</h3>' in updated_list
        print("[OK] 合法闭合标题、字面井号、同级标题及首页/归档一致")

        # 独立重建应只碰两页；一页锚点错误时不得先改另一页。
        with tempfile.TemporaryDirectory() as site:
            import shutil
            root = Path(site)
            shutil.copytree(tmp, root / "stories")
            archive_page = root / "stories.html"
            index_page = root / "index.html"
            archive_page.write_text(mod.A_START + "old" + mod.A_END, encoding="utf-8")
            index_page.write_text("missing", encoding="utf-8")
            before = archive_page.read_bytes()
            try:
                mod.rebuild_public_story_pages(site)
            except ValueError:
                pass
            else:
                raise AssertionError("缺锚点应拒绝重建")
            assert archive_page.read_bytes() == before
            index_page.write_text(mod.L_START + "old" + mod.L_END, encoding="utf-8")
            daily = root / "daily.html"
            daily.write_text("不修改", encoding="utf-8")
            archived = {p.name: p.read_bytes() for p in (root / "stories").glob("*.md")}
            assert mod.rebuild_public_story_pages(site) == ["stories.html", "index.html"]
            assert mod.rebuild_public_story_pages(site) == []
            assert daily.read_text(encoding="utf-8") == "不修改"
            assert archived == {p.name: p.read_bytes() for p in (root / "stories").glob("*.md")}
        print("[OK] 语义标题、段落顺序、转义、同日链接与独立重建")

    if failures:
        print("\n测试失败：")
        for f in failures:
            print(" -", f)
        return 1
    verify_public_pages(mod)
    print("\n全部样例通过：无漏字、无重字。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

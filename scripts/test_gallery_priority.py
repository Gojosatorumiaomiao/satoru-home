#!/usr/bin/env python3
"""首图轮换回归：当前公开画廊和合成的下一张卡片。"""
from pathlib import Path
from prepare_gallery import GalleryImages, normalize_gallery


def assert_priority(source):
    images = [dict(attrs) for _, _, attrs in GalleryImages(source).images]
    assert images[0]["loading"] == "eager" and images[0]["fetchpriority"] == "high"
    assert all(a.get("loading") == "lazy" and "fetchpriority" not in a for a in images[1:])
    assert all(a.get("width") and a.get("height") and a.get("alt") for a in images)
    return images


def main():
    source = (Path(__file__).resolve().parents[1] / "gallery.html").read_text(encoding="utf-8")
    images = assert_priority(source)
    assert normalize_gallery(source) == source
    # 仅合成卡片，不发布或改变现实作品。alt 中的伪属性也不能被改写。
    new_card = '''<figure class="portrait-card" id="synthetic">
      <img alt="测试 loading='lazy'" src="test.webp" width="10" height="20" data-loading="keep" loading="lazy">
    </figure>'''
    next_source = source.replace('<div class="portrait-gallery">', '<div class="portrait-gallery">\n' + new_card, 1)
    normalized = normalize_gallery(next_source)
    after = assert_priority(normalized)
    assert after[0]["src"] == "test.webp" and after[0]["alt"] == "测试 loading='lazy'"
    assert after[0]["data-loading"] == "keep"
    assert after[1]["src"] == images[0]["src"]
    for old, new in zip(images, after[1:]):
        assert {k: v for k, v in old.items() if k not in ("loading", "fetchpriority")} == {
            k: v for k, v in new.items() if k not in ("loading", "fetchpriority")}
    assert len(after) == len(images) + 1 and normalize_gallery(normalized) == normalized
    # HTMLParser 的行号只按 LF 前进；正文中 CR / Unicode 行分隔符不应
    # 使原标签替换位置错位；混用 CRLF 也必须保留原始 HTML。
    for sep in ("\r", "\r\n", "\u2028"):
        fixture = "<p>保留" + sep + "原文</p>\n" + next_source
        result = normalize_gallery(fixture)
        assert result == "<p>保留" + sep + "原文</p>\n" + normalized
        assert normalize_gallery(result) == result
    print("[OK] %d 张现有作品，合成新首图轮换及幂等检查" % len(images))


if __name__ == "__main__":
    main()

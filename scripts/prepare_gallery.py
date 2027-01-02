#!/usr/bin/env python3
"""更新画廊后运行：仅 DOM 首张插画 eager/high，其余 lazy。

python3 scripts/prepare_gallery.py            # 更新 gallery.html
python3 scripts/prepare_gallery.py --check    # 只检查，不写文件
"""
import argparse
import re
from html.parser import HTMLParser
from pathlib import Path


class GalleryImages(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        # HTMLParser.getpos() 只在 LF 处增加行号，不能用 splitlines()
        # （它还会拆分 CR、Unicode 行分隔符等）。
        self.line_offsets = [0] + [m.end() for m in re.finditer(r"\n", source)]
        self.source = source
        self.in_card = False
        self.card_images = 0
        self.images = []
        self.feed(source)
        self.close()
        if self.in_card or not self.images:
            raise ValueError("画廊缺少完整的 portrait-card 图片")

    def handle_starttag(self, tag, attrs):
        if tag == "figure" and "portrait-card" in (dict(attrs).get("class") or "").split():
            if self.in_card:
                raise ValueError("portrait-card 未闭合")
            self.in_card, self.card_images = True, 0
        if tag == "img" and self.in_card:
            self.card_images += 1
            line, column = self.getpos()
            raw = self.get_starttag_text()
            pos = self.line_offsets[line - 1] + column
            if self.source[pos:pos + len(raw)] != raw:
                raise ValueError("图片起始标签位置不一致，拒绝改写画廊")
            self.images.append((pos, raw, attrs))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "figure" and self.in_card:
            if self.card_images != 1:
                raise ValueError("每个 portrait-card 必须恰好有一张图片")
            self.in_card = False


# 在原始标签内逐个匹配完整属性（包含带引号的值），避免重排 alt 等内容。
ATTR = re.compile(r'''\s+([^\s=/>]+)(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?''')


def with_priority(raw, attrs, first):
    desired = {"loading": "eager", "fetchpriority": "high"} if first else {"loading": "lazy"}
    current = [(k, v) for k, v in attrs if k in ("loading", "fetchpriority")]
    if len(current) == len(desired) and dict(current) == desired:
        return raw
    ending = "/>" if raw.endswith("/>") else ">"
    start = raw[:-len(ending)]
    start = ATTR.sub(lambda m: "" if m.group(1).lower() in ("loading", "fetchpriority") else m.group(0), start)
    return start + "".join(' %s="%s"' % item for item in desired.items()) + ending


def normalize_gallery(source):
    images = GalleryImages(source).images
    # 逆序替换，保留其余 HTML、图像地址、替代文字及尺寸原样。
    for i in range(len(images) - 1, -1, -1):
        pos, raw, attrs = images[i]
        new = with_priority(raw, attrs, first=(i == 0))
        source = source[:pos] + new + source[pos + len(raw):]
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("path", type=Path, nargs="?", default=Path(__file__).resolve().parents[1] / "gallery.html")
    args = parser.parse_args()
    with args.path.open(encoding="utf-8", newline="") as fh:
        old = fh.read()
    new = normalize_gallery(old)
    if args.check:
        if old != new:
            print("画廊首图优先级待更新，请运行 scripts/prepare_gallery.py")
            return 1
        print("画廊首图优先级检查通过")
        return 0
    if old != new:
        with args.path.open("w", encoding="utf-8", newline="") as fh:
            fh.write(new)
    print("画廊首图优先级已就绪")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

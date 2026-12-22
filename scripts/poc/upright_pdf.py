"""把 PDF 的旋转页规范化成直立内容（去掉 /Rotate），供引擎预处理使用。"""

import argparse
from pathlib import Path

from pypdf import PdfReader, PdfWriter


def make_upright(src, dst):
    reader = PdfReader(str(src))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    for page in writer.pages:
        page.transfer_rotation_to_content()
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    with open(dst, "wb") as f:
        writer.write(f)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("src", type=Path)
    parser.add_argument("dst", type=Path)
    args = parser.parse_args()
    make_upright(args.src, args.dst)
    print("wrote", args.dst)


if __name__ == "__main__":
    main()

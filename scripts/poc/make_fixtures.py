"""生成拒绝场景测试文件：非 PDF、加密 PDF、扫描件 PDF。"""

from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/poc/fixtures"


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    # 非 PDF：只有 .pdf 扩展名
    (OUT / "not_a_pdf.pdf").write_text("this is a text file, not a pdf\n", encoding="utf-8")

    # 加密 PDF：一页简单文本
    d = pymupdf.open()
    p = d.new_page(width=612, height=792)
    p.insert_text((72, 72), "Encrypted test page", fontsize=14)
    d.save(str(OUT / "encrypted.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256,
           owner_pw="owner", user_pw="user")
    d.close()

    # 扫描件 PDF：只有一张位图，没有文本层
    src = pymupdf.open()
    p = src.new_page(width=612, height=792)
    p.insert_text((72, 72), "Scanned test page. This page is an image only.", fontsize=14)
    pix = p.get_pixmap(dpi=100)
    src.close()
    out = pymupdf.open()
    pg = out.new_page(width=612, height=792)
    pg.insert_image(pg.rect, pixmap=pix)
    out.save(str(OUT / "scanned.pdf"))
    out.close()
    print("fixtures written to", OUT)


if __name__ == "__main__":
    main()

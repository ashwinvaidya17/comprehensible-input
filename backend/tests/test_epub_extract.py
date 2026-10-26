from pathlib import Path

from ebooklib import epub

from app.pipelines.text_import import extract_epub_book


def _write_epub_with_image(path: Path) -> None:
    book = epub.EpubBook()
    book.set_identifier("id-demo")
    book.set_title("De Kat en de Muis")
    book.set_language("nl")

    # 1x1 PNG
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f"
        b"\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    img = epub.EpubItem(
        uid="img1",
        file_name="images/cat.png",
        media_type="image/png",
        content=png,
    )
    book.add_item(img)

    chapter = epub.EpubHtml(title="Hoofdstuk 1", file_name="chap1.xhtml", lang="nl")
    chapter.content = (
        "<html><body><h1>Hoofdstuk 1</h1>"
        "<p>De kat zit.</p>"
        '<p><img src="images/cat.png" alt="kat"/></p>'
        "<p>Hij slaapt.</p>"
        "<script>alert(1)</script>"
        "</body></html>"
    )
    book.add_item(chapter)
    book.toc = (chapter,)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav", chapter]
    epub.write_epub(str(path), book)


def test_extract_epub_book_title_chapters_images(tmp_path):
    path = tmp_path / "demo.epub"
    _write_epub_with_image(path)
    out = tmp_path / "media" / "lessons" / "1"
    result = extract_epub_book(path, out)
    assert result["title"] == "De Kat en de Muis"
    assert len(result["chapters"]) >= 1
    ch = result["chapters"][0]
    assert "De kat zit" in ch["html"]
    assert "script" not in ch["html"].lower()
    assert "/media/lessons/1/" in ch["html"]
    assert list(out.glob("*"))
    assert any("kat zit" in c["text"].lower() for c in result["chapters"])

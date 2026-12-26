"""DOCX manuscript export structure, Unicode and provenance regressions."""
import io
import unittest
import zipfile

from docx import Document

from novelforge_runtime.exporter import render_export


class DOCXExportTests(unittest.TestCase):
    def _model(self):
        return {
            "title": "Книга / Book",
            "author": "Автор",
            "language": "uk-UA",
            "mode": "accepted",
            "include_titles": True,
            "books": [{
                "title": "Книга перша",
                "chapters": [{
                    "title": "Розділ один",
                    "scenes": [{
                        "title": "Початок",
                        "content": (
                            "Український текст і 日本語. **Жирний** та *курсив*; "
                            "[посилання](https://example.org).\n\n"
                            "> Цитата автора.\n\n"
                            "- Перший пункт\n- Другий пункт\n\n"
                            "| Поле | Значення |\n|---|---|\n| Герой | Олена |\n\n"
                            "```text\nрядок коду\n```\n\n***"
                        ),
                    }],
                }],
            }],
            "provenance": {
                "scene": {"scene-1": {"title": "Початок", "kind": "human",
                                      "tag": "[H]", "description": "Author draft",
                                      "source_type": "manual", "draft_uid": "draft-1",
                                      "version_no": 1}}
            },
        }

    def test_docx_is_openable_and_preserves_structured_unicode_content(self):
        payload, filename, content_type, meta = render_export(self._model(), "docx")
        self.assertTrue(filename.endswith(".docx"))
        self.assertEqual(
            content_type,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        self.assertFalse(meta["include_provenance"])
        document = Document(io.BytesIO(payload))
        paragraphs = [paragraph.text for paragraph in document.paragraphs]
        combined = "\n".join(paragraphs)
        for expected in ("Книга перша", "Розділ один", "Початок",
                         "Український текст і 日本語.", "Жирний", "Цитата автора.",
                         "Перший пункт", "Другий пункт", "рядок коду"):
            self.assertIn(expected, combined)
        self.assertEqual(len(document.tables), 1)
        self.assertEqual(document.tables[0].cell(1, 1).text, "Олена")
        self.assertEqual(document.core_properties.author, "Автор")
        self.assertEqual(document.core_properties.language, "uk-UA")

    def test_docx_provenance_is_a_companion_zip_not_manuscript_text(self):
        payload, filename, content_type, meta = render_export(
            self._model(), "docx", include_provenance=True
        )
        self.assertTrue(filename.endswith(".zip"))
        self.assertEqual(content_type, "application/zip")
        self.assertTrue(meta["include_provenance"])
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            names = archive.namelist()
            self.assertTrue(any(name.endswith(".docx") for name in names))
            self.assertIn("provenance-summary.md", names)
            self.assertIn("Початок", archive.read("provenance-summary.md").decode("utf-8"))


    def test_long_manuscript_export_preserves_all_chapters_and_text(self):
        paragraph = "word " * 1000
        model = {
            "title": "Long manuscript",
            "mode": "accepted",
            "include_titles": True,
            "books": [{
                "title": "Book One",
                "chapters": [{
                    "title": "Chapter %03d" % index,
                    "scenes": [{
                        "title": "Scene %03d" % index,
                        "content": paragraph,
                    }],
                } for index in range(1, 51)],
            }],
        }
        payload, filename, content_type, _meta = render_export(model, "docx")
        self.assertTrue(filename.endswith(".docx"))
        self.assertEqual(
            content_type,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        document = Document(io.BytesIO(payload))
        text = "\\n".join(paragraph.text for paragraph in document.paragraphs)
        self.assertEqual(text.count("word"), 50000)
        self.assertIn("Chapter 001", text)
        self.assertIn("Chapter 050", text)


if __name__ == "__main__":
    unittest.main()

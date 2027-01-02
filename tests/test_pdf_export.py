"""PDF manuscript export pagination, Unicode embedding and provenance regressions."""
import io
import re
import unittest
import zipfile

from novelforge_runtime.exporter import render_export


class PDFExportTests(unittest.TestCase):
    def _model(self, chapters=3):
        return {
            "title": "Рукопис — Manuscript",
            "author": "Автор",
            "language": "uk-UA",
            "mode": "accepted",
            "include_titles": True,
            "books": [{
                "title": "Книга",
                "chapters": [{
                    "title": "Розділ %d" % index,
                    "scenes": [{
                        "title": "Сцена %d" % index,
                        "content": (
                            "Український текст, Ελληνικά, café, naïve. "
                            "This is a sufficiently long paragraph for PDF layout. "
                            "It should wrap naturally across the page without clipping."
                        ) * 12,
                    }],
                } for index in range(1, chapters + 1)],
            }],
            "provenance": {
                "scene": {
                    "scene-1": {
                        "title": "Сцена 1", "kind": "human", "tag": "[H]",
                        "description": "Author draft", "source_type": "manual",
                        "draft_uid": "draft-1", "version_no": 1,
                    }
                }
            },
        }

    def test_pdf_is_paginated_unicode_font_embedded_and_has_page_chapters(self):
        payload, filename, content_type, meta = render_export(self._model(4), "pdf")
        self.assertTrue(filename.endswith(".pdf"))
        self.assertEqual(content_type, "application/pdf")
        self.assertFalse(meta["include_provenance"])
        self.assertTrue(payload.startswith(b"%PDF-"))
        self.assertIn(b"/FontFile2", payload)
        self.assertIn(b"/ToUnicode", payload)
        pages = len(re.findall(rb"/Type\s*/Page\b", payload))
        self.assertGreaterEqual(pages, 4, "Each chapter should start on a new page.")

    def test_pdf_provenance_is_a_companion_zip(self):
        payload, filename, content_type, meta = render_export(
            self._model(2), "pdf", include_provenance=True
        )
        self.assertTrue(filename.endswith(".zip"))
        self.assertEqual(content_type, "application/zip")
        self.assertTrue(meta["include_provenance"])
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            pdf_name = next(name for name in archive.namelist() if name.endswith(".pdf"))
            self.assertTrue(archive.read(pdf_name).startswith(b"%PDF-"))
            self.assertIn("provenance-summary.md", archive.namelist())
            self.assertIn("Сцена 1", archive.read("provenance-summary.md").decode("utf-8"))

    def test_pdf_filters_xml10_control_characters_before_rendering(self):
        model = self._model(1)
        model["title"] += "\\x00\\x01"
        model["books"][0]["chapters"][0]["scenes"][0]["content"] += "\\x00\\x01\\x0b\\x0c\\x1f"
        payload, filename, content_type, _meta = render_export(model, "pdf")
        self.assertTrue(payload.startswith(b"%PDF-"))
        self.assertEqual(content_type, "application/pdf")

    def test_pdf_rejects_characters_not_covered_by_selected_font(self):
        model = self._model(1)
        model["books"][0]["chapters"][0]["scenes"][0]["content"] += " \U0001F9FF"
        with self.assertRaisesRegex(RuntimeError, "does not cover all manuscript characters"):
            render_export(model, "pdf")


if __name__ == "__main__":
    unittest.main()

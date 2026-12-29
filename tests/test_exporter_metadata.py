"""EPUB metadata and package integrity regressions."""
import datetime
import io
import unittest
import zipfile
from xml.etree import ElementTree as ET

from novelforge_runtime.exporter import build_epub


class EPUBMetadataTests(unittest.TestCase):
    def _documents(self, model):
        payload = build_epub({
            "title": "A Test Book",
            "mode": "accepted",
            "include_titles": True,
            "books": [{"title": "Book One", "chapters": [
                {"title": "First Chapter", "content": "A paragraph."}
            ]}],
            **model,
        })
        archive = zipfile.ZipFile(io.BytesIO(payload))
        self.assertEqual(archive.namelist()[0], "mimetype")
        self.assertEqual(archive.read("mimetype"), b"application/epub+zip")
        return archive, ET.fromstring(archive.read("OEBPS/content.opf")), ET.fromstring(
            archive.read("OEBPS/toc.ncx")
        )

    def test_language_author_and_modified_timestamp_are_metadata_driven(self):
        archive, opf, ncx = self._documents({"language": "uk-UA", "author": "Test Author"})
        ns = {"opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/",
              "ncx": "http://www.daisy.org/z3986/2005/ncx/"}
        self.assertEqual(opf.findtext(".//dc:language", namespaces=ns), "uk-UA")
        self.assertEqual(opf.findtext(".//dc:creator", namespaces=ns), "Test Author")
        modified = opf.findtext(".//opf:meta[@property='dcterms:modified']", namespaces=ns)
        parsed = datetime.datetime.fromisoformat(modified.replace("Z", "+00:00"))
        self.assertIsNotNone(parsed.tzinfo)
        identifier = opf.findtext(".//dc:identifier", namespaces=ns)
        ncx_identifier = ncx.find(".//ncx:meta[@name='dtb:uid']", ns).attrib["content"]
        self.assertEqual(identifier, ncx_identifier)
        archive.close()

    def test_language_falls_back_to_english_for_invalid_values(self):
        archive, opf, _ncx = self._documents({"language": "<script>"})
        ns = {"dc": "http://purl.org/dc/elements/1.1/"}
        self.assertEqual(opf.findtext(".//dc:language", namespaces=ns), "en")
        archive.close()


if __name__ == "__main__":
    unittest.main()

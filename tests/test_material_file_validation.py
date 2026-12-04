import io
import unittest
import zipfile

from app.services.materials import detect_content_type, sanitize_filename


class MaterialFileValidationTests(unittest.TestCase):
    def test_detects_pdf_from_file_contents(self):
        self.assertEqual(
            detect_content_type("notes.pdf", b"%PDF-1.7\n"),
            "application/pdf",
        )

    def test_rejects_mime_extension_mismatch(self):
        with self.assertRaisesRegex(ValueError, "do not match"):
            detect_content_type("notes.pdf", b"not a pdf")

    def test_rejects_empty_file(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            detect_content_type("notes.txt", b"")

    def test_detects_office_document_from_zip_structure(self):
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("word/document.xml", "<document/>")
        self.assertEqual(
            detect_content_type("notes.docx", content.getvalue()),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    def test_rejects_malformed_office_document(self):
        with self.assertRaisesRegex(ValueError, "do not match"):
            detect_content_type("notes.docx", b"not a zip")

    def test_sanitizes_user_controlled_path(self):
        self.assertEqual(
            sanitize_filename(r"..\private\lecture.pdf"),
            "lecture.pdf",
        )


if __name__ == "__main__":
    unittest.main()

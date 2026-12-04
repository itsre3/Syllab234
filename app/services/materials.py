import re
import zipfile
from io import BytesIO
from pathlib import PurePosixPath


MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MATERIAL_CATEGORIES = (
    "Lecture notes",
    "Past questions",
    "Assignments",
    "Textbooks/reference materials",
    "Study guides",
    "Other",
)

_EXTENSION_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
_OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def sanitize_filename(filename: str) -> str:
    normalized = filename.replace("\\", "/").strip()
    safe_name = PurePosixPath(normalized).name
    safe_name = re.sub(r"[\x00-\x1f\x7f]", "", safe_name).strip()
    return safe_name[:255]


def detect_content_type(filename: str, body: bytes) -> str:
    extension = PurePosixPath(filename).suffix.lower()
    expected_type = _EXTENSION_TYPES.get(extension)
    if not expected_type:
        raise ValueError("This file extension is not supported.")
    if not body:
        raise ValueError("The uploaded file is empty.")

    if extension == ".pdf":
        valid = body.startswith(b"%PDF-")
    elif extension in {".docx", ".pptx", ".xlsx"}:
        required_member = {
            ".docx": "word/document.xml",
            ".pptx": "ppt/presentation.xml",
            ".xlsx": "xl/workbook.xml",
        }[extension]
        try:
            with zipfile.ZipFile(BytesIO(body)) as archive:
                members = archive.infolist()
                uncompressed_size = sum(member.file_size for member in members)
                valid = (
                    len(members) <= 500
                    and uncompressed_size <= 100 * 1024 * 1024
                    and "[Content_Types].xml" in archive.namelist()
                    and required_member in archive.namelist()
                )
        except zipfile.BadZipFile:
            valid = False
    elif extension in {".doc", ".ppt", ".xls"}:
        valid = body.startswith(_OLE_SIGNATURE)
    elif extension == ".png":
        valid = body.startswith(b"\x89PNG\r\n\x1a\n")
    elif extension in {".jpg", ".jpeg"}:
        valid = body.startswith(b"\xff\xd8\xff")
    else:
        try:
            body.decode("utf-8-sig")
            valid = b"\x00" not in body
        except UnicodeDecodeError:
            valid = False

    if not valid:
        raise ValueError("The file contents do not match the selected file type.")
    return expected_type

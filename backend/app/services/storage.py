import hashlib
from pathlib import Path
import re
from uuid import uuid4

BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
UPLOADS_ROOT = BACKEND_ROOT / "uploads"

MAX_RECEIPT_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_RECEIPT_TYPES: dict[str, str] = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
}


def save_receipt_file(
    *,
    business_id: str,
    original_filename: str,
    content_type: str,
    data: bytes,
) -> tuple[str, str, int, str]:
    """Validate and save receipt file safely inside backend/uploads/{business_id}/.

    Returns (storage_key, safe_file_name, size_bytes, sha256_hex).
    """
    if content_type not in ALLOWED_RECEIPT_TYPES:
        raise ValueError(
            "Unsupported receipt file type. Allowed formats: PDF, PNG, JPG, WEBP."
        )
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > MAX_RECEIPT_BYTES:
        raise ValueError("Receipt file exceeds the 10 MB limit.")

    safe_biz = re.sub(r"[^A-Za-z0-9_-]", "", business_id)
    ext = ALLOWED_RECEIPT_TYPES[content_type]
    safe_original = re.sub(r"[^A-Za-z0-9._-]", "_", Path(original_filename or "receipt").name)
    if not safe_original.lower().endswith(ext):
        safe_original = f"{safe_original}{ext}"

    unique_name = f"{uuid4().hex}{ext}"
    target_dir = UPLOADS_ROOT / safe_biz / "receipts"
    target_dir.mkdir(parents=True, exist_ok=True)

    target_path = (target_dir / unique_name).resolve()
    if UPLOADS_ROOT.resolve() not in target_path.parents:
        raise ValueError("Invalid storage path.")

    target_path.write_bytes(data)
    checksum = hashlib.sha256(data).hexdigest()
    storage_key = f"{safe_biz}/receipts/{unique_name}"
    return storage_key, safe_original, len(data), checksum


def resolve_receipt_path(storage_key: str) -> Path:
    """Resolve storage_key safely preventing path traversal."""
    resolved = (UPLOADS_ROOT / storage_key).resolve()
    if UPLOADS_ROOT.resolve() not in resolved.parents:
        raise ValueError("Invalid storage key.")
    return resolved

from datetime import datetime
from pathlib import Path
from uuid import uuid4
import os

from werkzeug.utils import secure_filename

from services.parser_service import BASE_DIR, parse_image_to_dict


UPLOAD_DIR = BASE_DIR / "output" / "web_uploads"
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def is_allowed_upload(filename):
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def save_upload_file(upload):
    safe_name = secure_filename(upload.filename or "")
    suffix = Path(safe_name).suffix.lower()
    if not safe_name or suffix not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported image type.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = UPLOAD_DIR / f"{uuid4().hex}{suffix}"
    upload.save(temp_path)
    return temp_path, safe_name


def parse_saved_upload(image_path):
    parsed_data, _ = parse_image_to_dict(image_path)
    return parsed_data


def parse_uploaded_file(upload):
    temp_path, _ = save_upload_file(upload)

    try:
        return parse_saved_upload(temp_path)
    finally:
        try:
            if temp_path.exists():
                temp_path.unlink()
        except OSError:
            pass


def cleanup_preview_file(preview_filename):
    if not preview_filename:
        return

    preview_path = UPLOAD_DIR / preview_filename
    try:
        if preview_path.exists():
            preview_path.unlink()
    except OSError:
        pass


def build_session_history_entry(filename, parsed_data):
    top_ingredients = parsed_data.get("detected_ingredients", [])[:3]
    likely_product_type = parsed_data.get("diy_suggestion", {}).get(
        "likely_product_type",
        "unknown product",
    )
    friendly_label = likely_product_type
    if top_ingredients:
        friendly_label += f" - {', '.join(top_ingredients)}"

    return {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "filename": os.path.basename(filename),
        "friendly_label": friendly_label,
        "ingredient_count": len(parsed_data.get("detected_ingredients", [])),
        "top_ingredients": top_ingredients,
        "warning_count": len(parsed_data.get("parser_warnings", [])),
        "likely_product_type": likely_product_type,
    }


def update_session_history(history_entries, new_entry, limit=5):
    history_entries = history_entries or []
    updated = [new_entry]

    for entry in history_entries:
        if entry.get("timestamp") == new_entry.get("timestamp") and entry.get("filename") == new_entry.get("filename"):
            continue
        updated.append(entry)

    return updated[:limit]

import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from werkzeug.utils import secure_filename

from services.barcode_service import lookup_product_by_barcode, normalize_barcode
from services.product_merge_service import merge_product_data
from services.parser_service import BASE_DIR, parse_image_to_dict


ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def get_upload_dir():
    configured_dir = os.environ.get("WEB_UPLOAD_DIR", "output/web_uploads").strip()
    upload_dir = Path(configured_dir)
    if not upload_dir.is_absolute():
        upload_dir = BASE_DIR / upload_dir
    return upload_dir


def is_allowed_upload(filename):
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def save_upload_file(upload):
    safe_name = secure_filename(upload.filename or "")
    suffix = Path(safe_name).suffix.lower()
    if not safe_name or suffix not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported image type.")

    upload_dir = get_upload_dir()
    upload_dir.mkdir(parents=True, exist_ok=True)
    temp_path = upload_dir / f"{uuid4().hex}{suffix}"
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

    preview_path = get_upload_dir() / preview_filename
    try:
        if preview_path.exists():
            preview_path.unlink()
    except OSError:
        pass


def build_session_history_entry(filename, parsed_data, preferred_product_name=None):
    top_ingredients = parsed_data.get("detected_ingredients", [])[:3]
    likely_product_type = parsed_data.get("diy_suggestion", {}).get(
        "likely_product_type",
        "unknown product",
    )
    friendly_label = (preferred_product_name or "").strip()
    if not friendly_label:
        friendly_label = likely_product_type
    elif top_ingredients:
        friendly_label += f" - {', '.join(top_ingredients[:2])}"
    elif likely_product_type:
        friendly_label += f" - {likely_product_type}"

    if not preferred_product_name and top_ingredients:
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


def build_ocr_only_display(parsed_data):
    return {
        "product_name": None,
        "brand": None,
        "barcode": None,
        "ingredients": parsed_data.get("detected_ingredients", []),
        "nutrition": parsed_data.get("extracted_nutrition", {}),
    }


def build_display_product(barcode_result, parsed_data, merged_result):
    if merged_result:
        merged_product = merged_result.merged_product
        return {
            "product_name": merged_product.get("product_name"),
            "brand": merged_product.get("brand"),
            "barcode": merged_product.get("barcode"),
            "ingredients": merged_product.get("ingredients", []),
            "nutrition": merged_product.get("nutrition", {}),
        }

    if barcode_result and barcode_result.product:
        product = barcode_result.product
        return {
            "product_name": product.product_name,
            "brand": product.brand,
            "barcode": product.barcode,
            "ingredients": product.ingredients,
            "nutrition": product.nutrition,
        }

    if parsed_data:
        return build_ocr_only_display(parsed_data)

    return {
        "product_name": None,
        "brand": None,
        "barcode": None,
        "ingredients": [],
        "nutrition": {},
    }


def process_web_submission(upload=None, barcode_input=""):
    barcode_input = (barcode_input or "").strip()
    parsed_data = None
    barcode_result = None
    merged_result = None
    preview_filename = None
    session_history_entry = None

    if not upload and not barcode_input:
        raise ValueError("Please choose an image or enter a barcode before parsing.")

    if barcode_input:
        barcode_result = lookup_product_by_barcode(barcode_input, include_raw_payload=False)

    if upload and upload.filename:
        temp_path, _ = save_upload_file(upload)
        parsed_data = parse_saved_upload(temp_path)
        preview_filename = temp_path.name

    if barcode_input:
        merged_result = merge_product_data(
            barcode_result=barcode_result,
            ocr_data=parsed_data,
            requested_barcode=normalize_barcode(barcode_input) or barcode_input,
        )

    display_product = build_display_product(barcode_result, parsed_data, merged_result)
    if parsed_data:
        session_history_entry = build_session_history_entry(
            upload.filename,
            parsed_data,
            preferred_product_name=display_product.get("product_name"),
        )
    caution_messages = merged_result.caution_messages if merged_result else []
    parser_warnings = parsed_data.get("parser_warnings", []) if parsed_data else []

    return {
        "parsed_data": parsed_data,
        "barcode_result": barcode_result,
        "merged_result": merged_result,
        "display_product": display_product,
        "caution_messages": caution_messages,
        "parser_warnings": parser_warnings,
        "preview_filename": preview_filename,
        "session_history_entry": session_history_entry,
        "barcode_input": barcode_input,
    }


def summarize_comparison_status(status):
    status_map = {
        "match": "Match",
        "mismatch": "Mismatch",
        "database_only": "Database only",
        "ocr_only": "OCR only",
        "supplemented": "Database with OCR supplement",
        "missing": "Missing",
    }
    return status_map.get(status, status.replace("_", " ").title())


def build_crosscheck_summary(merged_result):
    if not merged_result:
        return None

    field_comparison = merged_result.field_comparison
    identity = field_comparison.get("identity", {})
    ingredients = field_comparison.get("ingredients", {})
    nutrition = field_comparison.get("nutrition", {})
    data_sources = merged_result.data_sources

    nutrition_statuses = [value.get("status") for value in nutrition.values()]
    if "mismatch" in nutrition_statuses:
        nutrition_summary_status = "mismatch"
    elif "supplemented" in nutrition_statuses:
        nutrition_summary_status = "supplemented"
    elif "database_only" in nutrition_statuses and not any(
        status in {"supplemented", "mismatch", "match"} for status in nutrition_statuses
    ):
        nutrition_summary_status = "database_only"
    elif "match" in nutrition_statuses:
        nutrition_summary_status = "match"
    else:
        nutrition_summary_status = "missing"

    source_lines = []
    if data_sources.get("database", {}).get("available"):
        source_lines.append(
            f"Database: {summarize_comparison_status(data_sources['database'].get('status', 'found'))}"
        )
    else:
        source_lines.append(
            f"Database: {summarize_comparison_status(data_sources.get('database', {}).get('status', 'not_requested'))}"
        )

    if data_sources.get("ocr", {}).get("available"):
        source_lines.append(
            "OCR: available"
        )
    else:
        source_lines.append("OCR: not used")

    comparison_cards = [
        {
            "label": "Product Identity",
            "status": summarize_comparison_status(identity.get("product_name", {}).get("status", "missing")),
            "detail": (
                "Official product name comes from the barcode database."
                if identity.get("product_name", {}).get("source") == "database"
                else "No database product name available."
            ),
        },
        {
            "label": "Ingredients",
            "status": summarize_comparison_status(ingredients.get("status", "missing")),
            "detail": (
                f"Matched: {len(ingredients.get('matched', []))}, "
                f"database only: {len(ingredients.get('database_only', []))}, "
                f"OCR only: {len(ingredients.get('ocr_only', []))}"
            ),
        },
        {
            "label": "Nutrition",
            "status": summarize_comparison_status(nutrition_summary_status),
            "detail": (
                f"Compared fields: {len([value for value in nutrition.values() if value.get('status') != 'missing'])}"
            ),
        },
    ]

    mismatch_details = []
    if ingredients.get("status") == "mismatch":
        mismatch_details.append(
            {
                "label": "Ingredients",
                "detail": (
                    f"Database only: {', '.join(ingredients.get('database_only', [])[:4]) or 'none'}; "
                    f"OCR only: {', '.join(ingredients.get('ocr_only', [])[:4]) or 'none'}"
                ),
            }
        )

    nutrition_mismatches = [
        key for key, value in nutrition.items()
        if value.get("status") == "mismatch"
    ]
    if nutrition_mismatches:
        mismatch_details.append(
            {
                "label": "Nutrition",
                "detail": ", ".join(item.replace("_", " ").title() for item in nutrition_mismatches[:5]),
            }
        )

    return {
        "source_lines": source_lines,
        "comparison_cards": comparison_cards,
        "mismatch_details": mismatch_details,
    }

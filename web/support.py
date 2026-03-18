import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

from services.barcode_service import lookup_product_by_barcode, normalize_barcode
from services.product_merge_service import merge_product_data
from services.parser_service import BASE_DIR, parse_image_to_dict
from services.recipe_service import (
    build_recipe_framework_from_merged_product,
    build_recipe_framework_from_parser_output,
    load_diet_profiles,
)


ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
ALLOWED_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/bmp",
    "image/tiff",
    "image/x-tiff",
}
ALLOWED_IMAGE_LABELS = "JPG, PNG, BMP, and TIFF"


def get_upload_dir():
    configured_dir = os.environ.get("WEB_UPLOAD_DIR", "output/web_uploads").strip()
    upload_dir = Path(configured_dir)
    if not upload_dir.is_absolute():
        upload_dir = BASE_DIR / upload_dir
    return upload_dir


def get_upload_ttl_seconds():
    return int(os.environ.get("WEB_UPLOAD_TTL_SECONDS", "1800"))


def get_supported_image_labels():
    return ALLOWED_IMAGE_LABELS


def is_allowed_upload(filename):
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def cleanup_stale_upload_files(protected_filenames=None):
    protected = {name for name in (protected_filenames or set()) if name}
    upload_dir = get_upload_dir()
    if not upload_dir.exists():
        return

    cutoff_timestamp = datetime.now().timestamp() - get_upload_ttl_seconds()
    for path in upload_dir.iterdir():
        if not path.is_file() or path.name in protected:
            continue
        try:
            if path.stat().st_mtime < cutoff_timestamp:
                path.unlink()
        except OSError:
            pass


def validate_uploaded_image_file(upload, temp_path):
    mimetype = (getattr(upload, "mimetype", "") or "").lower()
    if mimetype and mimetype not in ALLOWED_MIME_TYPES and not mimetype.startswith("image/"):
        raise ValueError(
            f"Unsupported image type. Please upload a {get_supported_image_labels()} file."
        )

    try:
        with Image.open(temp_path) as image:
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValueError(
            f"Uploaded file could not be read as an image. Please upload a {get_supported_image_labels()} file."
        )


def save_upload_file(upload):
    safe_name = secure_filename(upload.filename or "")
    suffix = Path(safe_name).suffix.lower()
    if not safe_name or suffix not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported image type. Please upload a {get_supported_image_labels()} file."
        )

    upload_dir = get_upload_dir()
    upload_dir.mkdir(parents=True, exist_ok=True)
    temp_path = upload_dir / f"{uuid4().hex}{suffix}"
    try:
        upload.save(temp_path)
        if not temp_path.exists() or temp_path.stat().st_size <= 0:
            raise ValueError("Uploaded image was empty. Please choose a valid image file.")
        validate_uploaded_image_file(upload, temp_path)
    except Exception:
        try:
            if temp_path.exists():
                temp_path.unlink()
        except OSError:
            pass
        raise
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


def build_serving_size_display(barcode_result, parsed_data, merged_result, display_product):
    ocr_value = None
    if parsed_data:
        ocr_value = (parsed_data.get("extracted_nutrition") or {}).get("serving_size")

    if merged_result:
        nutrition_comparison = (merged_result.field_comparison or {}).get("nutrition", {})
        serving_size_info = nutrition_comparison.get("serving_size", {})
        database_value = serving_size_info.get("database_value")
        merged_value = serving_size_info.get("merged_value")
        status = serving_size_info.get("status", "missing")

        if merged_value:
            serving_display = {
                "primary_value": merged_value,
                "primary_source": "database" if database_value else "ocr",
                "secondary_value": None,
                "note": None,
            }

            if database_value and ocr_value and str(database_value).strip().lower() != str(ocr_value).strip().lower():
                serving_display["secondary_value"] = ocr_value
                serving_display["note"] = "OCR serving size differs slightly from the database value."
            elif status == "supplemented" and ocr_value:
                serving_display["note"] = "Serving size was supplemented from OCR."

            return serving_display

    if barcode_result and barcode_result.product:
        database_value = (barcode_result.product.nutrition or {}).get("serving_size")
        if database_value:
            return {
                "primary_value": database_value,
                "primary_source": "database",
                "secondary_value": None,
                "note": None,
            }

    if display_product:
        nutrition = display_product.get("nutrition") or {}
        ocr_or_display_value = nutrition.get("serving_size") or ocr_value
        if ocr_or_display_value:
            return {
                "primary_value": ocr_or_display_value,
                "primary_source": "ocr",
                "secondary_value": None,
                "note": None,
            }

    return None

def get_restriction_options():
    profiles = load_diet_profiles()
    ordered_keys = ["gluten-free", "dairy-free", "soy-free", "nut-free", "vegan"]
    options = []

    for key in ordered_keys:
        profile = profiles.get(key)
        if profile:
            options.append({
                "value": key,
                "label": profile.get("label", key.title()),
            })

    for key, profile in profiles.items():
        if key not in ordered_keys:
            options.append({
                "value": key,
                "label": profile.get("label", key.title()),
            })

    return options


def process_web_submission(upload=None, barcode_input="", restriction_profile=""):
    barcode_input = (barcode_input or "").strip()
    restriction_profile = (restriction_profile or "").strip() or None
    parsed_data = None
    barcode_result = None
    merged_result = None
    recipe_framework = None
    preview_filename = None
    session_history_entry = None
    temp_path = None

    if not upload and not barcode_input:
        raise ValueError("Please choose an image or enter a barcode before parsing.")

    if barcode_input:
        barcode_result = lookup_product_by_barcode(barcode_input, include_raw_payload=False)

    if upload and upload.filename:
        try:
            temp_path, _ = save_upload_file(upload)
            parsed_data = parse_saved_upload(temp_path)
            preview_filename = temp_path.name
        except Exception:
            if temp_path:
                cleanup_preview_file(temp_path.name)
            raise

    if barcode_input:
        merged_result = merge_product_data(
            barcode_result=barcode_result,
            ocr_data=parsed_data,
            requested_barcode=normalize_barcode(barcode_input) or barcode_input,
        )

    display_product = build_display_product(barcode_result, parsed_data, merged_result)
    serving_size_display = build_serving_size_display(
        barcode_result,
        parsed_data,
        merged_result,
        display_product,
    )

    if merged_result:
        recipe_framework = build_recipe_framework_from_merged_product(
            merged_result,
            restriction_profile=restriction_profile,
        ).to_dict()["recipe_framework"]
    elif parsed_data:
        recipe_framework = build_recipe_framework_from_parser_output(
            parsed_data,
            restriction_profile=restriction_profile,
        ).to_dict()["recipe_framework"]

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
        "serving_size_display": serving_size_display,
        "recipe_framework": recipe_framework,
        "caution_messages": caution_messages,
        "parser_warnings": parser_warnings,
        "preview_filename": preview_filename,
        "session_history_entry": session_history_entry,
        "barcode_input": barcode_input,
        "restriction_profile": restriction_profile or "",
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

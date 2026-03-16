from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
import json

from parser.label_parser import LabelParser


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_IMAGE_PATH = BASE_DIR / "images" / "label.jpg"
CSV_PATH = BASE_DIR / "data" / "ingredients.csv"
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_PATH = OUTPUT_DIR / "parsed_label.json"
HISTORY_PATH = OUTPUT_DIR / "recent_scans.json"
BATCH_OUTPUT_DIR = OUTPUT_DIR / "batch"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def run_parser_for_image(image_path, output_path=None):
    image_path = Path(image_path)
    output_path = Path(output_path) if output_path else OUTPUT_PATH

    if not image_path.exists():
        raise FileNotFoundError(f"Image file not found at {image_path}")

    output_buffer = StringIO()

    with redirect_stdout(output_buffer):
        parser = LabelParser(str(image_path), ingredient_csv=str(CSV_PATH))
        print("\n---- PARSED LABEL SUMMARY ----")
        parser.print_summary()

    parsed_data = parser.to_dict()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(parsed_data, f, indent=2)

    summary_text = output_buffer.getvalue()
    summary_text += f"\nJSON saved to: {output_path}\n"

    return summary_text, parsed_data, output_path


def list_supported_images(folder_path):
    folder_path = Path(folder_path)
    return [
        path for path in sorted(folder_path.iterdir())
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    ]


def get_batch_output_path(image_path):
    image_path = Path(image_path)
    stem = image_path.stem
    output_path = BATCH_OUTPUT_DIR / f"{stem}.json"
    suffix = 1

    while output_path.exists():
        output_path = BATCH_OUTPUT_DIR / f"{stem}_{suffix}.json"
        suffix += 1

    return output_path


def load_recent_history():
    if not HISTORY_PATH.exists():
        return []

    try:
        with HISTORY_PATH.open("r", encoding="utf-8") as f:
            history = json.load(f)
    except (OSError, json.JSONDecodeError):
        return []

    return history if isinstance(history, list) else []


def save_recent_history(history_entries):
    OUTPUT_DIR.mkdir(exist_ok=True)
    with HISTORY_PATH.open("w", encoding="utf-8") as f:
        json.dump(history_entries[:10], f, indent=2)


def build_recent_history_entry(image_path, output_path, parsed_data):
    image_path = Path(image_path)
    output_path = Path(output_path)

    return {
        "image_path": str(image_path),
        "json_path": str(output_path),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "filename": image_path.name,
        "detected_ingredients_count": len(parsed_data.get("detected_ingredients", [])),
        "warning_count": len(parsed_data.get("parser_warnings", [])),
        "likely_product_type": parsed_data.get("diy_suggestion", {}).get(
            "likely_product_type",
            "unknown"
        ),
        "top_ingredients": parsed_data.get("detected_ingredients", [])[:3]
    }


def format_recent_history_label(entry):
    timestamp = entry.get("timestamp", "unknown time")
    filename = entry.get("filename", "unknown file")
    ingredient_count = entry.get("detected_ingredients_count", 0)
    warning_count = entry.get("warning_count", 0)
    product_type = entry.get("likely_product_type", "unknown")

    return (
        f"{timestamp} | {filename} | "
        f"{ingredient_count} ing | {product_type} | {warning_count} warn"
    )


def build_recent_history_preview(entry):
    top_ingredients = entry.get("top_ingredients", [])
    return "\n".join([
        f"Timestamp: {entry.get('timestamp', 'unknown')}",
        f"Filename: {entry.get('filename', 'unknown')}",
        f"Likely Product Type: {entry.get('likely_product_type', 'unknown')}",
        f"Detected Ingredients Count: {entry.get('detected_ingredients_count', 0)}",
        f"Parser Warnings: {entry.get('warning_count', 0)}",
        f"Top Ingredients: {', '.join(top_ingredients) if top_ingredients else 'none'}",
        f"Image Path: {entry.get('image_path', 'unknown')}",
        f"JSON Path: {entry.get('json_path', 'unknown')}"
    ])


def build_summary_from_parsed_data(parsed_data, json_path):
    lines = [
        "---- PARSED LABEL SUMMARY ----",
        "",
        "Loaded from saved JSON export.",
        "",
        "---- INGREDIENTS ----",
        ""
    ]

    ingredients = parsed_data.get("detected_ingredients", [])
    if ingredients:
        lines.extend(f"{index}. {ingredient}" for index, ingredient in enumerate(ingredients, 1))
    else:
        lines.append("No ingredients detected")

    lines.extend(["", "---- NUTRITION ----", ""])
    nutrition = parsed_data.get("extracted_nutrition", {})
    if nutrition:
        lines.extend(f"{key}: {value}" for key, value in nutrition.items())
    else:
        lines.append("No nutrition data found")

    lines.extend(["", f"JSON saved to: {json_path}", ""])
    return "\n".join(lines)


def derive_filter_options(parsed_data):
    metadata = parsed_data.get("ingredient_metadata", [])
    categories = sorted({
        item.get("category") for item in metadata
        if item.get("category")
    })
    risk_flags = sorted({
        flag for item in metadata
        for flag in item.get("risk_flags", [])
    })
    return categories, risk_flags


def filter_ingredient_metadata(parsed_data, selected_category, selected_risk):
    metadata = parsed_data.get("ingredient_metadata", [])
    filtered = []

    for item in metadata:
        if selected_category != "All Categories" and item.get("category") != selected_category:
            continue
        if selected_risk != "All Risk Flags" and selected_risk not in item.get("risk_flags", []):
            continue
        filtered.append(item)

    return filtered


def build_batch_insights_text(batch_results):
    if not batch_results:
        return "No batch insights yet."

    total_files = len(batch_results)
    successes = [item for item in batch_results if item.get("success")]
    failures = [item for item in batch_results if not item.get("success")]

    warning_files = 0
    uncertain_files = 0
    ingredient_counts = Counter()
    risk_flag_counts = Counter()
    product_type_counts = Counter()

    for item in successes:
        parsed_data = item.get("parsed_data", {})

        if parsed_data.get("parser_warnings"):
            warning_files += 1
        if parsed_data.get("uncertain_matches"):
            uncertain_files += 1

        ingredient_counts.update(parsed_data.get("detected_ingredients", []))
        risk_flag_counts.update(parsed_data.get("risk_summary", {}).keys())

        product_type = parsed_data.get("diy_suggestion", {}).get("likely_product_type")
        if product_type:
            product_type_counts.update([product_type])

    lines = [
        f"total files processed: {total_files}",
        f"total successes: {len(successes)}",
        f"total failures: {len(failures)}",
        f"files with parser warnings: {warning_files}",
        f"files with uncertain matches: {uncertain_files}",
        ""
    ]

    if ingredient_counts:
        lines.append("most common detected ingredients:")
        for ingredient, count in ingredient_counts.most_common(5):
            lines.append(f"- {ingredient}: {count}")
    else:
        lines.append("most common detected ingredients: none")

    lines.append("")

    if risk_flag_counts:
        lines.append("most common risk flags:")
        for risk_flag, count in risk_flag_counts.most_common(5):
            lines.append(f"- {risk_flag}: {count}")
    else:
        lines.append("most common risk flags: none")

    lines.append("")

    if product_type_counts:
        lines.append("product type counts:")
        for product_type, count in product_type_counts.most_common():
            lines.append(f"- {product_type}: {count}")
    else:
        lines.append("product type counts: none")

    return "\n".join(lines)

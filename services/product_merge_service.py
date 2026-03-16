from dataclasses import asdict, dataclass
from typing import Any
import json
import sys

from services.barcode_service import BarcodeLookupResult, lookup_product_by_barcode
from services.parser_service import parse_image_to_dict


OCR_TO_DATABASE_NUTRITION_MAP = {
    "serving_size": "serving_size",
    "calories": "calories_kcal",
    "total_fat": "total_fat_g",
    "saturated_fat": "saturated_fat_g",
    "trans_fat": "trans_fat_g",
    "cholesterol": "cholesterol_mg",
    "sodium": "sodium_mg",
    "total_carbohydrate": "total_carbohydrate_g",
    "dietary_fiber": "dietary_fiber_g",
    "total_sugars": "total_sugars_g",
    "protein": "protein_g",
}


@dataclass
class MergedProductResult:
    product_match: dict[str, Any]
    data_sources: dict[str, Any]
    merged_product: dict[str, Any]
    field_comparison: dict[str, Any]
    caution_messages: list[str]

    def to_dict(self):
        return asdict(self)


def normalize_text(value: Any) -> str | None:
    if value in (None, ""):
        return None
    return " ".join(str(value).strip().lower().split())


def normalize_numeric_like(value: Any) -> str | None:
    if value in (None, ""):
        return None

    text = str(value).strip().lower().replace(",", "")
    try:
        number = float(text)
    except ValueError:
        return normalize_text(value)

    if number.is_integer():
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".")


def values_match(database_value: Any, ocr_value: Any) -> bool:
    if database_value in (None, "") or ocr_value in (None, ""):
        return False
    return normalize_numeric_like(database_value) == normalize_numeric_like(ocr_value)


def compare_single_field(database_value: Any, ocr_value: Any, prefer_database: bool = True) -> dict[str, Any]:
    if database_value not in (None, "") and ocr_value not in (None, ""):
        status = "match" if values_match(database_value, ocr_value) else "mismatch"
        merged_value = database_value if prefer_database else ocr_value
        source = "database" if prefer_database else "ocr"
    elif database_value not in (None, ""):
        status = "database_only"
        merged_value = database_value
        source = "database"
    elif ocr_value not in (None, ""):
        status = "supplemented"
        merged_value = ocr_value
        source = "ocr"
    else:
        status = "missing"
        merged_value = None
        source = None

    return {
        "status": status,
        "database_value": database_value,
        "ocr_value": ocr_value,
        "merged_value": merged_value,
        "source": source,
    }


def compare_ingredients(database_ingredients: list[str], ocr_ingredients: list[str]) -> dict[str, Any]:
    database_ingredients = database_ingredients or []
    ocr_ingredients = ocr_ingredients or []

    database_lookup = {normalize_text(item): item for item in database_ingredients if normalize_text(item)}
    ocr_lookup = {normalize_text(item): item for item in ocr_ingredients if normalize_text(item)}

    database_keys = set(database_lookup.keys())
    ocr_keys = set(ocr_lookup.keys())

    matched_keys = sorted(database_keys & ocr_keys)
    database_only_keys = sorted(database_keys - ocr_keys)
    ocr_only_keys = sorted(ocr_keys - database_keys)

    if database_ingredients and ocr_ingredients:
        status = "match" if not database_only_keys and not ocr_only_keys else "mismatch"
        merged_value = database_ingredients
        source = "database"
    elif database_ingredients:
        status = "database_only"
        merged_value = database_ingredients
        source = "database"
    elif ocr_ingredients:
        status = "supplemented"
        merged_value = ocr_ingredients
        source = "ocr"
    else:
        status = "missing"
        merged_value = []
        source = None

    return {
        "status": status,
        "database_value": database_ingredients,
        "ocr_value": ocr_ingredients,
        "merged_value": merged_value,
        "source": source,
        "matched": [database_lookup[key] for key in matched_keys],
        "database_only": [database_lookup[key] for key in database_only_keys],
        "ocr_only": [ocr_lookup[key] for key in ocr_only_keys],
    }


def normalize_database_nutrition(product_record) -> dict[str, Any]:
    if not product_record:
        return {}

    nutrition = product_record.nutrition or {}
    normalized = {}

    serving_size = nutrition.get("serving_size")
    if serving_size not in (None, ""):
        normalized["serving_size"] = serving_size

    for key, value in (nutrition.get("per_serving") or {}).items():
        normalized[key] = value

    return normalized


def build_identity_merge(barcode_result: BarcodeLookupResult, ocr_data: dict[str, Any], requested_barcode: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
    product = barcode_result.product if barcode_result and barcode_result.product else None

    requested_barcode = requested_barcode or (product.barcode if product else None)
    database_identity = {
        "barcode": product.barcode if product else requested_barcode,
        "product_name": product.product_name if product else None,
        "brand": product.brand if product else None,
    }

    merged_identity = {
        "barcode": database_identity["barcode"],
        "product_name": database_identity["product_name"],
        "brand": database_identity["brand"],
    }

    field_comparison = {
        "identity": {
            "barcode": compare_single_field(database_identity["barcode"], requested_barcode),
            "product_name": compare_single_field(database_identity["product_name"], None),
            "brand": compare_single_field(database_identity["brand"], None),
        }
    }

    return merged_identity, field_comparison


def build_nutrition_merge(barcode_result: BarcodeLookupResult, ocr_data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    product = barcode_result.product if barcode_result and barcode_result.product else None
    database_nutrition = normalize_database_nutrition(product)
    ocr_nutrition = ocr_data.get("extracted_nutrition", {}) if ocr_data else {}

    merged_nutrition = {}
    comparison = {}

    all_fields = sorted(set(OCR_TO_DATABASE_NUTRITION_MAP.values()) | set(database_nutrition.keys()))

    reverse_map = {value: key for key, value in OCR_TO_DATABASE_NUTRITION_MAP.items()}

    for database_field in all_fields:
        ocr_field = reverse_map.get(database_field)
        ocr_value = ocr_nutrition.get(ocr_field) if ocr_field else None
        database_value = database_nutrition.get(database_field)

        field_result = compare_single_field(database_value, ocr_value)
        comparison[database_field] = field_result

        if field_result["merged_value"] not in (None, "", []):
            merged_nutrition[database_field] = field_result["merged_value"]

    return merged_nutrition, {"nutrition": comparison}


def build_ingredient_merge(barcode_result: BarcodeLookupResult, ocr_data: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    product = barcode_result.product if barcode_result and barcode_result.product else None
    database_ingredients = product.ingredients if product else []
    ocr_ingredients = ocr_data.get("detected_ingredients", []) if ocr_data else []

    ingredient_comparison = compare_ingredients(database_ingredients, ocr_ingredients)
    return ingredient_comparison["merged_value"], {"ingredients": ingredient_comparison}


def build_data_sources(barcode_result: BarcodeLookupResult, ocr_data: dict[str, Any]) -> dict[str, Any]:
    database_found = bool(barcode_result and barcode_result.status == "found" and barcode_result.product)
    return {
        "database": {
            "available": database_found,
            "source": barcode_result.source if barcode_result else None,
            "status": barcode_result.status if barcode_result else "not_requested",
        },
        "ocr": {
            "available": bool(ocr_data),
            "warnings_count": len((ocr_data or {}).get("parser_warnings", [])),
            "uncertain_matches_count": len((ocr_data or {}).get("uncertain_matches", [])),
        },
    }


def build_product_match(barcode_result: BarcodeLookupResult) -> dict[str, Any]:
    if not barcode_result:
        return {"status": "not_requested", "source": None}

    return {
        "status": barcode_result.status,
        "source": barcode_result.source,
        "found": barcode_result.status == "found",
        "error_message": barcode_result.error_message,
    }


def build_caution_messages(barcode_result: BarcodeLookupResult, ocr_data: dict[str, Any], field_comparison: dict[str, Any]) -> list[str]:
    cautions = []

    if not barcode_result or barcode_result.status != "found":
        cautions.append("No barcode database match exists. OCR data remains the primary source.")
    else:
        nutrition_comparison = field_comparison.get("nutrition", {})
        ingredients_comparison = field_comparison.get("ingredients", {})

        nutrition_differences = [
            key for key, value in nutrition_comparison.items()
            if value.get("status") == "mismatch"
        ]
        ingredient_mismatch = ingredients_comparison.get("status") == "mismatch"

        if nutrition_differences or ingredient_mismatch:
            cautions.append("Database match found, but some OCR label values differ from source data.")
            cautions.append("Nutrition values may vary slightly based on OCR and source data.")

    if ocr_data and (ocr_data.get("parser_warnings") or ocr_data.get("uncertain_matches")):
        cautions.append("OCR confidence was limited for parts of this label.")

    return cautions


def merge_product_data(
    barcode_result: BarcodeLookupResult | None = None,
    ocr_data: dict[str, Any] | None = None,
    requested_barcode: str | None = None,
) -> MergedProductResult:
    ocr_data = ocr_data or {}

    merged_identity, identity_comparison = build_identity_merge(
        barcode_result,
        ocr_data,
        requested_barcode,
    )
    merged_nutrition, nutrition_comparison = build_nutrition_merge(barcode_result, ocr_data)
    merged_ingredients, ingredient_comparison = build_ingredient_merge(barcode_result, ocr_data)

    field_comparison = {}
    field_comparison.update(identity_comparison)
    field_comparison.update(nutrition_comparison)
    field_comparison.update(ingredient_comparison)

    merged_product = {
        **merged_identity,
        "ingredients": merged_ingredients,
        "nutrition": merged_nutrition,
        "ocr_reference": ocr_data if ocr_data else None,
    }

    return MergedProductResult(
        product_match=build_product_match(barcode_result),
        data_sources=build_data_sources(barcode_result, ocr_data),
        merged_product=merged_product,
        field_comparison=field_comparison,
        caution_messages=build_caution_messages(barcode_result, ocr_data, field_comparison),
    )


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print("Usage: python -m services.product_merge_service <barcode> <image_path>")
        return 1

    barcode = argv[1]
    image_path = argv[2]

    barcode_result = lookup_product_by_barcode(barcode, include_raw_payload=False)
    ocr_data, _ = parse_image_to_dict(image_path)
    merged = merge_product_data(
        barcode_result=barcode_result,
        ocr_data=ocr_data,
        requested_barcode=barcode,
    )

    print(json.dumps(merged.to_dict(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

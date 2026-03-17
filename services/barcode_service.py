from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


OPEN_FOOD_FACTS_SOURCE = "open_food_facts"
OPEN_FOOD_FACTS_API_URL = "https://world.openfoodfacts.net/api/v2/product/{barcode}"
OPEN_FOOD_FACTS_FIELDS = [
    "code",
    "product_name",
    "product_name_en",
    "brands",
    "ingredients",
    "ingredients_text",
    "ingredients_text_en",
    "serving_size",
    "nutriments",
]
DEFAULT_USER_AGENT = "diy-label-reader/0.1 (local prototype)"


@dataclass
class ProductRecord:
    barcode: str
    product_name: str | None
    brand: str | None
    ingredients: list[str]
    nutrition: dict[str, Any]
    source: str
    raw_source_payload: dict[str, Any] | None = None

    def to_dict(self):
        return asdict(self)


@dataclass
class BarcodeLookupResult:
    status: str
    source: str
    product: ProductRecord | None = None
    error_message: str | None = None
    raw_source_payload: dict[str, Any] | None = None

    def to_dict(self):
        data = asdict(self)
        if self.product is not None:
            data["product"] = self.product.to_dict()
        return data


def normalize_barcode(barcode: str) -> str:
    normalized = "".join(ch for ch in str(barcode).strip() if ch.isdigit())
    return normalized


def build_open_food_facts_url(barcode: str) -> str:
    query = urlencode({"fields": ",".join(OPEN_FOOD_FACTS_FIELDS)})
    return OPEN_FOOD_FACTS_API_URL.format(barcode=barcode) + "?" + query


def fetch_json(url: str, timeout: int | None = None, user_agent: str | None = None) -> dict[str, Any]:
    timeout = timeout or int(os.environ.get("BARCODE_LOOKUP_TIMEOUT_SECONDS", "10"))
    user_agent = user_agent or os.environ.get("BARCODE_LOOKUP_USER_AGENT", DEFAULT_USER_AGENT)

    request = Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": "application/json",
        },
    )

    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def normalize_ingredients(product_payload: dict[str, Any]) -> list[str]:
    ingredients = []
    ingredients_list = product_payload.get("ingredients")

    if isinstance(ingredients_list, list):
        for item in ingredients_list:
            if isinstance(item, dict):
                name = (
                    item.get("text")
                    or item.get("id")
                    or item.get("ingredient")
                )
                if name:
                    cleaned = str(name).strip()
                    if cleaned and cleaned not in ingredients:
                        ingredients.append(cleaned)

    if ingredients:
        return ingredients

    ingredient_text = (
        product_payload.get("ingredients_text_en")
        or product_payload.get("ingredients_text")
    )

    if not ingredient_text:
        return []

    for part in str(ingredient_text).split(","):
        cleaned = part.strip()
        if cleaned and cleaned not in ingredients:
            ingredients.append(cleaned)

    return ingredients


def normalize_nutrition(product_payload: dict[str, Any]) -> dict[str, Any]:
    nutriments = product_payload.get("nutriments", {})
    if not isinstance(nutriments, dict):
        nutriments = {}

    fields = {
        "calories_kcal": ("energy-kcal_serving", "energy-kcal"),
        "total_fat_g": ("fat_serving", "fat"),
        "saturated_fat_g": ("saturated-fat_serving", "saturated-fat"),
        "trans_fat_g": ("trans-fat_serving", "trans-fat"),
        "cholesterol_mg": ("cholesterol_serving", "cholesterol"),
        "sodium_mg": ("sodium_serving", "sodium"),
        "total_carbohydrate_g": ("carbohydrates_serving", "carbohydrates"),
        "dietary_fiber_g": ("fiber_serving", "fiber"),
        "total_sugars_g": ("sugars_serving", "sugars"),
        "protein_g": ("proteins_serving", "proteins"),
    }

    normalized = {
        "serving_size": product_payload.get("serving_size"),
        "per_serving": {},
        "per_100g": {},
    }

    for output_key, (serving_key, per_100g_key) in fields.items():
        serving_value = nutriments.get(serving_key)
        if serving_value not in (None, ""):
            normalized["per_serving"][output_key] = serving_value

        per_100g_value = nutriments.get(per_100g_key)
        if per_100g_value not in (None, ""):
            normalized["per_100g"][output_key] = per_100g_value

    if not normalized["per_serving"]:
        normalized["per_serving"] = {}
    if not normalized["per_100g"]:
        normalized["per_100g"] = {}

    return normalized


def normalize_product_record(
    barcode: str,
    product_payload: dict[str, Any],
    source: str = OPEN_FOOD_FACTS_SOURCE,
    include_raw_payload: bool = True,
) -> ProductRecord:
    product_name = (
        product_payload.get("product_name")
        or product_payload.get("product_name_en")
    )
    brand = product_payload.get("brands")

    return ProductRecord(
        barcode=barcode,
        product_name=product_name,
        brand=brand,
        ingredients=normalize_ingredients(product_payload),
        nutrition=normalize_nutrition(product_payload),
        source=source,
        raw_source_payload=product_payload if include_raw_payload else None,
    )


def lookup_product_by_barcode(
    barcode: str,
    fetcher: Callable[[str], dict[str, Any]] | None = None,
    include_raw_payload: bool = True,
) -> BarcodeLookupResult:
    normalized_barcode = normalize_barcode(barcode)

    if len(normalized_barcode) < 8:
        return BarcodeLookupResult(
            status="invalid_barcode",
            source=OPEN_FOOD_FACTS_SOURCE,
            error_message="Barcode must contain at least 8 digits.",
        )

    fetcher = fetcher or fetch_json
    url = build_open_food_facts_url(normalized_barcode)

    try:
        payload = fetcher(url)
    except HTTPError as exc:
        return BarcodeLookupResult(
            status="lookup_failed",
            source=OPEN_FOOD_FACTS_SOURCE,
            error_message=f"Barcode lookup HTTP error: {exc.code}",
        )
    except URLError as exc:
        return BarcodeLookupResult(
            status="lookup_failed",
            source=OPEN_FOOD_FACTS_SOURCE,
            error_message=f"Barcode lookup network error: {exc.reason}",
        )
    except Exception as exc:
        return BarcodeLookupResult(
            status="lookup_failed",
            source=OPEN_FOOD_FACTS_SOURCE,
            error_message=f"Barcode lookup failed: {exc}",
        )

    if not isinstance(payload, dict):
        return BarcodeLookupResult(
            status="lookup_failed",
            source=OPEN_FOOD_FACTS_SOURCE,
            error_message="Barcode lookup returned an unexpected payload.",
        )

    status = payload.get("status")
    product_payload = payload.get("product")

    if status != 1 or not isinstance(product_payload, dict):
        return BarcodeLookupResult(
            status="not_found",
            source=OPEN_FOOD_FACTS_SOURCE,
            error_message=payload.get("status_verbose", "Product not found in barcode database."),
            raw_source_payload=payload if include_raw_payload else None,
        )

    product = normalize_product_record(
        normalized_barcode,
        product_payload,
        include_raw_payload=include_raw_payload,
    )

    return BarcodeLookupResult(
        status="found",
        source=OPEN_FOOD_FACTS_SOURCE,
        product=product,
        raw_source_payload=payload if include_raw_payload else None,
    )


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python -m services.barcode_service <barcode>")
        return 1

    result = lookup_product_by_barcode(argv[1])
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

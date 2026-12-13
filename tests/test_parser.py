import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import main
from main import (UnsafeRequestError, filter_changed_products, filter_fingerprinted_products,
                  parse_and_validate_products, verify_safe_public_domain)


@pytest.fixture
def sample():
    return json.loads((Path(__file__).parent / "sample_products.json").read_text(encoding="utf-8"))


def test_price_drop_and_inventory_change(sample):
    previous = {
        "trail-shell-jacket": {"price": 140.0, "available": True},
        "merino-hiking-sock": {"price": 18.0, "available": False},
    }
    products = parse_and_validate_products(sample, "demo_store_01", "USD", [], previous)
    assert [p["change_type"] for p in products] == ["price_drop", "restock"]
    assert products[0]["price"] == 120.0
    assert products[1]["available"] is True
    assert products[0]["price_delta"] == -20.0
    assert products[0]["restock_alert"] is False
    assert products[1]["price_delta"] == 0.0
    assert products[1]["restock_alert"] is True


def test_commercial_derivatives_handle_missing_and_malformed_history(sample):
    previous = {
        "trail-shell-jacket": {"price": "bad", "available": "false"},
        "merino-hiking-sock": {"price": None, "available": False},
    }
    products = parse_and_validate_products(sample, "demo_store_01", "USD", [], previous)
    assert products[0]["price_delta"] is None
    assert products[0]["restock_alert"] is False
    assert products[1]["price_delta"] is None
    assert products[1]["restock_alert"] is True


def test_named_fingerprint_filter_emits_new_price_and_stock_versions(sample):
    products = parse_and_validate_products(sample, "demo_store_01", "USD", [], {})
    emitted, history = filter_fingerprinted_products(products, [])
    assert len(emitted) == 2
    repeated, history = filter_fingerprinted_products(products, history)
    assert repeated == []
    changed = [dict(products[0], price=products[0]["price"] + 1),
               dict(products[1], available=not products[1]["available"])]
    emitted, history = filter_fingerprinted_products(changed, history)
    assert emitted == changed
    _, capped = filter_fingerprinted_products(products, [], capacity=1)
    assert len(capped) == 1


def test_named_store_permission_failure_falls_back_without_raising(monkeypatch):
    actor = SimpleNamespace(
        open_key_value_store=AsyncMock(side_effect=PermissionError("limited token")),
        log=Mock(),
    )
    monkeypatch.setattr(main, "Actor", actor)
    store, fingerprints = __import__("asyncio").run(main._open_named_dedup_store("restricted-store"))
    assert store is None
    assert fingerprints == []
    actor.log.warning.assert_called_once()


def test_named_store_write_permission_failure_is_nonfatal(monkeypatch):
    store = type("Store", (), {"set_value": AsyncMock(side_effect=PermissionError("limited token"))})()
    actor = SimpleNamespace(log=Mock())
    monkeypatch.setattr(main, "Actor", actor)
    assert __import__("asyncio").run(main._save_named_fingerprints(store, ["fp"])) is False
    actor.log.warning.assert_called_once()


def test_new_arrival_and_handle_filter(sample):
    products = parse_and_validate_products(sample, "demo_store_01", "USD",
                                           ["merino-hiking-sock"], {})
    assert len(products) == 1
    assert products[0]["change_type"] == "new_arrival"


def test_rejects_private_ip():
    with pytest.raises(UnsafeRequestError):
        verify_safe_public_domain("127.0.0.1")


def test_rejects_unlisted_source(sample):
    with pytest.raises(ValueError):
        parse_and_validate_products(sample, "attacker", "USD", [], {})


def test_discount_uses_each_variant_and_matches_product_price(sample):
    cheapest, other = sample["products"][0]["variants"]
    cheapest.update(price="75.00", compare_at_price="100.00")
    other["compare_at_price"] = "150.127"

    product, _ = parse_and_validate_products(sample, "demo_store_01", "USD", [], {})
    cheapest, other = product["variants"]
    assert product["price"] == 75.0
    assert product["discount_amount"] == cheapest["discount_amount"] == 25.0
    assert product["discount_pct"] == cheapest["discount_pct"] == 25.0
    assert other["discount_amount"] == 25.13
    assert other["discount_pct"] == 16.7


@pytest.mark.parametrize("compare_at_price", [None, "", "invalid", "120.00", "100.00", "inf", "nan", 10**400])
def test_no_discount_on_cheapest_variant(sample, compare_at_price):
    cheapest, other = sample["products"][0]["variants"]
    cheapest["compare_at_price"] = compare_at_price
    other["compare_at_price"] = "150.00"

    product, missing_compare_at = parse_and_validate_products(sample, "demo_store_01", "USD", [], {})
    for row in (product, product["variants"][0], missing_compare_at, missing_compare_at["variants"][0]):
        assert row["discount_amount"] is None
        assert row["discount_pct"] is None
    assert product["variants"][1]["discount_amount"] == 25.0


@pytest.mark.parametrize(("published_at", "created_at", "expected"), [
    ("2026-12-08T23:30:00-05:00", "2026-12-02T00:00:00Z", 0),
    ("2026-12-09T00:30:00+08:00", None, 1),
    (None, "2026-12-02T00:00:00Z", 7),
    ("invalid", "2026-12-06T23:30:00", 3),
    ([], None, None),
    (None, "", None),
])
def test_listing_age_uses_utc_dates_and_falls_back_to_creation(sample, monkeypatch, published_at, created_at, expected):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            assert tz is timezone.utc
            return cls(2026, 12, 9, tzinfo=tz)

    monkeypatch.setattr(main, "datetime", FixedDatetime)
    sample["products"][0].update(published_at=published_at, created_at=created_at)

    product, missing_dates = parse_and_validate_products(sample, "demo_store_01", "USD", [], {})
    assert product["days_since_published"] == expected
    assert missing_dates["days_since_published"] is None


def test_stock_counts_include_only_validated_variants(sample):
    sample["products"][0]["variants"].extend([
        {"price": "130.00", "available": False, "inventory_quantity": 5},
        {"price": "130.00", "available": None, "inventory_quantity": 5},
        {"price": "130.00", "inventory_quantity": None},
        {"price": "130.00", "inventory_quantity": 3},
        {"price": "130.00", "inventory_quantity": float("inf")},
        {"price": None, "available": True},
        None,
    ])
    sample["products"][1]["variants"] = [{"price": "18.00", "available": False}]
    sample["products"].append({"handle": "missing-variants", "title": "Missing variants", "variants": None})

    product, out_of_stock = parse_and_validate_products(sample, "demo_store_01", "USD", [], {})
    assert product["in_stock_variants_count"] == 4
    assert product["total_variants_count"] == 7
    assert out_of_stock["in_stock_variants_count"] == 0
    assert out_of_stock["total_variants_count"] == 1


def test_price_range_filters_variants_and_products(sample):
    sample["products"][0]["variants"].extend([
        {"price": "50.00", "available": True},
        {"price": "200.00", "available": True},
    ])
    products = parse_and_validate_products(sample, "demo_store_01", "USD", [], {}, min_price=100, max_price=125)
    assert [product["handle"] for product in products] == ["trail-shell-jacket"]
    assert [variant["price"] for variant in products[0]["variants"]] == [120.0, 125.0]
    assert products[0]["price"] == 120.0


def test_only_discounted_uses_discount_of_selected_price_variant(sample):
    sample["products"][0]["variants"][1]["compare_at_price"] = "150.00"
    sample["products"][1]["variants"][0]["compare_at_price"] = "20.00"
    products = parse_and_validate_products(sample, "demo_store_01", "USD", [], {}, only_discounted=True)
    assert [product["handle"] for product in products] == ["merino-hiking-sock"]


def test_listing_age_threshold_includes_boundary_and_skips_missing_age(sample, monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 9, tzinfo=tz)

    monkeypatch.setattr(main, "datetime", FixedDatetime)
    sample["products"][0]["published_at"] = "2026-12-02T00:00:00Z"
    sample["products"][1]["published_at"] = "2026-12-01T00:00:00Z"
    products = parse_and_validate_products(
        sample, "demo_store_01", "USD", [], {}, max_days_since_published=7
    )
    assert [product["handle"] for product in products] == ["trail-shell-jacket"]


def test_include_tags_is_case_insensitive_and_matches_any_tag(sample):
    sample["products"][0]["tags"] = "Summer, Clearance"
    sample["products"][1]["tags"] = ["Winter"]
    products = parse_and_validate_products(
        sample, "demo_store_01", "USD", [], {}, include_tags=["CLEARANCE", "sale"]
    )
    assert [product["handle"] for product in products] == ["trail-shell-jacket"]


def test_default_filter_arguments_allow_full_catalog(sample):
    products = parse_and_validate_products(sample, "demo_store_01", "USD", [], {})
    assert [product["handle"] for product in products] == [
        "trail-shell-jacket", "merino-hiking-sock"
    ]


def test_cross_run_state_emits_new_then_skips_unchanged(sample):
    products = parse_and_validate_products(sample, "demo_store_01", "USD", [], {})
    emitted, history = filter_changed_products(products, {}, "shop.example")
    assert [item["change_type"] for item in emitted] == ["new", "new"]
    emitted, history = filter_changed_products(products, history, "shop.example")
    assert emitted == []
    assert [item["change_type"] for item in products] == ["unchanged", "unchanged"]


def test_cross_run_state_detects_price_and_stock_changes(sample):
    products = parse_and_validate_products(sample, "demo_store_01", "USD", [], {})
    _, history = filter_changed_products(products, {}, "shop.example")
    products[0]["price"] += 1
    products[1]["available"] = False
    emitted, _ = filter_changed_products(products, history, "shop.example")
    assert [product["change_type"] for product in emitted] == ["price_changed", "stock_changed"]


def test_restock_alert_does_not_create_a_second_state_change(sample):
    old_snapshot = {
        "trail-shell-jacket": {"price": 120.0, "available": True},
        "merino-hiking-sock": {"price": 18.0, "available": False},
    }
    prior = parse_and_validate_products(sample, "demo_store_01", "USD", [], old_snapshot)
    prior[1]["available"] = False
    _, history = filter_changed_products(prior, {}, "shop.example")
    restocked = parse_and_validate_products(sample, "demo_store_01", "USD", [], old_snapshot)
    assert restocked[1]["restock_alert"] is True
    _, history = filter_changed_products(restocked, history, "shop.example")
    after_restock = {**old_snapshot, "merino-hiking-sock": {"price": 18.0, "available": True}}
    unchanged = parse_and_validate_products(sample, "demo_store_01", "USD", [], after_restock)
    assert unchanged[1]["restock_alert"] is False
    emitted, _ = filter_changed_products(unchanged, history, "shop.example")
    assert emitted == []


def test_cross_run_state_disabled_emits_unchanged_and_caps_history(sample):
    products = parse_and_validate_products(sample, "demo_store_01", "USD", [], {})
    _, history = filter_changed_products(products, {}, "shop.example")
    emitted, _ = filter_changed_products(products, history, "shop.example", only_emit_changes=False)
    assert len(emitted) == len(products)
    assert all(product["change_type"] == "unchanged" for product in emitted)
    _, capped = filter_changed_products(products, {}, "shop.example", capacity=1)
    assert len(capped) == 1

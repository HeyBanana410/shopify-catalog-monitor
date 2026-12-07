import json
from pathlib import Path

import pytest

from main import UnsafeRequestError, parse_and_validate_products, verify_safe_public_domain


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

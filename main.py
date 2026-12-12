"""Safe, allowlisted Shopify public catalog monitor for Apify."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import hashlib
import socket
from datetime import date, datetime, timezone
from collections import OrderedDict
from math import isfinite
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from apify import Actor

BASE_DIR = Path(__file__).resolve().parent
with (BASE_DIR / "sources_config.json").open(encoding="utf-8") as _f:
    APPROVED_SOURCES: dict[str, dict[str, Any]] = json.load(_f)


class UnsafeRequestError(ValueError):
    """Raised when a target fails the public-domain safety policy."""


def verify_safe_public_domain(domain: str) -> bool:
    """Require a valid host whose every DNS answer is a global IP address."""
    if not isinstance(domain, str) or not domain or domain.strip() != domain:
        raise UnsafeRequestError("Invalid domain")
    if any(c in domain for c in "/\\@:#") or domain in {".", ".."}:
        raise UnsafeRequestError("Expected a hostname, not a URL or address with a port")
    try:
        answers = socket.getaddrinfo(domain, 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise UnsafeRequestError("Domain did not resolve") from exc
    if not answers:
        raise UnsafeRequestError("Domain did not resolve")
    for answer in answers:
        try:
            address = ipaddress.ip_address(answer[4][0].split("%", 1)[0])
        except ValueError as exc:
            raise UnsafeRequestError("DNS returned an invalid address") from exc
        if not address.is_global:
            raise UnsafeRequestError("Non-public IP address rejected")
    return True


def _valid_currency(currency: str) -> bool:
    return isinstance(currency, str) and bool(re.fullmatch(r"[A-Z]{3}", currency))


def _discount_metrics(price: float, compare_at_price: Any) -> tuple[float | None, float | None]:
    if isinstance(compare_at_price, bool):
        return None, None
    try:
        original_price = float(compare_at_price)
    except (TypeError, ValueError, OverflowError):
        return None, None
    if not isfinite(original_price) or original_price <= price:
        return None, None
    amount = original_price - price
    return round(amount, 2), round(amount / original_price * 100, 1)


def _days_since_published(product: dict[str, Any], today: date) -> int | None:
    for field in ("published_at", "created_at"):
        value = product.get(field)
        if not isinstance(value, str):
            continue
        try:
            timestamp = datetime.fromisoformat(value.strip())
            if timestamp.tzinfo is not None:
                timestamp = timestamp.astimezone(timezone.utc)
        except (ValueError, OverflowError):
            continue
        return (today - timestamp.date()).days
    return None


def _product_state(product: dict[str, Any], store_domain: str) -> dict[str, Any]:
    variants = sorted(
        ((str(variant.get("id") or product["handle"]), variant["price"], variant["available"])
         for variant in product["variants"]),
        key=lambda item: item[0],
    )
    fingerprint = json.dumps(
        {key: value for key, value in product.items()
         if key not in {"change_type", "price_delta", "restock_alert"}},
        sort_keys=True, default=str, separators=(",", ":"),
    )
    return {
        "price": product["price"],
        "available": product["available"],
        "variants": variants,
        "hash": hashlib.sha256(fingerprint.encode("utf-8")).hexdigest(),
        "store_domain": store_domain,
    }


MAX_FINGERPRINTS = 50_000
FINGERPRINTS_KEY = "seen_fingerprints.json"


def product_fingerprint(product: dict[str, Any]) -> str:
    """Identify a product version by stable product ID, price, and stock state."""
    unique_id = product.get("id") or product.get("handle")
    value = [product.get("source_id"), unique_id, product.get("price"), product.get("available")]
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def filter_fingerprinted_products(products: list[dict[str, Any]], seen: Any,
                                  capacity: int = MAX_FINGERPRINTS) -> tuple[list[dict[str, Any]], list[str]]:
    ordered = list(dict.fromkeys(value for value in seen if isinstance(value, str))) if isinstance(seen, list) else []
    known = set(ordered)
    emitted = []
    for product in products:
        fingerprint = product_fingerprint(product)
        if fingerprint not in known:
            emitted.append(product)
            ordered.append(fingerprint)
            known.add(fingerprint)
    return emitted, ordered[-max(0, capacity):] if capacity else []


async def _open_named_dedup_store(name: str):
    try:
        store = await Actor.open_key_value_store(name=name)
        raw = await store.get_value(FINGERPRINTS_KEY)
        if isinstance(raw, str):
            raw = json.loads(raw)
        return store, raw if isinstance(raw, list) else []
    except Exception as exc:
        Actor.log.warning("Named dedup store unavailable; emitting all products: %s", exc)
        return None, []


async def _save_named_fingerprints(store: Any, fingerprints: list[str]) -> bool:
    try:
        await store.set_value(FINGERPRINTS_KEY, json.dumps(fingerprints[-MAX_FINGERPRINTS:]))
        return True
    except Exception as exc:
        Actor.log.warning("Could not update named dedup store; emitting remaining products: %s", exc)
        return False


def filter_changed_products(products: list[dict[str, Any]], history: dict[str, Any], store_domain: str,
                             only_emit_changes: bool = True, capacity: int = 50_000
                             ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Label state changes and retain the newest bounded product history."""
    records: OrderedDict[str, Any] = OrderedDict(history if isinstance(history, dict) else {})
    emitted: list[dict[str, Any]] = []
    for product in products:
        key = f"{store_domain}:{product.get('id') or product['handle']}"
        current = _product_state(product, store_domain)
        previous = records.get(key)
        if previous is None:
            change = "new"
        elif previous.get("price") != current["price"]:
            change = "price_changed"
        elif previous.get("available") != current["available"] or previous.get("variants") != current["variants"]:
            change = "stock_changed"
        elif previous.get("hash") != current["hash"]:
            change = "stock_changed"
        else:
            change = "unchanged"
        product["change_type"] = change
        records.pop(key, None)
        records[key] = current
        if not only_emit_changes or change != "unchanged":
            emitted.append(product)
    while len(records) > capacity:
        records.popitem(last=False)
    return emitted, dict(records)


def parse_and_validate_products(
    raw_data: dict[str, Any], source_id: str, currency: str,
    target_handles: list[str] | None, prev_snapshot: dict[str, Any] | None,
    min_price: float | None = None, max_price: float | None = None,
    only_discounted: bool = False, max_days_since_published: int | None = None,
    include_tags: list[str] | None = None,
    store_domain: str | None = None,
) -> list[dict[str, Any]]:
    """Validate Shopify /products.json payload and calculate per-product deltas."""
    if source_id not in APPROVED_SOURCES:
        raise ValueError("source_id is not allowlisted")
    if not _valid_currency(currency):
        raise ValueError("Invalid ISO-style currency code")
    products = raw_data.get("products") if isinstance(raw_data, dict) else None
    if not isinstance(products, list):
        raise ValueError("Expected a Shopify products array")
    prev_snapshot = prev_snapshot or {}
    wanted = set(target_handles or [])
    included_tags = {tag.strip().casefold() for tag in (include_tags or []) if isinstance(tag, str)}
    today = datetime.now(timezone.utc).date()
    results: list[dict[str, Any]] = []
    for product in products:
        if not isinstance(product, dict):
            continue
        handle = product.get("handle")
        title = product.get("title")
        if not isinstance(handle, str) or not handle or (wanted and handle not in wanted):
            continue
        if not isinstance(title, str) or len(title.strip()) < 2:
            continue
        if included_tags:
            raw_tags = product.get("tags", [])
            if isinstance(raw_tags, str):
                product_tags = {tag.strip().casefold() for tag in raw_tags.split(",") if tag.strip()}
            elif isinstance(raw_tags, list):
                product_tags = {tag.strip().casefold() for tag in raw_tags if isinstance(tag, str) and tag.strip()}
            else:
                product_tags = set()
            if not included_tags.intersection(product_tags):
                continue
        variants = product.get("variants")
        if not isinstance(variants, list) or not variants:
            continue
        valid_variants = []
        for variant in variants:
            if not isinstance(variant, dict):
                continue
            try:
                price = float(variant.get("price"))
            except (TypeError, ValueError, OverflowError):
                continue
            if not 0 < price <= 1_000_000:
                continue
            variant_currency = variant.get("currency", currency)
            if not _valid_currency(variant_currency) or variant_currency != currency:
                continue
            qty = variant.get("inventory_quantity", 0)
            if isinstance(qty, bool) or not isinstance(qty, (int, float)) or qty < 0:
                qty = 0
            if isinstance(qty, float) and not isfinite(qty):
                qty = 0
            discount_amount, discount_pct = _discount_metrics(price, variant.get("compare_at_price"))
            raw_available = variant.get("available")
            available = raw_available if isinstance(raw_available, bool) else qty > 0
            valid_variants.append({"id": variant.get("id"), "price": price,
                                   "available": available,
                                   "inventory_quantity": int(qty),
                                   "discount_amount": discount_amount, "discount_pct": discount_pct})
        valid_variants = [
            variant for variant in valid_variants
            if (min_price is None or variant["price"] >= min_price)
            and (max_price is None or variant["price"] <= max_price)
        ]
        if not valid_variants:
            continue
        lowest_price_variant = min(valid_variants, key=lambda variant: variant["price"])
        price = lowest_price_variant["price"]
        in_stock_variants_count = sum(v["available"] for v in valid_variants)
        available = in_stock_variants_count > 0
        discount_pct = lowest_price_variant["discount_pct"]
        days_since_published = _days_since_published(product, today)
        if only_discounted and (discount_pct is None or discount_pct <= 0):
            continue
        if (max_days_since_published is not None
                and (days_since_published is None or days_since_published > max_days_since_published)):
            continue
        old = prev_snapshot.get(f"{store_domain}:{product.get('id') or handle}", prev_snapshot.get(handle))
        if not isinstance(old, dict):
            old = None
        old_price = None
        if isinstance(old, dict) and not isinstance(old.get("price"), bool):
            try:
                candidate = float(old.get("price"))
                old_price = candidate if isfinite(candidate) else None
            except (TypeError, ValueError, OverflowError):
                pass
        price_delta = round(price - old_price, 2) if old_price is not None else None
        restock_alert = bool(isinstance(old, dict) and old.get("available") is False and available is True)
        old_available = old.get("available") if old is not None else None
        if old is None:
            change = "new_arrival"
        elif old_available is False and available:
            change = "restock"
        elif old_available is True and not available:
            change = "out_of_stock"
        elif old_price is not None and price < old_price:
            change = "price_drop"
        elif old_price is not None and price > old_price:
            change = "price_increase"
        else:
            change = "unchanged"
        results.append({"source_id": source_id, "handle": handle, "title": title.strip(),
                        "price": price, "currency": currency, "available": available,
                        "variants": valid_variants, "change_type": change,
                        "discount_amount": lowest_price_variant["discount_amount"],
                        "discount_pct": lowest_price_variant["discount_pct"],
                        "price_delta": price_delta,
                        "restock_alert": restock_alert,
                        "days_since_published": days_since_published,
                        "in_stock_variants_count": in_stock_variants_count,
                        "total_variants_count": len(valid_variants)})
    return results


async def _fetch_products(source: dict[str, Any], use_proxy: bool) -> dict[str, Any]:
    domain = source["allowed_domain"]
    verify_safe_public_domain(domain)
    proxy_url = None
    if use_proxy:
        proxy_configuration = await Actor.create_proxy_configuration()
        if proxy_configuration is None:
            raise RuntimeError("Apify Proxy was requested but is unavailable")
        proxy_url = await proxy_configuration.new_url()
    url = f"https://{domain}{source['endpoint_path']}"
    async with httpx.AsyncClient(proxy=proxy_url, timeout=20.0, follow_redirects=False) as client:
        response = await client.get(url, headers={"Accept": "application/json"})
        if response.status_code in {301, 302, 307, 308}:
            raise UnsafeRequestError("Redirects are blocked by the safety policy")
        response.raise_for_status()
        return response.json()


async def main() -> None:
    async with Actor:
        user_input = await Actor.get_input() or {}
        source_id = user_input.get("source_id", "demo_store_01")
        if source_id not in APPROVED_SOURCES:
            raise ValueError("source_id is not allowlisted")
        source = APPROVED_SOURCES[source_id]
        only_emit_changes = user_input.get("only_emit_changes", user_input.get("deduplicate_across_runs", True))
        if not isinstance(only_emit_changes, bool):
            raise ValueError("only_emit_changes must be a boolean")
        # Internal canary flag is intentionally omitted from the public input schema.
        is_canary = bool(user_input.get("is_canary", False))
        handles = user_input.get("product_handles", [])
        if not isinstance(handles, list) or any(not isinstance(h, str) for h in handles):
            raise ValueError("product_handles must be an array of strings")
        min_price = user_input.get("min_price")
        max_price = user_input.get("max_price")
        for field, value in (("min_price", min_price), ("max_price", max_price)):
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                      or not isfinite(value) or value < 0):
                raise ValueError(f"{field} must be a non-negative number or null")
        only_discounted = user_input.get("only_discounted", False)
        if not isinstance(only_discounted, bool):
            raise ValueError("only_discounted must be a boolean")
        max_days_since_published = user_input.get("max_days_since_published")
        if (max_days_since_published is not None
                and (isinstance(max_days_since_published, bool)
                     or not isinstance(max_days_since_published, int))):
            raise ValueError("max_days_since_published must be an integer or null")
        include_tags = user_input.get("include_tags", [])
        if not isinstance(include_tags, list) or any(not isinstance(tag, str) for tag in include_tags):
            raise ValueError("include_tags must be an array of strings")
        raw = await _fetch_products(source, bool(user_input.get("use_proxy", False)))
        products = parse_and_validate_products(raw, source_id, source["currency"],
                                               handles, await _load_snapshot(source_id),
                                               min_price=min_price, max_price=max_price,
                                               only_discounted=only_discounted,
                                               max_days_since_published=max_days_since_published,
                                               include_tags=include_tags,
                                               store_domain=source["allowed_domain"])
        products = products[:int(source["max_items_per_run"])]
        snapshot = snapshot_from_products(products)
        store_name = user_input.get("dedupStoreName", "")
        if not isinstance(store_name, str):
            raise ValueError("dedupStoreName must be a string")
        store_name = store_name.strip()
        dedup_store = None
        if store_name:
            dedup_store, seen_fingerprints = await _open_named_dedup_store(store_name)
        if dedup_store is not None:
            emitted, updated_fingerprints = filter_fingerprinted_products(products, seen_fingerprints)
            emitted_fingerprints = {product_fingerprint(p) for p in emitted}
            skipped = [p for p in products if product_fingerprint(p) not in emitted_fingerprints]
            try:
                await _save_snapshot(source_id, snapshot)
            except Exception as exc:
                Actor.log.warning("Could not update price snapshot: %s", exc)
            for item in emitted:
                await Actor.push_data(item)
                if not is_canary:
                    await Actor.charge(event_name="item-checked", count=1)
            if not await _save_named_fingerprints(dedup_store, updated_fingerprints):
                for item in skipped:
                    await Actor.push_data(item)
                    if not is_canary:
                        await Actor.charge(event_name="item-checked", count=1)
            return

        try:
            state_store = await Actor.open_key_value_store(name="shopify-catalog-state-v1")
        except Exception as exc:
            Actor.log.warning("Default state store unavailable; emitting all products: %s", exc)
            state_store = None
        try:
            history = await state_store.get_value("products") if state_store else {}
        except Exception as exc:
            Actor.log.warning("Could not read product history; emitting all products: %s", exc)
            state_store = None
            history = {}
        emitted, updated_history = filter_changed_products(
            products, history, source["allowed_domain"], only_emit_changes=only_emit_changes,
        )
        if state_store:
            try:
                await state_store.set_value("products", updated_history)
            except Exception as exc:
                Actor.log.warning("Could not update product history; emitting all products: %s", exc)
                emitted = products
        try:
            await _save_snapshot(source_id, snapshot)
        except Exception as exc:
            Actor.log.warning("Could not update price snapshot: %s", exc)
        for item in emitted:
            await Actor.push_data(item)
            if not is_canary:
                await Actor.charge(event_name="item-checked", count=1)


def snapshot_from_products(products: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {product["handle"]: {"price": product["price"], "available": product["available"]}
            for product in products}


async def _get_snapshot_store(source_id: str):
    """Use the per-source store when permitted, otherwise fall back to default."""
    try:
        return await Actor.open_key_value_store(name=f"snapshot-{source_id}")
    except Exception:
        return await Actor.open_key_value_store()


async def _load_snapshot(source_id: str) -> dict[str, Any]:
    try:
        store = await _get_snapshot_store(source_id)
        value = await store.get_value(f"snapshot-{source_id}")
        return value if isinstance(value, dict) else {}
    except Exception as exc:
        Actor.log.warning("Could not read price snapshot; treating products as new: %s", exc)
        return {}


async def _save_snapshot(source_id: str, snapshot: dict[str, Any]) -> None:
    store = await _get_snapshot_store(source_id)
    await store.set_value(f"snapshot-{source_id}", snapshot)


if __name__ == "__main__":
    asyncio.run(main())

"""Landed cost: what a listing really costs delivered to your door.

Model for deliveries into an EU country (other destinations get price + shipping and a note):
  * from inside the EU: price + shipping (consumer prices already include VAT);
  * from outside the EU (GB, US, CA, CH, CN…), all converted to your currency:
      customs value = price + shipping
      duty          = customs value × category rate        if customs value > 150 €
                      flat low-value duty per item (3 € from July 2026)   otherwise
      VAT           = (customs value + duty) × destination VAT rate
      fees          = courier/postal clearance fee (config: import.handling_fee)
    When eBay quotes its own import charges (eBay International Shipping), those are used instead.

Standard VAT rates as of 2026; verify for your country. Duty rates live in your config and default to
0 % for most electronics (WTO Information Technology Agreement); unknown categories are flagged.
"""
from __future__ import annotations

from .models import Landed, Listing

EU_VAT = {
    "AT": 0.20, "BE": 0.21, "BG": 0.20, "HR": 0.25, "CY": 0.19, "CZ": 0.21, "DK": 0.25, "EE": 0.24,
    "FI": 0.255, "FR": 0.20, "DE": 0.19, "GR": 0.24, "HU": 0.27, "IE": 0.23, "IT": 0.22, "LV": 0.21,
    "LT": 0.21, "LU": 0.17, "MT": 0.18, "NL": 0.21, "PL": 0.23, "PT": 0.23, "RO": 0.21, "SK": 0.23,
    "SI": 0.22, "ES": 0.21, "SE": 0.25,
}
EU = set(EU_VAT)
DUTY_FREE_LIMIT_EUR = 150.0
LOW_VALUE_FLAT_DUTY_EUR = 3.0   # EU flat customs duty per item on parcels ≤ 150 €, from 1 July 2026


def compute(listing: Listing, home: dict, import_cfg: dict, rates, category: str | None = None) -> Landed:
    cur = home.get("currency", "EUR")
    dest = home.get("country", "ES").upper()
    notes: list[str] = []
    estimated = False
    price = rates.convert(listing.price, listing.currency, cur) if listing.price is not None else None
    if price is None:
        return Landed(total=float("nan"), currency=cur, price=float("nan"), shipping=None,
                      estimated=True, notes=["no price"])
    shipping = listing.shipping
    if shipping is not None:
        shipping = round(rates.convert(shipping, listing.extra.get("shipping_currency") or listing.currency, cur), 2)
    else:
        estimated = True
        notes.append("shipping unknown")
    origin = (listing.item_country or listing.marketplace or "").upper()
    base = price + (shipping or 0.0)

    if not origin:
        notes.append("origin unknown: import costs not checked")
        return Landed(round(base, 2), cur, round(price, 2), shipping, estimated=True, notes=notes)
    if dest not in EU:
        notes.append(f"import taxes into {dest} are not modelled")
        return Landed(round(base, 2), cur, round(price, 2), shipping, estimated=True, notes=notes)
    if origin in EU:
        return Landed(round(base, 2), cur, round(price, 2), shipping, estimated=estimated, notes=notes)

    ebay_import = listing.extra.get("import_charges")
    if ebay_import is not None:
        charges = rates.convert(ebay_import, listing.extra.get("import_charges_currency") or listing.currency, cur)
        notes.append("import charges quoted and collected by eBay at checkout")
        return Landed(round(base + charges, 2), cur, round(price, 2), shipping, vat=round(charges, 2),
                      is_import=True, estimated=estimated, notes=notes)

    value_eur = rates.convert(base, cur, "EUR")
    duty_rates = import_cfg.get("duty", {})
    if value_eur > DUTY_FREE_LIMIT_EUR:
        if category and category in duty_rates:
            rate = duty_rates[category]
        else:
            rate = duty_rates.get("default", 0.0)
            estimated = True
            notes.append(f"duty rate for category {category or '?'} unknown: assumed {rate:.0%}")
        duty = base * rate
    else:
        duty = rates.convert(LOW_VALUE_FLAT_DUTY_EUR, "EUR", cur)
    vat = (base + duty) * EU_VAT[dest]
    fees = rates.convert(float(import_cfg.get("handling_fee", 15.0)), "EUR", cur)
    estimated = True  # clearance fees vary by carrier
    notes.append(f"import from {origin}: VAT {EU_VAT[dest]:.0%}, clearance fee ~{fees:.0f} {cur} (estimate)")
    return Landed(round(base + duty + vat + fees, 2), cur, round(price, 2), shipping, vat=round(vat, 2),
                  duty=round(duty, 2), fees=round(fees, 2), is_import=True, estimated=estimated, notes=notes)

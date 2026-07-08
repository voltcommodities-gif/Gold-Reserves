#!/usr/bin/env python3
"""Fetches live central-bank gold reserves data from the World Gold Council's
public Goldhub API (the same endpoint https://www.gold.org/goldhub/data/gold-reserves-by-country
uses) and writes a compact JSON file consumed by docs/index.html.

Run manually: python3 scripts/fetch_data.py
Run automatically by .github/workflows/update-data.yml on a schedule.
"""
from __future__ import annotations

import json
import ssl
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API_URL = "https://fsapi.gold.org/api/cbd/v11/charts/getPage?nid=16034"
SOURCE_PAGE = "https://www.gold.org/goldhub/data/gold-reserves-by-country"
OUT_PATH = Path(__file__).resolve().parent.parent / "docs" / "data" / "gold-reserves.json"


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def fetch_raw() -> dict:
    req = urllib.request.Request(API_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30, context=_ssl_context()) as resp:
        return json.load(resp)


def _num(val: str) -> float | None:
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def transform(raw: dict) -> dict:
    chart_data = raw["chartData"]
    countries_meta = chart_data["countries"]
    year_end_tables = chart_data["table"]["LAST_YEAR_END"]

    dates = sorted(year_end_tables.keys(), reverse=True)
    latest_date = dates[0]
    prev_date = dates[1] if len(dates) > 1 else None

    prev_tonnes_by_code: dict[str, float] = {}
    if prev_date:
        for row in year_end_tables[prev_date]["rows"]:
            code = row[0]["rowId"]
            val = _num(row[5]["val"])
            if val is not None:
                prev_tonnes_by_code[code] = val

    countries = []
    for row in year_end_tables[latest_date]["rows"]:
        code = row[0]["rowId"]
        name, region, income_group = row[0]["val"], row[1]["val"], row[2]["val"]
        tonnes = _num(row[5]["val"])
        if tonnes is None:
            continue  # data not yet published for this country ("AWAITED")
        fx_reserves, total_reserves = _num(row[3]["val"]), _num(row[4]["val"])
        usd_millions, holdings_pct = _num(row[6]["val"]), _num(row[7]["val"])
        meta = countries_meta.get(code, {})

        countries.append({
            "code": code,
            "name": name,
            "region": region,
            "incomeGroup": income_group,
            "oilProducer": meta.get("oilProducer") == "1",
            "goldProducer": meta.get("goldProducer") == "1",
            "fxReservesUsdM": fx_reserves,
            "totalReservesUsdM": total_reserves,
            "tonnes": tonnes,
            "tonnesPrevYear": prev_tonnes_by_code.get(code),
            "usdMillions": usd_millions,
            "holdingsPct": holdings_pct,
        })

    countries.sort(key=lambda c: c["tonnes"], reverse=True)

    return {
        "asOfDate": latest_date,
        "previousDate": prev_date,
        "fetchedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sourcePage": SOURCE_PAGE,
        "sourceApi": API_URL,
        "countryCount": len(countries),
        "countries": countries,
    }


def main() -> None:
    raw = fetch_raw()
    data = transform(raw)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    print(f"Wrote {OUT_PATH} ({data['countryCount']} countries, as of {data['asOfDate']})")


if __name__ == "__main__":
    main()

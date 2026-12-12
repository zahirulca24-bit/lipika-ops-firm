import math
import os
import re

import httpx
from bs4 import BeautifulSoup

DSE_URL = os.getenv(
    "DSE_URL", "https://www.dsebd.org/latest_share_price_scroll_by_value.php"
)
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LipikaOps/1.0)"}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def _num(text: str):
    cleaned = text.replace(",", "").strip()
    try:
        value = float(cleaned)
        return value if math.isfinite(value) else None
    except ValueError:
        return None


def _find_col(headers, prefix):
    for i, h in enumerate(headers):
        if h.startswith(prefix):
            return i
    return None


def fetch_prices():
    res = httpx.get(DSE_URL, headers=HEADERS, timeout=30, follow_redirects=True)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "lxml")

    for table in soup.find_all("table"):
        headers = [_norm(th.get_text(" ", strip=True)) for th in table.find_all("th")]
        if not any(h.startswith("tradingcode") for h in headers):
            continue

        cols = {
            "ticker": _find_col(headers, "tradingcode"),
            "ltp": _find_col(headers, "ltp"),
            "high": _find_col(headers, "high"),
            "low": _find_col(headers, "low"),
            "close": _find_col(headers, "closep"),
            "ycp": _find_col(headers, "ycp"),
            "trades": _find_col(headers, "trade"),
            "volume": _find_col(headers, "volume"),
            "value_mn": _find_col(headers, "valuemn"),
        }
        if cols["ticker"] is None:
            continue

        rows = []
        for tr in table.find_all("tr"):
            cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            if len(cells) <= cols["ticker"]:
                continue
            ticker = cells[cols["ticker"]].upper()
            if not re.fullmatch(r"[A-Z0-9&\-\.]+", ticker):
                continue
            row = {"ticker": ticker}
            for key, idx in cols.items():
                if key == "ticker" or idx is None or idx >= len(cells):
                    continue
                row[key] = _num(cells[idx])
            if any(row.get(field) is not None for field in ("ltp", "close")):
                rows.append(row)
        if rows:
            return rows

    return []

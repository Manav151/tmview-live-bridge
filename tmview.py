from datetime import datetime, timezone
import logging
import os
import random
import time
from urllib.parse import quote

from dotenv import load_dotenv
import requests

load_dotenv()
logger = logging.getLogger("tmview")

SEARCH_URL = "https://www.tmdn.org/tmview/api/search/results?translate=true"
IP_ECHO_URL = "https://api.ipify.org?format=json"
SOURCE_PREFIX = "https://www.tmdn.org/tmdsview-cdc/trademark/data/"

HEADERS = {
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
    "Content-Type": "application/json; charset=utf-8",
    "Origin": "https://www.tmdn.org",
    "Referer": "https://www.tmdn.org/tmview/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}

FIELDS = [
    "ST13",
    "markImageURI",
    "tmName",
    "tmOffice",
    "applicationNumber",
    "applicationDate",
    "tradeMarkStatus",
    "niceClass",
    "applicantName",
]


def load_proxies() -> list[str]:
    """Read PROXY_URLS from env and normalize 'host:port:user:pass' -> 'http://user:pass@host:port'."""
    raw = os.getenv("PROXY_URLS", "")
    proxies = []
    for chunk in raw.splitlines():
        for item in chunk.split(","):
            entry = item.strip()
            if not entry:
                continue
            if "://" in entry:
                proxies.append(entry)
            else:
                host, port, user, pwd = entry.split(":", 3)
                proxies.append(
                    f"http://{quote(user, safe='')}:{quote(pwd, safe='')}@{host}:{port}"
                )
    return proxies


def mask_proxy(proxy_url: str) -> str:
    """Hide proxy credentials before logging."""
    return f"http://***@{proxy_url.split('@')[-1]}" if "@" in proxy_url else proxy_url


def parse_item(item: dict) -> dict:
    """Map one raw TMview trademark object into Claw's exact item schema."""
    st13 = str(item["ST13"]).strip() if item.get("ST13") else None

    # TMview returns applicantName as a list -> join into a single string (or None)
    applicants = item.get("applicantName") or []
    applicant = ", ".join(str(a).strip() for a in applicants if str(a).strip()) or None

    # TMview returns dates like "2002-01-10T12:00:00.000Z" -> keep "2002-01-10"
    raw_date = item.get("applicationDate")
    app_date = (
        raw_date.split("T")[0].strip()
        if isinstance(raw_date, str) and raw_date.strip()
        else None
    )

    # Ensure nice_classes is always a list of integers
    nice_classes = [
        int(c) for c in (item.get("niceClass") or []) if str(c).strip().isdigit()
    ]

    return {
        "name": item.get("tmName"),
        "office": item.get("tmOffice"),
        "status": item.get("tradeMarkStatus"),
        "application_number": item.get("applicationNumber"),
        "nice_classes": nice_classes,
        "applicant": applicant,
        "application_date": app_date,
        "st13": st13,
        "source_url": f"{SOURCE_PREFIX}{st13}" if st13 else None,
    }


def parse_search_response(
    raw: dict, query: str, page: int, egress_ip: str, fetched_at: str
) -> dict:
    """Map TMview's full response JSON into Claw's exact top-level schema."""
    results = [parse_item(row) for row in (raw.get("tradeMarks") or [])]
    return {
        "query": query,
        "page": page,
        "total_results": int(raw.get("totalResults") or 0),
        "count": len(results),
        "results": results,
        "egress_ip": egress_ip,
        "fetched_live_at": fetched_at,
    }


def get_egress_ip() -> str:
    """Check outbound exit IP through a randomly selected proxy."""
    proxies = load_proxies()
    if not proxies:
        raise RuntimeError("PROXY_URLS is not configured.")

    timeout = float(os.getenv("REQUEST_TIMEOUT_SEC", "15"))
    last_error = ""

    for proxy_url in random.sample(proxies, k=min(2, len(proxies))):
        try:
            with requests.Session() as session:
                session.proxies = {"http": proxy_url, "https": proxy_url}
                resp = session.get(IP_ECHO_URL, timeout=timeout)
                resp.raise_for_status()
                return resp.json()["ip"]
        except Exception as exc:
            last_error = f"{type(exc).__name__} via {mask_proxy(proxy_url)}"
            logger.warning("Health check failed: %s", last_error)

    raise RuntimeError(f"All proxy attempts failed ({last_error})")


def search_trademarks(query: str, page: int) -> dict:
    """Fetch live trademark results from TMview through a rotating proxy."""
    proxies = load_proxies()
    if not proxies:
        raise RuntimeError("PROXY_URLS is not configured.")

    delay = float(os.getenv("REQUEST_DELAY_SEC", "0.5"))
    timeout = float(os.getenv("REQUEST_TIMEOUT_SEC", "15"))

    payload = {
        "page": str(page),
        "pageSize": "30",
        "criteria": "C",
        "basicSearch": query,
        "fields": FIELDS,
    }
    if page == 1:
        payload["newPage"] = True

    last_error = ""

    for proxy_url in random.sample(proxies, k=min(2, len(proxies))):
        if delay > 0:
            time.sleep(delay + random.uniform(0.0, 0.25))

        try:
            with requests.Session() as session:
                # Bind BOTH TMview and IP-echo to this exact same proxy
                session.proxies = {"http": proxy_url, "https": proxy_url}

                resp = session.post(
                    SEARCH_URL, json=payload, headers=HEADERS, timeout=timeout
                )
                resp.raise_for_status()
                raw_data = resp.json()

                ip_resp = session.get(IP_ECHO_URL, timeout=timeout)
                ip_resp.raise_for_status()
                egress_ip = ip_resp.json()["ip"]

                fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                logger.info(
                    "Search q=%r page=%d ok via %s", query, page, mask_proxy(proxy_url)
                )
                return parse_search_response(
                    raw_data, query, page, egress_ip, fetched_at
                )
        except Exception as exc:
            last_error = f"{type(exc).__name__} via {mask_proxy(proxy_url)}"
            logger.warning("Search attempt failed: %s", last_error)

    raise RuntimeError(f"Failed to fetch live data from TMview ({last_error})")
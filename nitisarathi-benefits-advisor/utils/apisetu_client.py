"""
Optional Government of India API Setu client (https://apisetu.gov.in/).

Runs keyless safely: when APISETU_CLIENT_ID and APISETU_API_KEY are unset,
reports `configured=False` without making external calls or faking live data.
Once approved via the API Setu Partners Portal (MeitY / NeGD), set env vars
to enable live certificate verification (Income, Caste, Domicile, PAN, Udyam).
"""
import logging
import os
from typing import Any, Dict

import httpx

logger = logging.getLogger(__name__)

APISETU_PORTAL_URL = "https://apisetu.gov.in"
SUPPORTED_ENDPOINTS: Dict[str, str] = {
    "income_certificate": "/inced/v3/incert",
    "caste_certificate": "/ctcer/v3/ctcer",
    "domicile_certificate": "/dmcer/v3/dmcer",
    "pan_verification": "/pan/v3/panver",
    "udyam_verification": "/msme/v3/udyam",
}


def _credentials() -> tuple[str, str, str]:
    base_url = (os.getenv("APISETU_BASE_URL") or "https://apisetu.gov.in").rstrip("/")
    client_id = (os.getenv("APISETU_CLIENT_ID") or "").strip()
    api_key = (os.getenv("APISETU_API_KEY") or "").strip()
    return base_url, client_id, api_key


def is_configured() -> bool:
    _, client_id, api_key = _credentials()
    return bool(client_id and api_key)


def status() -> Dict[str, Any]:
    base_url, _, _ = _credentials()
    return {
        "configured": is_configured(),
        "portal": APISETU_PORTAL_URL,
        "base_url": base_url,
        "supported_services": sorted(SUPPORTED_ENDPOINTS.keys()),
        "required_env": ["APISETU_CLIENT_ID", "APISETU_API_KEY"],
    }


def verify_certificate(cert_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Call API Setu if credentials are present; otherwise return a clean unconfigured notice."""
    key = (cert_type or "").strip().lower()
    if key not in SUPPORTED_ENDPOINTS:
        return {
            "status": "unsupported_type",
            "configured": is_configured(),
            "supported_services": sorted(SUPPORTED_ENDPOINTS.keys()),
        }

    base_url, client_id, api_key = _credentials()
    if not (client_id and api_key):
        return {
            "status": "not_configured",
            "configured": False,
            "portal": APISETU_PORTAL_URL,
            "message": (
                "API Setu credentials (APISETU_CLIENT_ID, APISETU_API_KEY) are not set. "
                "Register on apisetu.gov.in Partners Portal and subscribe to this API to enable live verification."
            ),
        }

    url = f"{base_url}{SUPPORTED_ENDPOINTS[key]}"
    headers = {
        "X-APISETU-CLIENTID": client_id,
        "X-APISETU-APIKEY": api_key,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, json=payload or {}, headers=headers)
        if resp.status_code >= 400:
            return {
                "status": "upstream_error",
                "configured": True,
                "http_status": resp.status_code,
                "detail": resp.text[:300],
            }
        data = resp.json() if "json" in (resp.headers.get("content-type") or "").lower() else {"raw": resp.text[:500]}
        return {"status": "verified", "configured": True, "service": key, "data": data}
    except Exception as exc:
        logger.warning("API Setu call failed (%s): %s", key, exc)
        return {"status": "request_failed", "configured": True, "error": str(exc)}

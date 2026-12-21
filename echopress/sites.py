from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .file_state import read_json


@dataclass(frozen=True)
class SiteConfig:
    site_key: str
    domain: str
    bucket: str
    apple_storefront: str
    locale: str
    language: str
    state_bucket: str
    state_bucket_env: str
    state_prefix: str
    api_cache_control: str
    api_s3_prefix: str
    cloudfront_distribution_env: str
    api_invalidation_paths: list[str]


def site_key_from_args(site: str | None = None, country: str | None = None) -> str:
    return str(site or country or "se").strip().lower()


def _default_site(site_key: str) -> SiteConfig:
    if site_key == "se":
        return SiteConfig(
            site_key="se",
            domain="se.example.org",
            bucket="",
            apple_storefront="se",
            locale="sv-SE",
            language="sv",
            state_bucket="",
            state_bucket_env="PODRIN_STATE_BUCKET",
            state_prefix="echopress",
            api_cache_control="public,max-age=60",
            api_s3_prefix="api/se/",
            cloudfront_distribution_env="PODRIN_CLOUDFRONT_DISTRIBUTION_ID_SE",
            api_invalidation_paths=["/api/se/*"],
        )
    return SiteConfig(
        site_key=site_key,
        domain="",
        bucket="",
        apple_storefront=site_key,
        locale=site_key,
        language=site_key,
        state_bucket="",
        state_bucket_env="PODRIN_STATE_BUCKET",
        state_prefix="echopress",
        api_cache_control="public,max-age=60",
        api_s3_prefix=f"api/{site_key}/",
        cloudfront_distribution_env=f"PODRIN_CLOUDFRONT_DISTRIBUTION_ID_{site_key.upper()}",
        api_invalidation_paths=[f"/api/{site_key}/*"],
    )


def load_site(site_key: str = "se", *, root: Path | None = None) -> SiteConfig:
    key = site_key_from_args(site_key)
    path = (root or Path.cwd()) / "data" / "sites" / f"{key}.json"
    data: dict[str, Any] = read_json(path, default={}) or {}
    fallback = _default_site(key)
    return SiteConfig(
        site_key=str(data.get("site_key") or fallback.site_key),
        domain=str(data.get("domain") or fallback.domain),
        bucket=str(
            os.getenv(f"S3_BUCKET_{key.upper()}")
            or os.getenv("S3_BUCKET")
            or data.get("bucket")
            or fallback.bucket
        ),
        apple_storefront=str(data.get("apple_storefront") or fallback.apple_storefront),
        locale=str(data.get("locale") or fallback.locale),
        language=str(data.get("language") or fallback.language),
        state_bucket=str(data.get("state_bucket") or fallback.state_bucket),
        state_bucket_env=str(data.get("state_bucket_env") or fallback.state_bucket_env),
        state_prefix=str(data.get("state_prefix") or fallback.state_prefix),
        api_cache_control=str(data.get("api_cache_control") or fallback.api_cache_control),
        api_s3_prefix=str(data.get("api_s3_prefix") or fallback.api_s3_prefix).strip("/") + "/",
        cloudfront_distribution_env=str(
            data.get("cloudfront_distribution_env") or fallback.cloudfront_distribution_env
        ),
        api_invalidation_paths=[
            str(path)
            for path in (
                data.get("api_invalidation_paths")
                if isinstance(data.get("api_invalidation_paths"), list)
                else fallback.api_invalidation_paths
            )
        ],
    )

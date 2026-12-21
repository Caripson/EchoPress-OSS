import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    podcast_rss_url: str | None
    openai_api_key: str | None
    model: str
    content_raw_dir: Path
    content_processed_dir: Path
    site_dir: Path
    posts_dir: Path
    aws_region: str | None
    s3_bucket: str | None
    cloudfront_distribution_id: str | None


def load_settings() -> Settings:
    # Lazy import so we don't require python-dotenv at runtime
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(Path.cwd() / ".env.local", override=False)
        load_dotenv(Path.cwd() / ".env", override=False)
    except Exception:
        # dotenv is optional; environment variables may already be set
        pass

    cwd = Path.cwd()
    site_dir = cwd / "site"
    return Settings(
        podcast_rss_url=os.getenv("PODCAST_RSS_URL"),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        content_raw_dir=cwd / "content" / "raw",
        content_processed_dir=cwd / "content" / "processed",
        site_dir=site_dir,
        posts_dir=site_dir / "content" / "posts",
        aws_region=os.getenv("AWS_DEFAULT_REGION"),
        s3_bucket=os.getenv("S3_BUCKET"),
        cloudfront_distribution_id=os.getenv("CLOUDFRONT_DISTRIBUTION_ID"),
    )

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from . import db
from .config import load_settings
from .utils import now_iso


def transcribe(rss_url: str | None = None, out_dir: Path | None = None) -> None:
    """Invoke podcast-transcriber to fetch episodes and produce output.txt per episode.

    Expects the `podcast-transcriber` CLI to be installed (pip install podcast-transcriber).
    """
    settings = load_settings()
    rss = rss_url or settings.podcast_rss_url
    if not rss:
        raise SystemExit("PODCAST_RSS_URL is not set.")

    out = out_dir or settings.content_raw_dir
    out.mkdir(parents=True, exist_ok=True)

    cli = shutil.which("podcast-transcriber")
    if not cli:
        raise SystemExit(
            "podcast-transcriber CLI not found. Install with: pip install podcast-transcriber"
        )

    cmd = [
        cli,
        "--rss",
        rss,
        "--out",
        str(out),
    ]
    subprocess.run(cmd, check=True)


def transcribe_top(country: str = "se", per_podcast: int | None = None) -> None:
    """Transcribe all feeds from the current charts for a country.

    Runs podcast-transcriber once per feed. Marks podcasts as transcribed in the DB.
    """
    db.init_db()
    settings = load_settings()
    charts_path = settings.site_dir / "data" / "charts" / f"{country}.json"
    if not charts_path.exists():
        raise SystemExit(f"Charts data not found: {charts_path}. Run charts fetch first.")
    data = json.loads(charts_path.read_text(encoding="utf-8"))
    out_root = settings.content_raw_dir
    out_root.mkdir(parents=True, exist_ok=True)

    cli = shutil.which("podcast-transcriber")
    if not cli:
        raise SystemExit(
            "podcast-transcriber CLI not found. Install with: pip install podcast-transcriber"
        )

    for pod in data.get("podcasts", []):
        feed = pod.get("feedUrl")
        if not feed:
            continue
        cmd = [cli, "--rss", str(feed), "--out", str(out_root)]
        subprocess.run(cmd, check=True)
        pod_id = str(pod.get("id", ""))
        if pod_id:
            db.mark_podcast_transcribed(pod_id, now_iso())

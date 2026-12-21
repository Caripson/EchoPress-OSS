from pathlib import Path


def _read(name: str) -> str:
    root = Path(__file__).resolve().parents[1]
    return (root / ".github" / "workflows" / name).read_text(encoding="utf-8")


def _makefile() -> str:
    root = Path(__file__).resolve().parents[1]
    return (root / "Makefile").read_text(encoding="utf-8")


def _assert_manual_only(text: str) -> None:
    assert "CI is paused" in text
    assert "workflow_dispatch:" in text
    assert "\n  schedule:" not in text
    assert "\n  push:" not in text
    assert "\n  pull_request:" not in text


def test_make_build_is_minified_and_dev_build_is_separate():
    text = _makefile()
    build_section = text.split("\nbuild:", 1)[1].split("\ntest:", 1)[0]
    assert "--minify" in build_section
    assert "build-dev:" in text
    assert "production-check:" in text
    assert "invalidate-api:" in text
    assert "media-health-smoke:" in text
    assert "api-refresh:" in text
    assert "static-refresh:" in text
    assert "static-refresh-partial:" in text
    assert "current-export-from-chart-update:" in text
    assert "pages-from-chart-update:" in text
    assert "partial-refresh:" in text
    assert "pages-partial:" in text
    assert "deploy-site-changed:" in text
    assert "deploy-site-mirror:" in text


def test_se_api_refresh_workflow_uses_lightweight_pipeline():
    text = _read("se-api-refresh.yml")
    assert "group: podrin-se-state" in text
    assert "id-token: write" in text
    assert "contents: read" in text
    assert "vars.PODRIN_AWS_ROLE_ARN" in text
    assert "role-to-assume" in text
    assert "AWS_ACCESS_KEY_ID" not in text
    assert "AWS_SECRET_ACCESS_KEY" not in text
    assert "secrets." not in text
    _assert_manual_only(text)
    assert text.index("make state-pull SITE=se") < text.index("make preflight SITE=se")
    assert text.index("make preflight SITE=se") < text.index("make api-refresh SITE=se")
    assert text.index("make api-refresh SITE=se") < text.index("make state-push SITE=se")
    assert "make api-refresh SITE=se LIMIT=10000 BATCH_LIMIT=500" in text
    assert "make preflight SITE=se" in text
    assert "make state-push SITE=se" in text
    assert "invalidate-api" not in text
    assert "make archive-update" not in text
    assert "--db" not in text
    assert "DB=" not in text


def test_se_site_build_workflow_uses_static_site_pipeline():
    text = _read("se-site-build.yml")
    assert "group: podrin-se-state" in text
    assert "id-token: write" in text
    assert "contents: read" in text
    assert "vars.PODRIN_AWS_ROLE_ARN" in text
    assert "role-to-assume" in text
    assert "AWS_ACCESS_KEY_ID" not in text
    assert "AWS_SECRET_ACCESS_KEY" not in text
    assert "secrets." not in text
    _assert_manual_only(text)
    assert text.index("make state-pull SITE=se") < text.index("make preflight SITE=se")
    assert text.index("make preflight SITE=se") < text.index("make static-refresh SITE=se")
    assert text.index("make static-refresh SITE=se") < text.index("make state-push SITE=se")
    assert "make static-refresh SITE=se" in text
    assert "make preflight SITE=se" in text
    assert "make state-push SITE=se" in text
    assert "make archive-update" not in text
    assert "--db" not in text
    assert "DB=" not in text


def test_se_media_health_quarterly_workflow_uses_state_pipeline_without_deploy():
    text = _read("se-media-health-quarterly.yml")
    assert "group: podrin-se-state" in text
    assert "id-token: write" in text
    assert "contents: read" in text
    assert "vars.PODRIN_AWS_ROLE_ARN" in text
    assert "role-to-assume" in text
    _assert_manual_only(text)
    assert text.index("make state-pull SITE=se") < text.index("make preflight SITE=se")
    assert text.index("make preflight SITE=se") < text.index("make media-health-quarterly")
    assert text.index("make media-health-quarterly") < text.index("make state-push SITE=se")
    assert "make deploy" not in text
    assert "deploy-api" not in text
    assert "AWS_ACCESS_KEY_ID" not in text
    assert "AWS_SECRET_ACCESS_KEY" not in text
    assert "secrets." not in text
    assert "--db" not in text
    assert "DB=" not in text

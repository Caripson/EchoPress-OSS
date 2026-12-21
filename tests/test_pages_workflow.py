from pathlib import Path
import re

import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "pages.yml"


def _workflow():
    return yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)


def test_refresh_is_weekly_manual_and_main_only():
    data = _workflow()
    assert data["on"]["schedule"] == [{"cron": "17 5 * * 1"}]
    assert "workflow_dispatch" in data["on"]
    assert data["on"]["push"]["branches"] == ["main"]
    assert "pull_request" not in data["on"]
    assert data["jobs"]["build"]["if"] == "github.ref == 'refs/heads/main'"


def test_build_has_no_publish_permissions_and_only_exports_pages():
    jobs = _workflow()["jobs"]
    assert jobs["build"]["permissions"] == {"contents": "read", "pages": "read"}
    steps = jobs["build"]["steps"]
    assert steps[-1]["with"]["path"] == "build/pages"
    assert steps[-2]["run"] == "make demo"
    assert "base_url" in steps[-2]["env"]["PAGES_BASE_URL"]
    assert jobs["deploy"]["needs"] == "build"
    assert jobs["deploy"]["environment"]["name"] == "github-pages"
    assert jobs["deploy"]["permissions"] == {"id-token": "write", "pages": "write"}
    assert all("checkout" not in step["uses"] for step in jobs["deploy"]["steps"])
    for forbidden in ("secrets.", "AWS_", "PODRIN_", "contents: write", "pull_request_target"):
        assert forbidden not in WORKFLOW.read_text()


def test_github_actions_use_immutable_references():
    for path in WORKFLOW.parent.glob("*.yml"):
        for action in re.findall(r"uses: ([^\s]+)", path.read_text()):
            assert action.startswith("./") or re.fullmatch(r".+@[0-9a-f]{40}", action), action


def test_podrin_assets_trigger_pages_build():
    paths = _workflow()["on"]["push"]["paths"]
    assert {
        "site/layouts/partials/**",
        "site/i18n/*.toml",
        "site/hugo.toml",
        "site/static/css/site.css",
        "site/static/js/site.js",
        "site/static/*.svg",
    } <= set(paths)

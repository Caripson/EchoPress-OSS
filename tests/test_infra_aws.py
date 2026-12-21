import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / "infra" / "aws"


def test_aws_oidc_templates_exist_and_use_placeholders():
    expected = [
        "README.md",
        "podrin-github-oidc-trust-policy.example.json",
        "podrin-ci-permissions-policy.example.json",
        "podrin-state-bucket-policy.example.json",
        "podrin-site-bucket-policy.example.json",
    ]
    for name in expected:
        assert (INFRA / name).exists()
        text = (INFRA / name).read_text(encoding="utf-8")
        assert "123456789012" not in text
        assert "AKIA" not in text
        assert "SECRET_ACCESS_KEY" not in text


def test_oidc_trust_policy_is_subject_bound():
    policy = json.loads((INFRA / "podrin-github-oidc-trust-policy.example.json").read_text())
    statement = policy["Statement"][0]

    assert statement["Action"] == "sts:AssumeRoleWithWebIdentity"
    assert statement["Principal"]["Federated"].endswith(
        ":oidc-provider/token.actions.githubusercontent.com"
    )
    condition = statement["Condition"]
    assert (
        condition["StringEquals"]["token.actions.githubusercontent.com:aud"] == "sts.amazonaws.com"
    )
    subjects = condition["StringLike"]["token.actions.githubusercontent.com:sub"]
    assert "repo:<GITHUB_ORG>/<GITHUB_REPO>:ref:refs/heads/<BRANCH>" in subjects
    assert "repo:<GITHUB_ORG>/<GITHUB_REPO>:environment:production" in subjects
    assert "*" not in subjects


def test_ci_permissions_policy_is_prefix_limited_without_admin_s3():
    policy = json.loads((INFRA / "podrin-ci-permissions-policy.example.json").read_text())
    serialized = json.dumps(policy)

    assert '"s3:*"' not in serialized
    assert '"Resource": "*"' not in serialized
    assert "arn:aws:s3:::<STATE_BUCKET>/echopress/*" in serialized
    assert "arn:aws:s3:::<SITE_BUCKET_SE>/*" in serialized
    assert "cloudfront:CreateInvalidation" in serialized

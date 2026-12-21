# AWS OIDC/IAM Templates

These templates illustrate an optional deployment for `se.example.org` with GitHub Actions OIDC.
Replace the placeholders and review the policies before applying them.

## GitHub Actions variables

- `S3_BUCKET_SE`
- `PODRIN_AWS_ROLE_ARN`
- `PODRIN_AWS_REGION`
- `PODRIN_STATE_BUCKET`
- `PODRIN_STATE_PREFIX` (optional, defaults to `echopress`)
- `PODRIN_CLOUDFRONT_DISTRIBUTION_ID_SE` (optional, only for manual API invalidation)

## Template placeholders

- `<AWS_ACCOUNT_ID>`
- `<GITHUB_ORG>`
- `<GITHUB_REPO>`
- `<BRANCH>`
- `<STATE_BUCKET>`
- `<SITE_BUCKET_SE>`
- `<CLOUDFRONT_DISTRIBUTION_ID_SE>`
- `<PODRIN_GITHUB_OIDC_ROLE_NAME>`

## Setup

1. Create or verify the GitHub OIDC provider `token.actions.githubusercontent.com`.
2. Create an IAM role using `podrin-github-oidc-trust-policy.example.json`.
3. Attach a reviewed permissions policy based on `podrin-ci-permissions-policy.example.json`.
4. Configure bucket policies if your bucket ownership/access model requires them.
5. Set the GitHub Variables above. Do not add long-lived AWS access keys.

Use a branch-bound subject for main-branch workflows.

```text
repo:<GITHUB_ORG>/<GITHUB_REPO>:ref:refs/heads/<BRANCH>
```

Use an environment-bound subject if deploys are protected by a GitHub environment.

```text
repo:<GITHUB_ORG>/<GITHUB_REPO>:environment:production
```

Avoid a broad wildcard subject. The trust policy example shows both branch-bound and
environment-bound values as explicit alternatives.

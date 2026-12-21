# Reporting a security issue

Use [GitHub private vulnerability reporting](https://github.com/Caripson/EchoPress-OSS/security/advisories/new) for suspected vulnerabilities in EchoPress. Please include the affected version or commit, the impact and a small reproduction with synthetic input. Keep sensitive details out of public issues and pull requests.

Never attach credentials, unredacted logs, private feeds or personal data. If a credential was exposed, revoke it at the provider before sharing a redacted report.

The public demo uses a restricted feed host list. Run the full directory pipeline with trusted sources and limited filesystem and network access. Keep generated data, backup files and credentials outside published output. The optional AWS workflows require operator-supplied configuration and do not run on pull requests.

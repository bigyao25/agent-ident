# Security policy

## Reporting

Please report vulnerabilities, and any sensitive data accidentally published
in this repository (issues, pull requests, attachments or CI logs), through
GitHub's private vulnerability reporting:
<https://github.com/bigyao25/agent-ident/security/advisories/new>.

Do not open a public issue for these reports. Maintainers will first limit
exposure (hide or delete the content), then follow up privately.

## Scope

The libraries parse untrusted header values. Crashes, panics, excessive CPU or
memory use, or output that violates `spec/output.md` on any input are
security-relevant bugs.

Identification results themselves are not a security boundary: headers can be
forged, and the results must never be used for access control.

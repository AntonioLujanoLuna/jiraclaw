# Security notes

Before a production pilot:

- Validate Bot Framework/Entra tokens and enforce a tenant allowlist.
- Replace the development internal bearer token with workload identity or mTLS where available.
- Add Vault/CyberArk/Key Vault integration and PAT rotation/expiry handling.
- Enforce a Jira hostname allowlist and protect against redirects and SSRF.
- Keep Jira egress exclusive to the tool broker via network policy.
- Make audit storage append-only and redact tokens, descriptions, comments, and sensitive custom fields.
- Add rate limits, tool-call budgets, payload limits, timeouts, and tracing.
- Require an expiring, single-use approval for every Jira write.

The policy module defaults closed: explicitly known reads are allowed, known writes need approval, and every unknown tool is denied.


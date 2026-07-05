# Security notes

Before a production pilot:

- Validate Bot Framework/Entra tokens and enforce a tenant allowlist.
- Replace the development internal bearer token with workload identity or mTLS where available.
- Replace Vault dev mode with enterprise Vault/CyberArk/Key Vault and add PAT rotation/expiry handling.
- Use the Jira hostname allowlist with HTTPS-only URLs and production egress controls.
- Keep Jira egress exclusive to the tool broker via network policy.
- Make audit storage append-only and redact tokens, descriptions, comments, and sensitive custom fields.
- Add distributed tracing and production alerting around the existing rate limits,
  tool-call budgets, payload limits, and timeouts.
- Keep every Jira write behind the implemented expiring, actor- and
  conversation-bound single-use approval. Never accept tool arguments from the card
  submission.
- Keep the OpenClaw Gateway private: its bearer token is an operator credential, not
  end-user authorization. OpenClaw must not receive Jira PATs or direct Jira egress.

The policy module defaults closed: explicitly known reads are allowed, known writes need approval, and every unknown tool is denied.

# Connect Jira Data Center

JiraClaw uses one Jira personal access token per Teams user. Jira permissions remain
authoritative: every REST call is made with that user's PAT, and the PAT is resolved
from Vault only inside the Jira broker.

## Administrator checklist

1. Use Jira Core/Software 8.14+ or Jira Service Management 4.15+ and verify PATs are
   enabled by policy.
2. Publish an HTTPS base URL reachable from `jira-tool-broker`.
3. Add the exact hostname to `JIRA_ALLOWED_HOSTS`; no wildcards are supported.
4. Keep `JIRA_ALLOW_HTTP=false`.
5. Install the internal CA in the Agent API and broker images. Do not disable TLS
   verification.
6. Confirm pilot projects, workflows, issue types, required fields, and PAT expiry
   policy. The current create tool supports project, summary, description, and issue
   type; Jira-required custom fields need explicit mapping before rollout.

Example:

```text
JIRA_ALLOWED_HOSTS=jira.example.internal
JIRA_ALLOW_HTTP=false
JIRA_TIMEOUT_SECONDS=10
```

## User linking

1. In Jira, open Profile > Personal access tokens and create an expiring token.
2. In a personal Teams chat, send `link jira`. JiraClaw refuses to create link URLs in
   group chats or channels.
3. Open the one-time HTTPS form, enter the allowlisted Jira base URL and PAT, and
   submit.
4. JiraClaw validates `/rest/api/2/myself`, writes the PAT to Vault, stores only an
   opaque secret reference in PostgreSQL, and invalidates the link session.

The form link is random, expires after `JIRA_LINK_SESSION_TTL_SECONDS`, is bound to the
Teams actor that requested it, cannot be used concurrently, and is served with
`no-store`, `no-referrer`, CSP, and frame-denial headers. Never paste PATs into Teams.
The one-time token is placed in the URL fragment, so browsers do not send it in the
initial HTTP request or reverse-proxy access logs; the page removes the fragment from
browser history before submission.

Validate with a pilot account:

- `show my issues in DEMO` returns only issues visible to that user.
- A create/comment/transition request produces an approval card.
- Approving executes once; repeated submission returns conflict.
- Revoking the PAT in Jira causes later tools to fail without exposing Jira's body or
  token in logs.

## Exposed Jira operations

JiraClaw exposes a deliberate user-level allowlist rather than a generic REST proxy.
Reads include projects, JQL searches, issue details, transitions, comments, and
worklogs. Standard writes include create issue, controlled updates to summary,
description, labels, priority, or due date, assignment, comments, and transitions, and
they produce an
expiring approval card. Deleting one issue is high risk and requires the separate
destructive confirmation card. Bulk edits, administration, and arbitrary Jira REST
requests are not agent tools.

See Atlassian's [Data Center PAT documentation](https://confluence.atlassian.com/enterprise/using-personal-access-tokens-1026032365.html).
For the corporate-instance validation and project compatibility steps, see the
[corporate Jira rollout checklist](../real-jira-rollout.md).

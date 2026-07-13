# Architecture

```text
Teams -> teams-bot -> agent-api -> OpenClaw -> llm-gateway -> vLLM
                         |             |
                         |             +-> requests a caller-provided Jira tool
                         |
                         +-> policy -> jira-tool-broker -> Jira Data Center
                         +-> approvals / audit / PostgreSQL / Redis / Vault
```

The Agent API is the trust boundary. The bot authenticates to it with an internal
service credential, while user identity originates in Microsoft Entra ID. The Jira
broker resolves a user's secret reference server-side and invokes Jira using that
user's permissions. Neither the bot, OpenClaw, nor the model receives the PAT.

OpenClaw is the agent runtime from the first model turn. The Agent API supplies a
stable, opaque session identifier and Jira tool schemas. When OpenClaw returns a
tool call, the Agent API applies policy, invokes the Jira broker, and sends the result
back for a final response. OpenClaw's own operator tools are disabled for this agent;
only caller-provided Jira tools participate in the loop.

Read tools execute immediately. Medium-risk writes stop the model loop and persist
validated arguments as a pending approval. Teams renders an Adaptive Card containing
only an opaque approval ID. High-risk actions, currently a single issue deletion, render
a destructive confirmation card and the Agent API rejects approval requests that do not
carry that explicit confirmation. On approval, the broker atomically changes that row
from `pending` to `approved`, executes the stored operation once, and finishes it as
`executed` or `failed`. Expired, rejected, executed, or failed approvals cannot be
reused.

The Jira surface is deliberately typed and allowlisted: project listing, issue search and
details, transitions, comments, worklogs, controlled updates to summary/description/
labels/priority/due date, assignment, creation, commenting, and transition. JiraClaw
does not expose arbitrary Jira REST paths, bulk changes, or Jira administration.

The LLM gateway authenticates OpenClaw, enforces model and payload limits, rate-limits
requests in Redis, and proxies standard or streaming OpenAI-compatible completions to
vLLM.

`agent-api` also exposes the Jira identity lifecycle. It validates a PAT against
`/rest/api/2/myself`, stores it in Vault KV v2, and persists only the secret reference.
The Jira broker resolves that reference for each call and writes a redacted
audit event.

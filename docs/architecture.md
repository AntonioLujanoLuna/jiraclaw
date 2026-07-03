# Architecture

```text
Teams -> teams-bot -> agent-api -> agent runtime -> llm-gateway -> vLLM
                         |
                         +-> policy / approvals / audit / PostgreSQL / Redis
                         |
                         +-> jira-tool-broker -> Jira Data Center
```

The Agent API is the trust boundary. The bot authenticates to it with an internal service credential, while user identity originates in Microsoft Entra ID. The Jira broker resolves a user's secret reference server-side and invokes Jira using that user's permissions. Neither the bot, runtime, nor model receives the PAT.

`agent-api` currently exposes the stable message contract and returns a safe “runtime not configured” response. This lets the transport be deployed and tested without accidentally treating a placeholder as a functioning agent.


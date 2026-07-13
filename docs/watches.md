# Weekly Jira watches

JiraClaw owns the authorization and delivery parts of a watch. OpenClaw cron is only
the timer: it calls a private Agent API endpoint, which finds due subscriptions, uses
the owning user's Jira identity through the broker, and sends the resulting report to
that user's stored personal Teams conversation reference.

## Create a watch in Teams

In a personal chat with JiraClaw, send:

```text
/watch jira project = DEMO AND statusCategory != Done
```

The initial command schedules a weekly report for Monday 09:00 in `Europe/Madrid`.
The report includes issues updated since the prior successful run (or the prior seven
days for the first run). The watch uses the same user's Jira PAT and Jira permissions;
it cannot reveal issues the user could not read directly in Jira.

## Configure the OpenClaw timer

Set a distinct high-entropy `WATCH_RUNNER_TOKEN` in the deployment environment. Do not
reuse a user PAT. After the Gateway is running, an operator creates one recurring
OpenClaw command cron job that invokes the private runner endpoint. The job has no Jira
credentials and cannot select a user or JQL; it can only trigger due watches.

For the embedded Docker deployment, create this one command job after setting the
production token and recreating the OpenClaw service. It runs inside the container, so
the endpoint stays on the internal Docker network:

```powershell
docker compose --env-file .env.production -f docker-compose.production.yml --profile embedded-openclaw exec openclaw `
  node dist/index.js cron add --name jiraclaw-watch-runner --every 15m --no-deliver `
  --command 'node -e "fetch(''http://agent-api:8000/internal/watches/run'', {method: ''POST'', headers: {''X-Watch-Runner-Token'': process.env.WATCH_RUNNER_TOKEN}}).then(async r => {if (!r.ok) throw new Error(`watch runner returned ${r.status}: ${await r.text()}`)})"'
```

The job has no Jira credentials and cannot select a user or JQL; it can only trigger
due watches. Confirm it with `openclaw cron list`, then use the returned job ID to test
it with `openclaw cron run <job-id> --wait` and inspect executions with `openclaw cron
runs <job-id>`.

## Operational safeguards

- Watches are personal-chat-only and require the user to have linked Jira.
- Each run uses the existing Jira broker, per-user Vault secret, audit path, and Jira
  hostname allowlist.
- A runner call without the separate runner token is rejected.
- A failed Jira or Teams delivery leaves the watch due for a later retry; it does not
  advance the successful-run watermark.
- Do not enable OpenClaw's general cron mutation tool for normal Teams users.

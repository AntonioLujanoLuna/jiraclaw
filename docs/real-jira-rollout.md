# Corporate Jira rollout checklist

Use this guide after JiraClaw has been deployed and is ready to connect to the
corporate Jira Data Center instance. Complete it with a small pilot group before making
the Teams app broadly available.

JiraClaw uses each Teams user's Jira personal access token (PAT). It does not use a
shared Jira administrator account. The PAT is stored only in Vault and is resolved only
by `jira-tool-broker` for an individual request.

## 1. Prepare the Jira and network prerequisites

Before linking any user:

1. Confirm the target is Jira Data Center with PAT support enabled.
2. Choose one or two pilot projects and identify their project keys, issue types,
   workflows, and permission scheme.
3. Publish the Jira HTTPS hostname that JiraClaw will use. Add only that exact hostname
   to `JIRA_ALLOWED_HOSTS`; wildcards are not supported.
4. Ensure the deployment host can resolve and reach Jira over TCP 443. Only
   `jira-tool-broker` should be allowed to make Jira egress requests.
5. If Jira uses an internal certificate authority, install the corporate CA bundle in
   the Agent API and Jira broker images. Do not set `JIRA_ALLOW_HTTP=true` or disable
   TLS verification.
6. Set production configuration, for example:

```text
JIRA_ALLOWED_HOSTS=jira.corp.example
JIRA_ALLOW_HTTP=false
JIRA_TIMEOUT_SECONDS=10
```

Do not put Jira PATs in `.env` files, Docker Compose files, Teams messages, scripts, or
browser URLs. Each pilot user creates their own expiring PAT in Jira and links it using
the one-time form opened from a personal JiraClaw chat.

## 2. Build a project compatibility matrix

For each pilot project, have a Jira administrator record the following before enabling
write tools. This prevents the agent from proposing an action that the project cannot
complete.

| Area | Verify | JiraClaw consequence |
| --- | --- | --- |
| Project | Project key and user permissions | `list projects` and searches must show only projects the user may access. |
| Issue types | Allowed names for create | `create issue` sends the configured type name; project-specific types must be used. |
| Required fields | Every field mandatory at creation or edit | JiraClaw currently supports create fields `project`, `summary`, `description`, and `issue_type`; required custom fields need a typed JiraClaw extension before writes are enabled for that project. |
| Workflow | Available transition names per status | JiraClaw resolves the transition available to that user at approval time; transition names must be unambiguous. |
| Assignment | Jira username format and `Assign Issues` permission | `assign issue` uses the Jira Data Center username, not email address or Teams identity. |
| Edit fields | Field screen and edit permission | The controlled update tool permits only summary, description, labels, priority, and due date. Jira validates project-specific field screens and values. |
| Delete | Delete Issues permission and retention policy | `delete issue` is high risk and should remain unavailable to pilot users unless the organization explicitly approves it. |

Record project-specific facts in your deployment runbook, not in the model prompt. If a
project needs fields such as components, fix versions, sprint, customer, security level,
or other custom fields, add a separate typed tool and validation for that exact field.
Do not bypass the allowlist with an arbitrary REST tool.

## 3. Validate identity and reads for each pilot user

For every pilot account:

1. Open a **personal** chat with JiraClaw in Teams and send `link jira`.
2. Create an expiring Jira PAT with the user's normal Jira permissions.
3. Open the one-time HTTPS link and enter the exact corporate Jira base URL and PAT.
4. Confirm linking succeeds without exposing the token in Teams or logs.
5. Ask JiraClaw to list projects, search a pilot project, show a known issue, list its
   comments and worklogs, and list its available transitions.
6. Repeat the read test with a second user who has less Jira access. Verify that the
   second user cannot discover projects or issues outside their Jira permissions.

If a user cannot link, check the exact hostname allowlist, DNS, certificate chain, PAT
policy, and the broker's Jira reachability. Do not work around a failed link by sharing
another user's PAT.

## 4. Validate standard writes safely

Use a disposable pilot issue or dedicated pilot project. Every write must first show a
Teams approval card; approving it executes the stored operation once, while rejecting
or letting it expire leaves Jira unchanged.

Run these checks with a pilot user who has the corresponding Jira permission:

1. Create an issue with a supported issue type.
2. Add a comment.
3. Update one supported field at a time: summary, description, labels, priority, and
   due date.
4. Assign the issue using the exact Jira username returned or confirmed by the Jira
   administrator.
5. Move the issue through one available workflow transition.
6. Submit an approval twice and confirm the second request is rejected rather than
   causing a duplicate Jira write.

If a write fails due to a mandatory custom field, invalid priority, unavailable
transition, or field screen, do not loosen validation or add a generic Jira endpoint.
Document the project rule and add a typed, tested extension only if the workflow is an
approved product requirement.

## 5. High-risk deletion policy

Single-issue deletion is the only destructive Jira operation exposed by JiraClaw. It is
not part of normal pilot validation.

If the organization elects to allow it:

1. Confirm the Jira project's retention, backup, and Delete Issues policies permit it.
2. Restrict pilot membership to users with a legitimate business need.
3. Verify Teams renders the red `Permanently delete` confirmation card containing the
   issue key and an irreversible-action warning.
4. Verify that a normal approval request without `destructive_confirmation=true` is
   rejected by Agent API.
5. Test only with a disposable issue; confirm the action executes exactly once and is
   recorded in audit events.

Bulk deletion, bulk mutation, Jira administration, permission changes, and arbitrary
Jira REST calls remain unavailable even with a confirmation. They require a separate
administrative workflow outside JiraClaw.

## 6. Go/no-go criteria

Enable the Teams app for additional users only when all of the following are true:

- Every pilot user can link their own PAT through the secure form.
- Jira result visibility matches the user's native Jira permissions.
- Read tools work for each pilot project.
- Required-field, workflow, and assignee compatibility is documented for each enabled
  project.
- Standard writes require a card, execute once after approval, and are audited.
- PAT revocation and expiry fail closed without leaking a token or Jira response body.
- The operator can inspect health, audit events, and the Jira broker's redacted logs.

## 7. Rollback and incident response

If compatibility or authorization is incorrect:

1. Remove the affected users from the Teams app rollout or disable the bot's public
   route at the reverse proxy.
2. Revoke affected Jira PATs in Jira and remove their linked identities through the
   JiraClaw unlink flow.
3. Preserve request IDs and audit events for investigation.
4. Do not retry an uncertain write automatically. Reconcile the result in Jira first.
5. Fix the typed tool or project configuration, repeat the pilot validation, then
   resume rollout.

See [Jira Data Center setup](integrations/jira-data-center.md),
[deployment](deployment.md), and the [pilot runbook](runbook.md) for the surrounding
infrastructure and operational checks.

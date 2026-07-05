# Connect Microsoft Teams

JiraClaw accepts messages through Azure Bot Service and the Bot Framework adapter. The
adapter validates Bot Framework requests; JiraClaw additionally rejects activities
whose Teams tenant ID does not exactly match `TEAMS_TENANT_ID`. The stable user key is
the Teams-provided Entra `aadObjectId`.

## 1. Register the bot

1. In the target Microsoft Entra tenant, create a single-tenant app registration.
2. Record its Application (client) ID and Directory (tenant) ID.
3. Create a client secret for a pilot, or configure the credential mechanism supported
   by your production Azure Bot deployment. Store it in the deployment secret manager.
4. Create an Azure Bot resource using that app registration.
5. Enable the Microsoft Teams channel.
6. Set the messaging endpoint to
   `https://<PUBLIC_HOST>/api/messages`.

Configure JiraClaw:

```text
TEAMS_BOT_ID=<application-client-id>
TEAMS_BOT_PASSWORD=<client-secret>
TEAMS_TENANT_ID=<directory-tenant-id>
PUBLIC_BASE_URL=https://<PUBLIC_HOST>
```

Do not leave `TEAMS_TENANT_ID` empty in a deployed environment. The bot runs as
single-tenant when `TEAMS_BOT_ID` is set, and the application layer performs a second
tenant comparison before accepting the actor identity.

## 2. Create the Teams app package

Prepare a 192x192 color PNG and a transparent 32x32 outline PNG. Then run:

```powershell
./scripts/build-teams-package.ps1 `
  -TeamsAppId "<teams-package-guid>" `
  -BotAppId "<application-client-id>" `
  -PublicHost "jiraclaw.example.internal" `
  -ColorIconPath "C:\path\color.png" `
  -OutlineIconPath "C:\path\outline.png"
```

Upload `jiraclaw-teams.zip` through Teams Admin Center or Developer Portal, apply the
organization's app permission/setup policies, and install it for pilot users.

## 3. Validate

1. Open a personal chat with JiraClaw.
2. Send `link jira`; the response must contain an HTTPS `Link Jira` button and must
   never request a PAT in chat.
3. Send a message from another tenant or a test activity with a different tenant ID;
   JiraClaw must reject it.
4. Confirm messages reach the bot and `x-request-id` values appear in Agent API logs.

## SSO scope

The Jira workflow does not require a Microsoft Graph access token: Bot Framework
authenticates the incoming activity and Teams supplies `aadObjectId`. Enable Teams SSO
only if the deployment needs Graph or verified profile attributes beyond that identity.
Microsoft currently supports bot SSO in personal and group chat scopes, not channel
scope. For SSO, configure the Entra API scope/OAuth connection, add
`webApplicationInfo` and `token.botframework.com` to the manifest, and implement the
token-exchange consent flow before using Graph-derived claims for authorization.

Official references:

- [Configure a Teams bot for SSO](https://learn.microsoft.com/en-us/microsoftteams/platform/bots/how-to/authentication/bot-sso-overview)
- [Configure the Entra application](https://learn.microsoft.com/en-us/microsoftteams/platform/bots/how-to/authentication/bot-sso-register-aad)
- [Update the Teams app manifest](https://learn.microsoft.com/en-us/microsoftteams/platform/bots/how-to/authentication/bot-sso-manifest)

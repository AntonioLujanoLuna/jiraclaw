import { ActivityHandler, CardFactory, TurnContext, type Activity } from "botbuilder";

import type { AgentApi, AgentMessageRequest } from "./agentApiClient.js";

function requestContext(activity: Activity, aadObjectId: string): Omit<AgentMessageRequest, "message"> {
  const conversationType = activity.conversation?.conversationType;
  const scope =
    conversationType === "personal"
      ? "personal"
      : conversationType === "groupChat"
        ? "groupChat"
        : "channel";
  return {
    actor: {
      aad_object_id: aadObjectId,
      email:
        (activity.from as typeof activity.from & { userPrincipalName?: string }).userPrincipalName ??
        `${aadObjectId}@teams.invalid`,
      display_name: activity.from.name ?? "Unknown user",
    },
    teams: {
      tenant_id: activity.conversation?.tenantId ?? "",
      conversation_id: activity.conversation.id,
      channel_id: activity.channelData?.channel?.id,
      scope,
    },
  };
}

function jiraLinkAttachment(url: string, expiresInSeconds: number) {
  return CardFactory.adaptiveCard({
    $schema: "http://adaptivecards.io/schemas/adaptive-card.json",
    type: "AdaptiveCard",
    version: "1.4",
    body: [
      { type: "TextBlock", text: "Link Jira Data Center", weight: "Bolder", size: "Medium" },
      {
        type: "TextBlock",
        text: `Open the secure form to validate and store your Jira PAT. This link expires in ${Math.ceil(expiresInSeconds / 60)} minutes.`,
        wrap: true,
      },
    ],
    actions: [{ type: "Action.OpenUrl", title: "Link Jira", url }],
  });
}

function approvalAttachment(card: NonNullable<Awaited<ReturnType<AgentApi["sendMessage"]>>["approval_card"]>) {
  const destructive = card.risk_level === "high";
  return CardFactory.adaptiveCard({
    $schema: "http://adaptivecards.io/schemas/adaptive-card.json",
    type: "AdaptiveCard",
    version: "1.4",
    body: [
      {
        type: "TextBlock",
        text: destructive ? "High-risk Jira action" : "Jira action requires approval",
        weight: "Bolder",
        size: "Medium",
        color: destructive ? "Attention" : "Default",
      },
      { type: "TextBlock", text: card.summary, wrap: true },
      ...(destructive
        ? [
            {
              type: "TextBlock",
              text: "This action is irreversible. Select the destructive confirmation only if you intend to permanently delete this Jira issue.",
              wrap: true,
              color: "Attention",
              weight: "Bolder",
            },
          ]
        : []),
      { type: "TextBlock", text: `Expires: ${card.expires_at}`, wrap: true, isSubtle: true },
    ],
    actions: [
      {
        type: "Action.Submit",
        title: destructive ? "Permanently delete" : "Approve",
        style: destructive ? "destructive" : "positive",
        data: {
          approval_action: "approve",
          approval_id: card.approval_id,
          destructive_confirmation: destructive,
        },
      },
      {
        type: "Action.Submit",
        title: "Reject",
        data: { approval_action: "reject", approval_id: card.approval_id },
      },
    ],
  });
}

export class TeamsAgentBot extends ActivityHandler {
  constructor(
    private readonly client: AgentApi,
    private readonly allowedTenantId = "",
  ) {
    super();
    this.onMessage(async (context, next) => {
      const activity = context.activity;
      const tenantId = activity.conversation?.tenantId ?? "";
      if (this.allowedTenantId && tenantId !== this.allowedTenantId) {
        await context.sendActivity("This JiraClaw deployment is not available in your tenant.");
        await next();
        return;
      }
      const aadObjectId = activity.from?.aadObjectId;
      if (!aadObjectId) {
        await context.sendActivity("I could not verify your Microsoft Entra identity.");
        await next();
        return;
      }

      const contextPayload = requestContext(activity, aadObjectId);
      const action = activity.value as
        | {
            approval_action?: "approve" | "reject";
            approval_id?: string;
            destructive_confirmation?: boolean;
          }
        | undefined;
      if (action?.approval_id && action.approval_action) {
        const result = await this.client.decideApproval(
          action.approval_id,
          action.approval_action,
          contextPayload,
          action.destructive_confirmation === true,
        );
        await context.sendActivity(result.text);
        await next();
        return;
      }

      const text = TurnContext.removeRecipientMention(activity)?.trim() ?? "";
      if (!text) {
        await next();
        return;
      }

      if (["link jira", "vincular jira", "/link jira"].includes(text.toLocaleLowerCase())) {
        if (contextPayload.teams.scope !== "personal") {
          await context.sendActivity("For security, link Jira from a personal chat with JiraClaw.");
          await next();
          return;
        }
        const link = await this.client.createJiraLinkSession(contextPayload);
        await context.sendActivity({
          type: "message",
          text: "Use the secure form to link your Jira account. Never paste a PAT into chat.",
          attachments: [jiraLinkAttachment(link.url, link.expires_in_seconds)],
        });
        await next();
        return;
      }

      const watchPrefix = "/watch jira ";
      if (text.toLocaleLowerCase().startsWith(watchPrefix)) {
        if (contextPayload.teams.scope !== "personal") {
          await context.sendActivity("Jira watches can be created only from a personal chat with JiraClaw.");
          await next();
          return;
        }
        const jql = text.slice(watchPrefix.length).trim();
        if (!jql) {
          await context.sendActivity("Usage: /watch jira <JQL>. It runs weekly on Monday at 09:00 Europe/Madrid.");
          await next();
          return;
        }
        if (!this.client.createJiraWatch) {
          await context.sendActivity("Jira watch creation is not available in this bot configuration.");
          await next();
          return;
        }
        const watch = await this.client.createJiraWatch(
          contextPayload,
          jql,
          TurnContext.getConversationReference(activity),
        );
        await context.sendActivity(`Weekly Jira watch created (${watch.id}). Next run: ${watch.next_run_at}`);
        await next();
        return;
      }

      const result = await this.client.sendMessage({
        message: { text, attachments: activity.attachments ?? [] },
        ...contextPayload,
      });
      await context.sendActivity({
        type: "message",
        text: result.text,
        attachments: result.approval_card ? [approvalAttachment(result.approval_card)] : [],
      });
      await next();
    });
  }
}

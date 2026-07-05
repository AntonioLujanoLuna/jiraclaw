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
      email: activity.from.name ?? "unknown@example.invalid",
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

function approvalAttachment(card: NonNullable<Awaited<ReturnType<AgentApi["sendMessage"]>>["approval_card"]>) {
  return CardFactory.adaptiveCard({
    $schema: "http://adaptivecards.io/schemas/adaptive-card.json",
    type: "AdaptiveCard",
    version: "1.4",
    body: [
      { type: "TextBlock", text: "Jira action requires approval", weight: "Bolder", size: "Medium" },
      { type: "TextBlock", text: card.summary, wrap: true },
      { type: "TextBlock", text: `Expires: ${card.expires_at}`, wrap: true, isSubtle: true },
    ],
    actions: [
      {
        type: "Action.Submit",
        title: "Approve",
        style: "positive",
        data: { approval_action: "approve", approval_id: card.approval_id },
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
  constructor(private readonly client: AgentApi) {
    super();
    this.onMessage(async (context, next) => {
      const activity = context.activity;
      const aadObjectId = activity.from?.aadObjectId;
      if (!aadObjectId) {
        await context.sendActivity("I could not verify your Microsoft Entra identity.");
        await next();
        return;
      }

      const contextPayload = requestContext(activity, aadObjectId);
      const action = activity.value as
        | { approval_action?: "approve" | "reject"; approval_id?: string }
        | undefined;
      if (action?.approval_id && action.approval_action) {
        const result = await this.client.decideApproval(
          action.approval_id,
          action.approval_action,
          contextPayload,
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

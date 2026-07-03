import { ActivityHandler, TurnContext } from "botbuilder";

import { AgentApiClient } from "./agentApiClient.js";

export class TeamsAgentBot extends ActivityHandler {
  constructor(private readonly client: AgentApiClient) {
    super();
    this.onMessage(async (context, next) => {
      const activity = context.activity;
      const aadObjectId = activity.from?.aadObjectId;
      if (!aadObjectId) {
        await context.sendActivity("I could not verify your Microsoft Entra identity.");
        await next();
        return;
      }

      const text = TurnContext.removeRecipientMention(activity)?.trim() ?? "";
      if (!text) {
        await next();
        return;
      }

      const conversationType = activity.conversation?.conversationType;
      const scope = conversationType === "personal" ? "personal" : conversationType === "groupChat" ? "groupChat" : "channel";
      const result = await this.client.sendMessage({
        message: { text, attachments: activity.attachments ?? [] },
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
      });
      await context.sendActivity(result.text);
      await next();
    });
  }
}


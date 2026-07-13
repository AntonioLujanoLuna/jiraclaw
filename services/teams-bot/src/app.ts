import { CloudAdapter, ConfigurationBotFrameworkAuthentication } from "botbuilder";
import express from "express";

import { AgentApiClient } from "./agentApiClient.js";
import { TeamsAgentBot } from "./bot.js";
import type { Config } from "./config.js";

export function createApp(config: Config) {
  const app = express();
  app.use(express.json());
  app.get("/health", (_request, response) => {
    response.json({ status: "ok", service: "teams-bot" });
  });

  const auth = new ConfigurationBotFrameworkAuthentication({
    MicrosoftAppId: config.TEAMS_BOT_ID,
    MicrosoftAppPassword: config.TEAMS_BOT_PASSWORD,
    MicrosoftAppTenantId: config.TEAMS_TENANT_ID,
    MicrosoftAppType: config.TEAMS_BOT_ID ? "SingleTenant" : "MultiTenant",
  });
  const adapter = new CloudAdapter(auth);
  const bot = new TeamsAgentBot(new AgentApiClient(config), config.TEAMS_TENANT_ID);

  adapter.onTurnError = async (context, error) => {
    console.error(JSON.stringify({ level: "error", message: "bot turn failed", error: error.message }));
    await context.sendActivity("The request could not be completed.");
  };
  app.post("/api/messages", (request, response) => {
    void adapter.process(request, response, (context) => bot.run(context));
  });
  app.post("/internal/proactive", async (request, response) => {
    const expected = `Bearer ${config.AGENT_API_INTERNAL_TOKEN}`;
    if (request.header("authorization") !== expected) {
      response.status(401).json({ detail: "Invalid service token" });
      return;
    }
    const { reference, text } = request.body as { reference?: object; text?: string };
    if (!reference || typeof text !== "string" || !text.trim()) {
      response.status(400).json({ detail: "reference and text are required" });
      return;
    }
    try {
      await adapter.continueConversationAsync(config.TEAMS_BOT_ID, reference, async (context) => {
        await context.sendActivity(text);
      });
      response.status(202).json({ status: "accepted" });
    } catch (error) {
      response.status(502).json({ detail: error instanceof Error ? error.message : "Delivery failed" });
    }
  });
  return app;
}

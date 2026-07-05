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
  return app;
}

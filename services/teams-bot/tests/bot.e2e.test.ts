import { ActivityTypes, TestAdapter, type Activity } from "botbuilder";
import { createServer } from "node:http";
import { describe, expect, it, vi } from "vitest";

import { AgentApiClient, type AgentApi } from "../src/agentApiClient.js";
import { TeamsAgentBot } from "../src/bot.js";
import { loadConfig } from "../src/config.js";

function incoming(overrides: Partial<Activity> = {}): Partial<Activity> {
  return {
    type: ActivityTypes.Message,
    text: "Create a bug in DEMO",
    channelId: "msteams",
    serviceUrl: "https://smba.trafficmanager.net/emea/",
    from: { id: "teams-user", name: "Demo User", aadObjectId: "aad-demo" },
    recipient: { id: "bot", name: "JiraClaw" },
    conversation: {
      id: "conversation-1",
      isGroup: false,
      name: "Demo chat",
      conversationType: "personal",
      tenantId: "tenant-1",
    },
    ...overrides,
  };
}

describe("Teams bot approval flow", () => {
  it("renders an approval card and executes its approve action", async () => {
    const client: AgentApi = {
      sendMessage: vi.fn().mockResolvedValue({
        type: "message",
        text: "Approval required.",
        approval_card: {
          approval_id: "11111111-1111-1111-1111-111111111111",
          summary: "Create Bug in DEMO: Login failure",
          expires_at: "2026-07-05T12:10:00Z",
        },
      }),
      decideApproval: vi.fn().mockResolvedValue({
        approval_id: "11111111-1111-1111-1111-111111111111",
        status: "executed",
        text: "Completed: Create Bug in DEMO: Login failure",
      }),
      createJiraLinkSession: vi.fn(),
    };
    const bot = new TeamsAgentBot(client);
    const adapter = new TestAdapter(async (context) => bot.run(context));

    await adapter
      .send(incoming())
      .assertReply((activity) => {
        expect(activity.text).toBe("Approval required.");
        const card = activity.attachments?.[0]?.content as {
          actions: Array<{ data: Record<string, string | boolean> }>;
        };
        expect(card.actions[0]?.data).toEqual({
          approval_action: "approve",
          approval_id: "11111111-1111-1111-1111-111111111111",
          destructive_confirmation: false,
        });
      });

    await adapter
      .send(
        incoming({
          text: undefined,
          value: {
            approval_action: "approve",
            approval_id: "11111111-1111-1111-1111-111111111111",
          },
        }),
      )
      .assertReply("Completed: Create Bug in DEMO: Login failure");

    expect(client.decideApproval).toHaveBeenCalledWith(
      "11111111-1111-1111-1111-111111111111",
      "approve",
      expect.objectContaining({
        actor: expect.objectContaining({ aad_object_id: "aad-demo" }),
        teams: expect.objectContaining({ conversation_id: "conversation-1" }),
      }),
      false,
    );
  });

  it("requires an explicit destructive confirmation for a high-risk approval", async () => {
    const client: AgentApi = {
      sendMessage: vi.fn().mockResolvedValue({
        type: "message",
        text: "Deletion requires confirmation.",
        approval_card: {
          approval_id: "44444444-4444-4444-4444-444444444444",
          summary: "PERMANENTLY DELETE Jira issue DEMO-1",
          expires_at: "2026-07-05T12:10:00Z",
          risk_level: "high",
        },
      }),
      decideApproval: vi.fn().mockResolvedValue({
        approval_id: "44444444-4444-4444-4444-444444444444",
        status: "executed",
        text: "Completed: PERMANENTLY DELETE Jira issue DEMO-1",
      }),
      createJiraLinkSession: vi.fn(),
    };
    const bot = new TeamsAgentBot(client);
    const adapter = new TestAdapter(async (context) => bot.run(context));

    await adapter.send(incoming()).assertReply((activity) => {
      const card = activity.attachments?.[0]?.content as {
        actions: Array<{ title: string; data: Record<string, string | boolean> }>;
      };
      expect(card.actions[0]).toMatchObject({
        title: "Permanently delete",
        data: {
          approval_action: "approve",
          approval_id: "44444444-4444-4444-4444-444444444444",
          destructive_confirmation: true,
        },
      });
    });

    await adapter
      .send(
        incoming({
          text: undefined,
          value: {
            approval_action: "approve",
            approval_id: "44444444-4444-4444-4444-444444444444",
            destructive_confirmation: true,
          },
        }),
      )
      .assertReply("Completed: PERMANENTLY DELETE Jira issue DEMO-1");

    expect(client.decideApproval).toHaveBeenCalledWith(
      "44444444-4444-4444-4444-444444444444",
      "approve",
      expect.any(Object),
      true,
    );
  });

  it("routes rejection without executing a new message turn", async () => {
    const client: AgentApi = {
      sendMessage: vi.fn(),
      decideApproval: vi.fn().mockResolvedValue({
        approval_id: "22222222-2222-2222-2222-222222222222",
        status: "rejected",
        text: "Action rejected; Jira was not changed.",
      }),
      createJiraLinkSession: vi.fn(),
    };
    const bot = new TeamsAgentBot(client);
    const adapter = new TestAdapter(async (context) => bot.run(context));

    await adapter
      .send(
        incoming({
          text: undefined,
          value: {
            approval_action: "reject",
            approval_id: "22222222-2222-2222-2222-222222222222",
          },
        }),
      )
      .assertReply("Action rejected; Jira was not changed.");

    expect(client.sendMessage).not.toHaveBeenCalled();
  });

  it("runs the card flow through the real Agent API HTTP client", async () => {
    const requests: Array<{ url: string; authorization?: string }> = [];
    const server = createServer((request, response) => {
      requests.push({
        url: request.url ?? "",
        authorization: request.headers.authorization,
      });
      response.setHeader("content-type", "application/json");
      if (request.url === "/api/messages") {
        response.end(
          JSON.stringify({
            type: "message",
            text: "Approval required.",
            approval_card: {
              approval_id: "33333333-3333-3333-3333-333333333333",
              summary: "Create Bug in DEMO: Login failure",
              expires_at: "2026-07-05T12:10:00Z",
            },
          }),
        );
        return;
      }
      if (
        request.url ===
        "/api/approvals/33333333-3333-3333-3333-333333333333/approve"
      ) {
        response.end(
          JSON.stringify({
            approval_id: "33333333-3333-3333-3333-333333333333",
            status: "executed",
            text: "Completed through HTTP.",
          }),
        );
        return;
      }
      response.statusCode = 404;
      response.end("{}");
    });
    await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));

    try {
      const address = server.address();
      if (!address || typeof address === "string") throw new Error("Test server did not bind");
      const config = loadConfig({
        AGENT_API_URL: `http://127.0.0.1:${address.port}`,
        AGENT_API_INTERNAL_TOKEN: "test-service-token",
      });
      const bot = new TeamsAgentBot(new AgentApiClient(config));
      const adapter = new TestAdapter(async (context) => bot.run(context));

      await adapter.send(incoming()).assertReply((activity) => {
        expect(activity.attachments).toHaveLength(1);
      });
      await adapter
        .send(
          incoming({
            text: undefined,
            value: {
              approval_action: "approve",
              approval_id: "33333333-3333-3333-3333-333333333333",
            },
          }),
        )
        .assertReply("Completed through HTTP.");

      expect(requests).toEqual([
        { url: "/api/messages", authorization: "Bearer test-service-token" },
        {
          url: "/api/approvals/33333333-3333-3333-3333-333333333333/approve",
          authorization: "Bearer test-service-token",
        },
      ]);
    } finally {
      await new Promise<void>((resolve, reject) =>
        server.close((error) => (error ? reject(error) : resolve())),
      );
    }
  });

  it("blocks activities from a different tenant", async () => {
    const client: AgentApi = {
      sendMessage: vi.fn(),
      decideApproval: vi.fn(),
      createJiraLinkSession: vi.fn(),
    };
    const bot = new TeamsAgentBot(client, "allowed-tenant");
    const adapter = new TestAdapter(async (context) => bot.run(context));
    await adapter.send(incoming()).assertReply(
      "This JiraClaw deployment is not available in your tenant.",
    );
    expect(client.sendMessage).not.toHaveBeenCalled();
  });

  it("renders a secure Jira linking URL instead of requesting a PAT in chat", async () => {
    const client: AgentApi = {
      sendMessage: vi.fn(),
      decideApproval: vi.fn(),
      createJiraLinkSession: vi.fn().mockResolvedValue({
        url: "https://jiraclaw.example.internal/jira/link#token=opaque",
        expires_in_seconds: 600,
      }),
    };
    const bot = new TeamsAgentBot(client);
    const adapter = new TestAdapter(async (context) => bot.run(context));
    await adapter
      .send(incoming({ text: "link jira" }))
      .assertReply((activity) => {
        expect(activity.text).toContain("Never paste a PAT into chat");
        const card = activity.attachments?.[0]?.content as {
          actions: Array<{ url: string }>;
        };
        expect(card.actions[0]?.url).toContain("/jira/link#token=");
      });
    expect(client.sendMessage).not.toHaveBeenCalled();
  });

  it("never exposes a Jira linking URL in a group chat", async () => {
    const client: AgentApi = {
      sendMessage: vi.fn(),
      decideApproval: vi.fn(),
      createJiraLinkSession: vi.fn(),
    };
    const bot = new TeamsAgentBot(client);
    const adapter = new TestAdapter(async (context) => bot.run(context));
    await adapter
      .send(
        incoming({
          text: "link jira",
          conversation: {
            id: "group-1",
            isGroup: true,
            name: "Group chat",
            conversationType: "groupChat",
            tenantId: "tenant-1",
          },
        }),
      )
      .assertReply("For security, link Jira from a personal chat with JiraClaw.");
    expect(client.createJiraLinkSession).not.toHaveBeenCalled();
  });

  it("creates a weekly Jira watch only from a personal chat", async () => {
    const client: AgentApi = {
      sendMessage: vi.fn(),
      decideApproval: vi.fn(),
      createJiraLinkSession: vi.fn(),
      createJiraWatch: vi.fn().mockResolvedValue({
        id: "55555555-5555-5555-5555-555555555555",
        jql: "project = DEMO",
        timezone: "Europe/Madrid",
        weekday: 0,
        hour: 9,
        minute: 0,
        next_run_at: "2026-07-20T07:00:00Z",
      }),
    };
    const bot = new TeamsAgentBot(client);
    const adapter = new TestAdapter(async (context) => bot.run(context));

    await adapter
      .send(incoming({ text: "/watch jira project = DEMO" }))
      .assertReply("Weekly Jira watch created (55555555-5555-5555-5555-555555555555). Next run: 2026-07-20T07:00:00Z");

    expect(client.createJiraWatch).toHaveBeenCalledWith(
      expect.objectContaining({ teams: expect.objectContaining({ scope: "personal" }) }),
      "project = DEMO",
      expect.objectContaining({ conversation: expect.objectContaining({ id: "conversation-1" }) }),
    );
  });
});

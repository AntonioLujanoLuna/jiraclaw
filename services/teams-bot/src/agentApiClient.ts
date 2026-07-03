import type { Config } from "./config.js";

export interface AgentMessageRequest {
  message: { text: string; attachments: unknown[] };
  actor: { aad_object_id: string; email: string; display_name: string };
  teams: {
    tenant_id: string;
    conversation_id: string;
    channel_id?: string;
    scope: "personal" | "groupChat" | "channel";
  };
}

export interface AgentMessageResponse {
  type: "message";
  text: string;
  request_id?: string;
}

export class AgentApiClient {
  constructor(private readonly config: Config) {}

  async sendMessage(payload: AgentMessageRequest): Promise<AgentMessageResponse> {
    const response = await fetch(`${this.config.AGENT_API_URL}/api/messages`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${this.config.AGENT_API_INTERNAL_TOKEN}`,
        "content-type": "application/json",
        "x-request-id": crypto.randomUUID(),
      },
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(15_000),
    });
    if (!response.ok) throw new Error(`Agent API returned ${response.status}`);
    return (await response.json()) as AgentMessageResponse;
  }
}


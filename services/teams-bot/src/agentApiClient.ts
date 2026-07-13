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
  approval_card?: {
    approval_id: string;
    summary: string;
    expires_at: string;
    risk_level?: "medium" | "high";
  };
  request_id?: string;
}

export interface ApprovalActionResponse {
  approval_id: string;
  status: "rejected" | "executed" | "failed" | "expired";
  text: string;
}

export interface JiraLinkSessionResponse {
  url: string;
  expires_in_seconds: number;
}

export interface JiraWatchResponse {
  id: string;
  jql: string;
  timezone: string;
  weekday: number;
  hour: number;
  minute: number;
  next_run_at: string;
}

export interface AgentApi {
  sendMessage(payload: AgentMessageRequest): Promise<AgentMessageResponse>;
  decideApproval(
    approvalId: string,
    decision: "approve" | "reject",
    context: Omit<AgentMessageRequest, "message">,
    destructiveConfirmation?: boolean,
  ): Promise<ApprovalActionResponse>;
  createJiraLinkSession(
    context: Omit<AgentMessageRequest, "message">,
  ): Promise<JiraLinkSessionResponse>;
  createJiraWatch?(
    context: Omit<AgentMessageRequest, "message">,
    jql: string,
    reference: unknown,
  ): Promise<JiraWatchResponse>;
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

  async decideApproval(
    approvalId: string,
    decision: "approve" | "reject",
    context: Omit<AgentMessageRequest, "message">,
    destructiveConfirmation = false,
  ): Promise<ApprovalActionResponse> {
    const response = await fetch(
      `${this.config.AGENT_API_URL}/api/approvals/${encodeURIComponent(approvalId)}/${decision}`,
      {
        method: "POST",
        headers: {
          authorization: `Bearer ${this.config.AGENT_API_INTERNAL_TOKEN}`,
          "content-type": "application/json",
          "x-request-id": crypto.randomUUID(),
        },
        body: JSON.stringify({ ...context, destructive_confirmation: destructiveConfirmation }),
        signal: AbortSignal.timeout(45_000),
      },
    );
    if (!response.ok) throw new Error(`Agent API returned ${response.status}`);
    return (await response.json()) as ApprovalActionResponse;
  }

  async createJiraLinkSession(
    context: Omit<AgentMessageRequest, "message">,
  ): Promise<JiraLinkSessionResponse> {
    const response = await fetch(`${this.config.AGENT_API_URL}/api/jira/link-session`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${this.config.AGENT_API_INTERNAL_TOKEN}`,
        "content-type": "application/json",
        "x-request-id": crypto.randomUUID(),
      },
      body: JSON.stringify(context),
      signal: AbortSignal.timeout(15_000),
    });
    if (!response.ok) throw new Error(`Agent API returned ${response.status}`);
    return (await response.json()) as JiraLinkSessionResponse;
  }

  async createJiraWatch(
    context: Omit<AgentMessageRequest, "message">,
    jql: string,
    reference: unknown,
  ): Promise<JiraWatchResponse> {
    const response = await fetch(`${this.config.AGENT_API_URL}/api/watches`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${this.config.AGENT_API_INTERNAL_TOKEN}`,
        "content-type": "application/json",
        "x-request-id": crypto.randomUUID(),
      },
      body: JSON.stringify({ ...context, jql, reference }),
      signal: AbortSignal.timeout(15_000),
    });
    if (!response.ok) throw new Error(`Agent API returned ${response.status}`);
    return (await response.json()) as JiraWatchResponse;
  }
}

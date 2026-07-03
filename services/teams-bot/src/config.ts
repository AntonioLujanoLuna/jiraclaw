import { z } from "zod";

const schema = z.object({
  PORT: z.coerce.number().int().positive().default(3978),
  TEAMS_BOT_ID: z.string().default(""),
  TEAMS_BOT_PASSWORD: z.string().default(""),
  TEAMS_TENANT_ID: z.string().default(""),
  AGENT_API_URL: z.string().url().default("http://localhost:8000"),
  AGENT_API_INTERNAL_TOKEN: z.string().min(1).default("change-me"),
});

export type Config = z.infer<typeof schema>;
export const loadConfig = (env: NodeJS.ProcessEnv = process.env): Config => schema.parse(env);


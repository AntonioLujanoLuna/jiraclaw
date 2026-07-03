import { describe, expect, it } from "vitest";

import { loadConfig } from "../src/config.js";

describe("config", () => {
  it("loads safe local defaults", () => {
    const config = loadConfig({});
    expect(config.PORT).toBe(3978);
    expect(config.AGENT_API_URL).toBe("http://localhost:8000");
  });
});

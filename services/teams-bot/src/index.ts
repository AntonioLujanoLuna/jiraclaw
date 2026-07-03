import { createApp } from "./app.js";
import { loadConfig } from "./config.js";

const config = loadConfig();
createApp(config).listen(config.PORT, () => {
  console.log(JSON.stringify({ level: "info", message: "teams-bot listening", port: config.PORT }));
});


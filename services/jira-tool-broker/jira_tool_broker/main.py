from fastapi import FastAPI

app = FastAPI(title="Jira Tool Broker", version="0.1.0")


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "jira-tool-broker"}

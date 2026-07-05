import os

from fastapi import Depends, FastAPI, Header, HTTPException

app = FastAPI(title="Development Jira Fake", version="0.1.0")
expected_pat = os.getenv("JIRA_FAKE_PAT", "demo-pat-123")


def authenticate(authorization: str | None = Header(default=None)) -> None:
    if authorization != f"Bearer {expected_pat}":
        raise HTTPException(status_code=401, detail="Invalid PAT")


ISSUE = {
    "id": "10001",
    "key": "DEMO-1",
    "fields": {
        "summary": "Demo login failure",
        "description": "Users cannot sign in to the demo environment.",
        "status": {"name": "In Progress"},
        "assignee": {"displayName": "Demo User"},
        "priority": {"name": "High"},
        "issuetype": {"name": "Bug"},
        "updated": "2026-07-03T12:00:00.000+0000",
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/rest/api/2/myself", dependencies=[Depends(authenticate)])
async def myself() -> dict[str, object]:
    return {
        "name": "demo.user",
        "displayName": "Demo User",
        "emailAddress": "demo.user@example.com",
        "active": True,
    }


@app.get("/rest/api/2/search", dependencies=[Depends(authenticate)])
async def search(jql: str, maxResults: int = 25) -> dict[str, object]:  # noqa: N803
    issues = [ISSUE] if "DEMO" in jql.upper() or "ASSIGNEE" in jql.upper() else []
    return {"startAt": 0, "maxResults": maxResults, "total": len(issues), "issues": issues}


@app.get("/rest/api/2/issue/{key}", dependencies=[Depends(authenticate)])
async def issue(key: str) -> dict[str, object]:
    if key.upper() != "DEMO-1":
        raise HTTPException(status_code=404, detail="Issue not found")
    return ISSUE


@app.get("/rest/api/2/issue/{key}/transitions", dependencies=[Depends(authenticate)])
async def transitions(key: str) -> dict[str, object]:
    if key.upper() != "DEMO-1":
        raise HTTPException(status_code=404, detail="Issue not found")
    return {
        "transitions": [
            {"id": "21", "name": "Done", "to": {"id": "10002", "name": "Done"}},
            {
                "id": "31",
                "name": "Back to To Do",
                "to": {"id": "10000", "name": "To Do"},
            },
        ]
    }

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
created_issues: list[dict[str, object]] = []
comments: list[dict[str, object]] = []
transitions_applied: list[dict[str, object]] = []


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


@app.post("/rest/api/2/issue", dependencies=[Depends(authenticate)])
async def create_issue(payload: dict[str, object]) -> dict[str, object]:
    fields = payload.get("fields")
    if not isinstance(fields, dict):
        raise HTTPException(status_code=400, detail="fields are required")
    key = f"DEMO-{len(created_issues) + 2}"
    issue_value: dict[str, object] = {
        "id": str(10001 + len(created_issues) + 1),
        "key": key,
        "fields": fields,
    }
    created_issues.append(issue_value)
    return issue_value


@app.post("/rest/api/2/issue/{key}/comment", dependencies=[Depends(authenticate)])
async def add_comment(key: str, payload: dict[str, object]) -> dict[str, object]:
    if key.upper() != "DEMO-1":
        raise HTTPException(status_code=404, detail="Issue not found")
    body = payload.get("body")
    if not isinstance(body, str) or not body:
        raise HTTPException(status_code=400, detail="body is required")
    comment = {"id": str(len(comments) + 1), "body": body, "issue_key": key.upper()}
    comments.append(comment)
    return comment


@app.post(
    "/rest/api/2/issue/{key}/transitions",
    dependencies=[Depends(authenticate)],
    status_code=204,
)
async def apply_transition(key: str, payload: dict[str, object]) -> None:
    if key.upper() != "DEMO-1":
        raise HTTPException(status_code=404, detail="Issue not found")
    transition = payload.get("transition")
    if not isinstance(transition, dict) or transition.get("id") not in {"21", "31"}:
        raise HTTPException(status_code=400, detail="Invalid transition")
    transitions_applied.append({"issue_key": key.upper(), "transition_id": transition["id"]})


@app.get("/__test/state")
async def test_state() -> dict[str, object]:
    return {
        "created_issues": created_issues,
        "comments": comments,
        "transitions_applied": transitions_applied,
    }

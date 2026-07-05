import uuid
from typing import Annotated

from agent_schemas import ApprovalActionRequest, ApprovalActionResponse
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from .approvals import approve_and_execute, reject_approval
from .config import Settings, get_settings
from .db import get_session
from .main_auth import require_internal_token

router = APIRouter(
    prefix="/api/approvals",
    tags=["approvals"],
    dependencies=[Depends(require_internal_token)],
)


@router.post("/{approval_id}/approve", response_model=ApprovalActionResponse)
async def approve(
    approval_id: uuid.UUID,
    payload: ApprovalActionRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApprovalActionResponse:
    try:
        return await approve_and_execute(
            session, approval_id, payload, settings, request.state.request_id
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{approval_id}/reject", response_model=ApprovalActionResponse)
async def reject(
    approval_id: uuid.UUID,
    payload: ApprovalActionRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ApprovalActionResponse:
    try:
        return await reject_approval(session, approval_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

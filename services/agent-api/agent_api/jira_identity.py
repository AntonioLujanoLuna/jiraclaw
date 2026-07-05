import uuid

from agent_schemas import UserIdentity
from platform_core import JiraDataCenterClient, VaultClient, validate_jira_base_url
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings
from .models import JiraIdentity, JiraIdentityStatus, User


async def link_jira_identity(
    session: AsyncSession,
    settings: Settings,
    actor: UserIdentity,
    base_url: str,
    pat: str,
) -> tuple[uuid.UUID, str, str | None]:
    safe_url = validate_jira_base_url(
        base_url, settings.jira_hosts, allow_http=settings.jira_allow_http
    )
    async with JiraDataCenterClient(
        safe_url, pat, timeout_seconds=settings.jira_timeout_seconds
    ) as jira:
        jira_user = await jira.get_myself()

    user_statement = (
        insert(User)
        .values(
            aad_object_id=actor.aad_object_id,
            email=actor.email,
            display_name=actor.display_name,
        )
        .on_conflict_do_update(
            index_elements=[User.aad_object_id],
            set_={"email": actor.email, "display_name": actor.display_name},
        )
        .returning(User.id)
    )
    user_id = (await session.execute(user_statement)).scalar_one()
    secret_path = f"users/{user_id}/jira"
    async with VaultClient(
        settings.vault_addr,
        settings.vault_token.get_secret_value(),
        mount=settings.vault_mount,
    ) as vault:
        secret_ref = await vault.put_secret(secret_path, {"pat": pat})

    identity_statement = (
        insert(JiraIdentity)
        .values(
            user_id=user_id,
            jira_base_url=safe_url,
            jira_username=jira_user.name,
            jira_email=jira_user.email_address,
            secret_ref=secret_ref,
            auth_type="pat",
            status=JiraIdentityStatus.active,
        )
        .on_conflict_do_update(
            index_elements=[JiraIdentity.user_id],
            set_={
                "jira_base_url": safe_url,
                "jira_username": jira_user.name,
                "jira_email": jira_user.email_address,
                "secret_ref": secret_ref,
                "auth_type": "pat",
                "status": JiraIdentityStatus.active,
            },
        )
    )
    await session.execute(identity_statement)
    await session.commit()
    return user_id, jira_user.name, jira_user.email_address


async def get_jira_identity_status(
    session: AsyncSession, aad_object_id: str
) -> JiraIdentity | None:
    result = await session.execute(
        select(JiraIdentity).join(User).where(User.aad_object_id == aad_object_id)
    )
    return result.scalar_one_or_none()


async def unlink_jira_identity(
    session: AsyncSession, settings: Settings, aad_object_id: str
) -> bool:
    identity = await get_jira_identity_status(session, aad_object_id)
    if identity is None:
        return False
    async with VaultClient(
        settings.vault_addr,
        settings.vault_token.get_secret_value(),
        mount=settings.vault_mount,
    ) as vault:
        await vault.delete_secret(identity.secret_ref)
    await session.execute(delete(JiraIdentity).where(JiraIdentity.id == identity.id))
    await session.commit()
    return True

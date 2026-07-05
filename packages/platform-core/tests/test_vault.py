import httpx
import pytest
from platform_core import VaultClient


@pytest.mark.asyncio
async def test_vault_kv_v2_round_trip_contract() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "POST":
            return httpx.Response(200, json={"data": {"version": 1}})
        return httpx.Response(200, json={"data": {"data": {"pat": "secret"}}})

    async with VaultClient(
        "http://vault.test", "root", transport=httpx.MockTransport(handler)
    ) as vault:
        ref = await vault.put_secret("users/1/jira", {"pat": "secret"})
        secret = await vault.get_secret(ref)
    assert ref == "vault://secret/users/1/jira"
    assert secret == {"pat": "secret"}
    assert requests[0].headers["X-Vault-Token"] == "root"

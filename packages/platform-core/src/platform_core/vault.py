from typing import Any

import httpx


class VaultError(RuntimeError):
    pass


class VaultClient:
    def __init__(
        self,
        address: str,
        token: str,
        *,
        mount: str = "secret",
        timeout_seconds: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._mount = mount.strip("/")
        self._client = httpx.AsyncClient(
            base_url=address.rstrip("/"),
            headers={"X-Vault-Token": token},
            timeout=httpx.Timeout(timeout_seconds),
            transport=transport,
        )

    async def __aenter__(self) -> "VaultClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def put_secret(self, path: str, data: dict[str, Any]) -> str:
        response = await self._client.post(
            f"/v1/{self._mount}/data/{path.strip('/')}", json={"data": data}
        )
        if response.is_error:
            raise VaultError("Could not store Jira credentials")
        return f"vault://{self._mount}/{path.strip('/')}"

    async def get_secret(self, secret_ref: str) -> dict[str, Any]:
        prefix = f"vault://{self._mount}/"
        if not secret_ref.startswith(prefix):
            raise VaultError("Invalid secret reference")
        path = secret_ref.removeprefix(prefix)
        response = await self._client.get(f"/v1/{self._mount}/data/{path}")
        if response.is_error:
            raise VaultError("Could not resolve Jira credentials")
        try:
            return response.json()["data"]["data"]
        except (KeyError, TypeError, ValueError) as exc:
            raise VaultError("Vault returned an invalid response") from exc

    async def delete_secret(self, secret_ref: str) -> None:
        prefix = f"vault://{self._mount}/"
        if not secret_ref.startswith(prefix):
            raise VaultError("Invalid secret reference")
        response = await self._client.delete(
            f"/v1/{self._mount}/metadata/{secret_ref.removeprefix(prefix)}"
        )
        if response.is_error and response.status_code != 404:
            raise VaultError("Could not delete Jira credentials")

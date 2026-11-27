"""
Server-side Supabase REST, Auth, RPC, and Storage client for SmartVote.

Uses `httpx` directly against Supabase's PostgREST, GoTrue Auth, and Storage APIs
so all privileged operations stay strictly on the Python backend using the
`service_role` key without exposing it to the browser.
"""

from typing import Any
import httpx
from flask import current_app


class SupabaseError(Exception):
    """Raised when a Supabase API or RPC request fails."""

    def __init__(self, message: str, status_code: int = 500, details: Any = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details


class SupabaseClient:
    """Lightweight, server-side Supabase HTTP client."""

    def __init__(
        self,
        url: str | None = None,
        anon_key: str | None = None,
        service_role_key: str | None = None,
        timeout: float = 15.0,
    ):
        self.url = (url or current_app.config.get("SUPABASE_URL", "")).rstrip("/")
        self.anon_key = anon_key or current_app.config.get("SUPABASE_ANON_KEY", "")
        self.service_role_key = service_role_key or current_app.config.get("SUPABASE_SERVICE_ROLE_KEY", "")
        self.timeout = timeout

    def _ensure_configured(self) -> None:
        if not self.url or not self.service_role_key:
            raise SupabaseError(
                "Supabase is not configured. Check SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in .env.",
                status_code=503,
            )

    def _service_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        self._ensure_configured()
        headers = {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
            "Content-Type": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    def _anon_headers(self, bearer_token: str | None = None) -> dict[str, str]:
        if not self.url or not self.anon_key:
            raise SupabaseError(
                "Supabase anon key is not configured.",
                status_code=503,
            )
        headers = {
            "apikey": self.anon_key,
            "Content-Type": "application/json",
        }
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        return headers

    @staticmethod
    def _handle_response(resp: httpx.Response) -> Any:
        try:
            data = resp.json() if resp.content else None
        except ValueError:
            data = resp.text

        if resp.status_code >= 400:
            msg = "Supabase request failed."
            if isinstance(data, dict):
                msg = data.get("msg") or data.get("message") or data.get("error_description") or data.get("error") or msg
            raise SupabaseError(msg, status_code=resp.status_code, details=data)
        return data

    # ------------------------------------------------------------------
    # PostgREST Table Operations (Service Role - Server Side Only)
    # ------------------------------------------------------------------
    def select(
        self,
        table: str,
        columns: str = "*",
        filters: dict[str, str] | None = None,
        order: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
        single: bool = False,
    ) -> Any:
        params: dict[str, Any] = {"select": columns}
        if filters:
            params.update(filters)
        if order:
            params["order"] = order
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset

        headers = self._service_headers()
        if single:
            headers["Accept"] = "application/vnd.pgrst.object+json"

        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(f"{self.url}/rest/v1/{table}", params=params, headers=headers)
            if single and resp.status_code == 406:
                return None
            return self._handle_response(resp)

    def insert(self, table: str, payload: dict[str, Any] | list[dict[str, Any]], upsert: bool = False) -> Any:
        prefer = "return=representation"
        if upsert:
            prefer = "resolution=merge-duplicates,return=representation"
        headers = self._service_headers({"Prefer": prefer})
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(f"{self.url}/rest/v1/{table}", json=payload, headers=headers)
            return self._handle_response(resp)

    def update(self, table: str, filters: dict[str, str], payload: dict[str, Any]) -> Any:
        headers = self._service_headers({"Prefer": "return=representation"})
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.patch(
                f"{self.url}/rest/v1/{table}",
                params=filters,
                json=payload,
                headers=headers,
            )
            return self._handle_response(resp)

    def delete(self, table: str, filters: dict[str, str]) -> Any:
        headers = self._service_headers({"Prefer": "return=representation"})
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.delete(
                f"{self.url}/rest/v1/{table}",
                params=filters,
                headers=headers,
            )
            return self._handle_response(resp)

    def rpc(self, function_name: str, params: dict[str, Any] | None = None) -> Any:
        headers = self._service_headers()
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.url}/rest/v1/rpc/{function_name}",
                json=params or {},
                headers=headers,
            )
            return self._handle_response(resp)

    # ------------------------------------------------------------------
    # Supabase GoTrue Auth API
    # ------------------------------------------------------------------
    def auth_signup(self, email: str, password: str, user_metadata: dict[str, Any] | None = None) -> Any:
        payload = {
            "email": email,
            "password": password,
            "data": user_metadata or {},
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.url}/auth/v1/signup",
                json=payload,
                headers=self._anon_headers(),
            )
            return self._handle_response(resp)

    def auth_login(self, email: str, password: str) -> Any:
        payload = {"email": email, "password": password}
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.url}/auth/v1/token?grant_type=password",
                json=payload,
                headers=self._anon_headers(),
            )
            return self._handle_response(resp)

    def auth_get_user(self, access_token: str) -> Any:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(
                f"{self.url}/auth/v1/user",
                headers=self._anon_headers(bearer_token=access_token),
            )
            return self._handle_response(resp)

    def auth_recover(self, email: str, redirect_to: str | None = None) -> Any:
        payload: dict[str, Any] = {"email": email}
        params = {"redirect_to": redirect_to} if redirect_to else None
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.url}/auth/v1/recover",
                params=params,
                json=payload,
                headers=self._anon_headers(),
            )
            return self._handle_response(resp)

    def auth_admin_update_user(self, user_id: str, attributes: dict[str, Any]) -> Any:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.put(
                f"{self.url}/auth/v1/admin/users/{user_id}",
                json=attributes,
                headers=self._service_headers(),
            )
            return self._handle_response(resp)

    # ------------------------------------------------------------------
    # Supabase Storage API (Candidate Photos)
    # ------------------------------------------------------------------
    def upload_file(self, bucket: str, object_path: str, file_bytes: bytes, content_type: str) -> str:
        self._ensure_configured()
        headers = {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.url}/storage/v1/object/{bucket}/{object_path}",
                content=file_bytes,
                headers=headers,
            )
            self._handle_response(resp)
        return f"{self.url}/storage/v1/object/public/{bucket}/{object_path}"

    def delete_file(self, bucket: str, object_path: str) -> Any:
        headers = self._service_headers()
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.delete(
                f"{self.url}/storage/v1/object/{bucket}/{object_path}",
                headers=headers,
            )
            return self._handle_response(resp)

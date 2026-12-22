"""Lightweight Supabase PostgREST client using httpx (zero extra SDK deps)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class SupabaseStore:
    """Optional cloud persistence backed by Supabase PostgREST.

    SQLite remains the primary local store so offline usage and pytest suites
    always succeed; when configured and reachable, writes are mirrored to
    Supabase in real time.
    """

    def __init__(
        self,
        *,
        url: str = "",
        key: str = "",
        enabled: bool = True,
        timeout: float = 6.0,
    ) -> None:
        self.url = url.strip().rstrip("/")
        self.key = key.strip()
        self.enabled = bool(enabled and self.url and self.key)
        self.timeout = timeout
        self.last_status: str = "disabled" if not self.enabled else "configured"
        self.last_error: str | None = None

    @property
    def rest_base(self) -> str:
        return f"{self.url}/rest/v1"

    def _headers(self, *, prefer: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def ping(self) -> dict[str, Any]:
        """Check connectivity to Supabase PostgREST without exposing secrets."""
        if not self.enabled:
            self.last_status = "disabled"
            return self.status_info()

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    f"{self.rest_base}/ml_sessions",
                    params={"select": "session_id", "limit": "1"},
                    headers=self._headers(),
                )
            if resp.status_code == 200:
                self.last_status = "connected"
                self.last_error = None
            elif resp.status_code == 404 or "PGRST205" in resp.text or "does not exist" in resp.text:
                self.last_status = "tables_missing"
                self.last_error = "Run backend/supabase_schema.sql in Supabase SQL Editor."
            else:
                self.last_status = "error"
                self.last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
        except Exception as exc:  # pragma: no cover - network dependent
            self.last_status = "unreachable"
            self.last_error = str(exc)
            logger.warning("Supabase ping failed: %s", exc)

        return self.status_info()

    def status_info(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "url": self.url if self.enabled else None,
            "status": self.last_status,
            "error": self.last_error,
        }

    def select(self, table: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    f"{self.rest_base}/{table}",
                    params=params or {"select": "*"},
                    headers=self._headers(),
                )
            if resp.status_code == 200:
                self.last_status = "connected"
                self.last_error = None
                data = resp.json()
                return data if isinstance(data, list) else []
            self._record_http_error(table, resp)
        except Exception as exc:  # pragma: no cover - network dependent
            self.last_status = "unreachable"
            self.last_error = str(exc)
            logger.warning("Supabase select(%s) failed: %s", table, exc)
        return []

    def upsert(
        self,
        table: str,
        row: dict[str, Any],
        *,
        on_conflict: str | None = None,
    ) -> bool:
        if not self.enabled:
            return False
        params = {"on_conflict": on_conflict} if on_conflict else None
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.rest_base}/{table}",
                    params=params,
                    headers=self._headers(prefer="resolution=merge-duplicates,return=minimal"),
                    json=row,
                )
            if resp.status_code in (200, 201, 204):
                self.last_status = "connected"
                self.last_error = None
                return True
            self._record_http_error(table, resp)
        except Exception as exc:  # pragma: no cover - network dependent
            self.last_status = "unreachable"
            self.last_error = str(exc)
            logger.warning("Supabase upsert(%s) failed: %s", table, exc)
        return False

    def insert(self, table: str, row: dict[str, Any]) -> bool:
        if not self.enabled:
            return False
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.rest_base}/{table}",
                    headers=self._headers(prefer="return=minimal"),
                    json=row,
                )
            if resp.status_code in (200, 201, 204):
                self.last_status = "connected"
                self.last_error = None
                return True
            self._record_http_error(table, resp)
        except Exception as exc:  # pragma: no cover - network dependent
            self.last_status = "unreachable"
            self.last_error = str(exc)
            logger.warning("Supabase insert(%s) failed: %s", table, exc)
        return False

    def update(self, table: str, match: dict[str, str], values: dict[str, Any]) -> bool:
        if not self.enabled:
            return False
        params = {k: f"eq.{v}" for k, v in match.items()}
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.patch(
                    f"{self.rest_base}/{table}",
                    params=params,
                    headers=self._headers(prefer="return=minimal"),
                    json=values,
                )
            if resp.status_code in (200, 204):
                self.last_status = "connected"
                self.last_error = None
                return True
            self._record_http_error(table, resp)
        except Exception as exc:  # pragma: no cover - network dependent
            self.last_status = "unreachable"
            self.last_error = str(exc)
            logger.warning("Supabase update(%s) failed: %s", table, exc)
        return False

    def _record_http_error(self, table: str, resp: httpx.Response) -> None:
        if resp.status_code == 404 or "PGRST205" in resp.text or "does not exist" in resp.text:
            self.last_status = "tables_missing"
            self.last_error = f"Table '{table}' missing. Run backend/supabase_schema.sql in Supabase SQL Editor."
        else:
            self.last_status = "error"
            self.last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
        logger.warning("Supabase request on %s failed: %s", table, self.last_error)

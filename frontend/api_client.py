"""Thin HTTP client for the FinSight AI backend."""
from __future__ import annotations

import os

import requests


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class ApiClient:
    def __init__(self, base_url: str | None = None, token: str | None = None, timeout: int = 60):
        self.base_url = (base_url or os.getenv("API_URL", "http://127.0.0.1:8000")).rstrip("/")
        self.token = token
        self.timeout = timeout  # generous: free hosting tiers can take ~a minute to wake up
        self.username: str | None = None
        self.role: str | None = None

    def _request(self, method: str, path: str, **kwargs):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            resp = requests.request(method, f"{self.base_url}/api/v1{path}", headers=headers,
                                    timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            raise ApiError(0, f"Cannot reach the API at {self.base_url}. Is the backend running? ({exc})")
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except ValueError:
                detail = resp.text
            if isinstance(detail, list):  # FastAPI validation errors
                detail = "; ".join(f"{'.'.join(str(p) for p in d.get('loc', []))}: {d.get('msg')}" for d in detail)
            raise ApiError(resp.status_code, str(detail))
        return resp.json()

    def login(self, username: str, password: str) -> None:
        data = self._request("POST", "/auth/login", data={"username": username, "password": password})
        self.token, self.username, self.role = data["access_token"], data["username"], data["role"]

    def health(self) -> dict:
        return self._request("GET", "/health")

    def get(self, path: str, **params):
        return self._request("GET", path, params={k: v for k, v in params.items() if v not in (None, "")})

    def post(self, path: str, payload: dict):
        return self._request("POST", path, json=payload)

    def patch(self, path: str, payload: dict):
        return self._request("PATCH", path, json=payload)

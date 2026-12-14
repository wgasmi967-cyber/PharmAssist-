"""Private Supabase Storage access; keys and credentials never leave backend."""
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from fastapi import HTTPException
from app.core.config import settings


class DocumentStorage:
    def __init__(self):
        if not settings.supabase_url.startswith("https://") or not settings.supabase_service_role_key:
            raise HTTPException(503, "Stockage documentaire non configuré.")
        self.base = settings.supabase_url.rstrip("/")
        self.bucket = quote(settings.supabase_documents_bucket, safe="")

    def _request(self, key: str, method: str, data: bytes | None = None, mime: str | None = None):
        url = f"{self.base}/storage/v1/object/{self.bucket}/{quote(key, safe='/')}"
        headers = {"Authorization": f"Bearer {settings.supabase_service_role_key}",
                   "apikey": settings.supabase_service_role_key}
        if mime:
            headers["Content-Type"] = mime
        request = Request(url, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=20) as response:
                return response.read()
        except (HTTPError, URLError, TimeoutError) as exc:
            raise HTTPException(502, "Service de stockage indisponible.") from exc

    def upload(self, key: str, data: bytes, mime: str):
        self._request(key, "POST", data, mime)

    def retrieve(self, key: str):
        return self._request(key, "GET")

    def delete(self, key: str):
        self._request(key, "DELETE")

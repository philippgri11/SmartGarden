from __future__ import annotations

import hmac
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response

from app.config import get_settings
from app.logging_config import configure_logging


settings = get_settings()
configure_logging(settings)

app = FastAPI(title="SmartGarden Remote Gate", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)

HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "host",
}

REMOTE_ACCESS_JWT_HEADER = "X-SmartGarden-Access-Jwt"
REMOTE_ACCESS_SERVICE_TOKEN_HEADER = "X-SmartGarden-Access-Service-Token-Id"
REMOTE_PAGES_PROXY_HEADER = "X-SmartGarden-Pages-Proxy-Id"
CLOUDFLARE_SERVICE_TOKEN_ID_HEADER = "Cf-Access-Client-Id"
CLOUDFLARE_SERVICE_TOKEN_SECRET_HEADER = "Cf-Access-Client-Secret"


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
async def ready() -> dict[str, str]:
    return {"status": "ok"}


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def proxy_remote_request(path: str, request: Request) -> Response:
    normalized_path = "/" + path
    if request.method == "OPTIONS":
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    identity = verify_cloudflare_access(request)
    decision = await decide_request(request, normalized_path)
    if not decision.allowed:
        raise HTTPException(status_code=decision.status_code, detail=decision.reason)

    body = decision.body
    if body is None:
        body = await request.body()

    return await forward_request(request, normalized_path, body, identity)


class GateDecision:
    def __init__(self, allowed: bool, reason: str = "", body: bytes | None = None, status_code: int = 403) -> None:
        self.allowed = allowed
        self.reason = reason
        self.body = body
        self.status_code = status_code


def verify_cloudflare_access(request: Request) -> dict[str, Any]:
    if not settings.cloudflare_access_enforce:
        return {"email": "local-dev", "sub": "local-dev"}

    team_domain = settings.cloudflare_access_team_domain
    audiences = [
        item.strip()
        for item in (settings.cloudflare_access_audience or "").split(",")
        if item.strip()
    ]
    if not team_domain or not audiences:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cloudflare Access is required but not configured on the remote gate.",
        )

    token = request.headers.get(REMOTE_ACCESS_JWT_HEADER) or request.headers.get("Cf-Access-Jwt-Assertion")
    service_token_id = request.headers.get(CLOUDFLARE_SERVICE_TOKEN_ID_HEADER)
    service_token_secret = request.headers.get(CLOUDFLARE_SERVICE_TOKEN_SECRET_HEADER)
    if service_token_id or service_token_secret:
        if has_valid_service_token_pair(service_token_id, service_token_secret):
            return {"email": "cloudflare-pages-proxy", "sub": "cloudflare-pages-proxy"}
        if not token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Cloudflare Access service token invalid.")

    pages_proxy_id = request.headers.get(REMOTE_PAGES_PROXY_HEADER) or request.headers.get(REMOTE_ACCESS_SERVICE_TOKEN_HEADER)
    if pages_proxy_id and settings.cloudflare_access_service_token_id and hmac.compare_digest(pages_proxy_id, settings.cloudflare_access_service_token_id):
        return {"email": "cloudflare-pages-proxy", "sub": "cloudflare-pages-proxy"}

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Cloudflare Access token missing.")

    import jwt
    from jwt import PyJWKClient

    if not team_domain.endswith(".cloudflareaccess.com"):
        team_domain = f"{team_domain}.cloudflareaccess.com"

    jwks_url = f"https://{team_domain}/cdn-cgi/access/certs"
    try:
        jwk_client = PyJWKClient(jwks_url)
        signing_key = jwk_client.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=audiences,
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Cloudflare Access token invalid.") from exc


def has_valid_service_token_pair(service_token_id: str | None, service_token_secret: str | None) -> bool:
    expected_id = settings.cloudflare_access_service_token_id
    expected_secret = settings.cloudflare_access_service_token_secret
    if not service_token_id or not service_token_secret or not expected_id or not expected_secret:
        return False
    return hmac.compare_digest(service_token_id, expected_id) and hmac.compare_digest(service_token_secret, expected_secret)


async def decide_request(_: Request, path: str) -> GateDecision:
    if not path.startswith("/api/"):
        return GateDecision(
            False,
            "Only API requests are accepted by the remote gate.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    return GateDecision(True)


async def forward_request(request: Request, path: str, body: bytes, identity: dict[str, Any]) -> Response:
    target = f"{settings.remote_gate_internal_api_base_url.rstrip('/')}{path}"
    if request.url.query:
        target = f"{target}?{request.url.query}"

    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in HOP_BY_HOP_HEADERS
        and not key.lower().startswith("cf-access")
        and key.lower() != REMOTE_ACCESS_JWT_HEADER.lower()
        and key.lower() != REMOTE_ACCESS_SERVICE_TOKEN_HEADER.lower()
        and key.lower() != REMOTE_PAGES_PROXY_HEADER.lower()
    }
    headers["x-smartgarden-remote-user"] = str(identity.get("email") or identity.get("sub") or "unknown")
    headers["x-smartgarden-remote-gate"] = "cloudflare-access"

    async with httpx.AsyncClient(timeout=30.0) as client:
        upstream = await client.request(request.method, target, content=body, headers=headers)

    response_headers = {
        key: value
        for key, value in upstream.headers.items()
        if key.lower() not in HOP_BY_HOP_HEADERS
    }
    return Response(content=upstream.content, status_code=upstream.status_code, headers=response_headers)


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

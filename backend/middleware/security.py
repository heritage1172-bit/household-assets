"""Security middleware: headers, HTTPS redirect, and rate limiting infrastructure."""

import os

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded


# ---------------------- 安全头中间件 ----------------------
class SecurityHeadersMiddleware:
    """ASGI middleware that injects defense-in-depth HTTP response headers.

    Adds CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy and
    Permissions-Policy on every HTTP response. Adds Strict-Transport-Security
    only when ENVIRONMENT=production so local development over HTTP is not
    forced into HTTPS by browsers caching HSTS.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = message.get("headers", [])

                # 开发环境允许内联脚本（前端页面大量使用内联 <script>）
                # 生产环境应重构为外部 JS 文件后移除 'unsafe-inline'
                is_prod = os.environ.get("ENVIRONMENT") == "production"
                script_src = (
                    b"script-src 'self'"
                    if is_prod else
                    b"script-src 'self' 'unsafe-inline'"
                )

                csp_value = (
                    b"default-src 'self'; "
                    + script_src +
                    b" cdn.jsdelivr.net cdnjs.cloudflare.com cdn.tailwindcss.com; "
                    b"style-src 'self' 'unsafe-inline' cdn.jsdelivr.net cdn.tailwindcss.com; "
                    b"font-src 'self' cdnjs.cloudflare.com cdn.jsdelivr.net; "
                    b"img-src 'self' data:; "
                    b"connect-src 'self' cdn.jsdelivr.net cdn.tailwindcss.com; "
                    b"frame-ancestors 'none'; "
                    b"base-uri 'self'; "
                    b"form-action 'self';"
                )

                security_headers = {
                    b"content-security-policy": csp_value,
                    b"x-frame-options": b"DENY",
                    b"x-content-type-options": b"nosniff",
                    b"referrer-policy": b"strict-origin-when-cross-origin",
                    b"permissions-policy": b"geolocation=(), microphone=(), camera=()",
                    # Legacy header for older IE versions; mirrors CSP value
                    b"x-content-security-policy": csp_value,
                }

                # HSTS only in production — never send in dev to avoid
                # browsers pinning HTTPS for localhost.
                if os.environ.get("ENVIRONMENT") == "production":
                    security_headers[b"strict-transport-security"] = (
                        b"max-age=31536000; includeSubDomains"
                    )

                for key, value in security_headers.items():
                    headers.append([key, value])

                message["headers"] = headers

            await send(message)

        await self.app(scope, receive, send_with_headers)


# ---------------------- HTTPS 重定向中间件 ----------------------
class HTTPSRedirectMiddleware:
    """ASGI middleware that redirects unencrypted HTTP requests to HTTPS.

    Active only when ENVIRONMENT=production. In development we leave plain
    HTTP alone so localhost work continues without TLS setup.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Skip redirect logic entirely outside production
        if os.environ.get("ENVIRONMENT") != "production":
            await self.app(scope, receive, send)
            return

        # Already HTTPS — pass through
        if scope.get("scheme") == "https":
            await self.app(scope, receive, send)
            return

        # Build redirect target
        headers = dict(scope.get("headers", []))
        host = headers.get(b"host", b"localhost").decode("latin-1")
        path = scope.get("path", "/")
        query_string = scope.get("query_string", b"").decode("latin-1")

        url = f"https://{host}{path}"
        if query_string:
            url = f"{url}?{query_string}"

        await send({
            "type": "http.response.start",
            "status": 307,
            "headers": [[b"location", url.encode("utf-8")]],
        })
        await send({
            "type": "http.response.body",
            "body": b"",
        })


# ---------------------- 限流器与处理器 ----------------------
# IP-based rate limiter — slowapi default. Route decorators in Plan 02
# wire this to /api/login and /api/change-password.
limiter = Limiter(key_func=get_remote_address)


def _rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded):
    """Return a 429 response with Retry-After header when rate limit is hit."""
    retry_after = str(exc.description) if exc.description else "60"
    return JSONResponse(
        status_code=429,
        content={
            "success": False,
            "code": 429,
            "message": "请求过于频繁，请稍后再试",
            "retry_after": retry_after,
        },
        headers={"Retry-After": retry_after},
    )

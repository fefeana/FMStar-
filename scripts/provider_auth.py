"""Server-side provider credential resolution for FMStar.

Secrets are read only from the process environment. Never return token values
from status endpoints, logs, reprs, or user-facing errors.
"""
import os
import urllib.parse

_PROVIDER_RULES = {
    "munsit": {
        "url_env": "FMSTAR_MUNSIT_MCP_URL",
        "default_url": "https://mcp.munsit.com/mcp",
        "token_env": "FMSTAR_MUNSIT_MCP_ACCESS_TOKEN",
        "hosts": {"mcp.munsit.com", "sa.mcp.munsit.com", "ae.mcp.munsit.com"},
        "paths": {"/mcp"},
        "auth_header": "Authorization",
        "scheme": "Bearer",
        "auth_note": "OAuth access token; interactive OAuth refresh is not configured yet.",
    },
    "video_render": {
        "url_env": "FMSTAR_VIDEO_RENDER_MCP_URL",
        "default_url": "https://video-render.regiq.in/api/mcp",
        "token_env": "FMSTAR_VIDEO_RENDER_TOKEN",
        "hosts": {"video-render.regiq.in"},
        "paths": {"/api/mcp"},
        "auth_header": "Authorization",
        "scheme": "Bearer",
        "auth_note": "Server-side bearer token from the provider dashboard.",
    },
}


class ProviderAuthError(RuntimeError):
    pass


class ProviderConfig:
    __slots__ = ("provider", "url", "headers", "configured", "auth_note")

    def __init__(self, provider, url, headers, configured, auth_note):
        self.provider = provider
        self.url = url
        self.headers = dict(headers)
        self.configured = bool(configured)
        self.auth_note = auth_note

    def __repr__(self):
        return (
            f"ProviderConfig(provider={self.provider!r}, url={self.url!r}, "
            f"configured={self.configured!r}, headers=<redacted>)"
        )


def resolve_mcp_provider(provider, environ=None):
    """Resolve a known provider using an allowlisted HTTPS host and env secret."""
    env = os.environ if environ is None else environ
    key = str(provider or "").strip().lower()
    rule = _PROVIDER_RULES.get(key)
    if not rule:
        raise ProviderAuthError("Unknown MCP provider.")
    url = (env.get(rule["url_env"]) or rule["default_url"]).strip()
    parsed = urllib.parse.urlparse(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.hostname.lower() not in rule["hosts"]
        or parsed.path not in rule["paths"]
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ProviderAuthError("Provider URL is not on the approved HTTPS host allowlist.")
    token = (env.get(rule["token_env"]) or "").strip()
    headers = {}
    if token:
        headers[rule["auth_header"]] = f'{rule["scheme"]} {token}'
    return ProviderConfig(key, url, headers, bool(token), rule["auth_note"])


def provider_status(environ=None):
    """Return non-sensitive readiness metadata for configured providers."""
    env = os.environ if environ is None else environ
    result = {}
    for name in sorted(_PROVIDER_RULES):
        try:
            config = resolve_mcp_provider(name, env)
            result[name] = {
                "configured": config.configured,
                "url": config.url,
                "authentication": "configured" if config.configured else "missing",
                "note": config.auth_note,
            }
        except ProviderAuthError:
            result[name] = {
                "configured": False,
                "url": None,
                "authentication": "invalid_configuration",
                "note": "Provider configuration must use its approved HTTPS host.",
            }
    return result

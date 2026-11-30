"""One httpx client factory for every outbound call.

httpx parses NO_PROXY from the environment, and this VM's NO_PROXY
contains bracketed IPv6 entries ("[::1]") that plain httpx.Client()
cannot parse — it raises InvalidURL before any request. So the proxy
is taken explicitly from the environment and trust_env is off. The
system CA bundle is used when present (the egress proxy's cert chains
to it); otherwise httpx's default bundle applies. With no proxy set
(the real Tailscale server), this is a direct client.
"""

import os
import ssl
from pathlib import Path

import httpx


def http_client(
    headers: dict[str, str] | None = None,
    timeout: float = 30.0,
    follow_redirects: bool = False,
) -> httpx.Client:
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    system_ca = Path("/etc/ssl/certs/ca-certificates.crt")
    verify: bool | ssl.SSLContext = (
        ssl.create_default_context(cafile=str(system_ca))
        if system_ca.exists()
        else True
    )
    return httpx.Client(
        headers=headers or {},
        timeout=timeout,
        follow_redirects=follow_redirects,
        trust_env=False,
        proxy=proxy,
        verify=verify,
    )

"""2C.06 · MCP in Production — Authentication, Versioning, and Reliability

Problem: A shop server that works in a demo isn't ready for production. Anyone
who finds the URL can call it, one client can flood it, a slow carrier API can
hold every request open, load balancers have nothing cheap to probe, nobody can
see which tools get used, and clients can't tell when a new release breaks them.

Solution: A streamable-HTTP shop server with the production basics: bearer-token
auth, a semantic version in its server info, a /health route, a per-client rate
limit, a usage counter, and a hard timeout on a slow downstream call that falls
back to a cached answer instead of failing. The demo starts it on 127.0.0.1 and
probes each.

Flow:
  Probe:     GET /health, no token -> GET /mcp without a token gets 401
  Connect:   send the bearer token -> check the major version
  Each call: count and rate-limit -> carrier call with a timeout -> fresh or cached ETA ↺

Run: pip install mcp, then python 2C.06.py (it starts and stops its own server on
127.0.0.1).
"""

# Standard library: asyncio runs the demo, collections holds the counters,
# socket finds a free port, time drives the rate limit, urllib makes plain GETs.
import asyncio
import collections
import socket
import time  # token expiry and the rate-limit window
import urllib.error
import urllib.request

# Third-party: anyio for the timeout, httpx2 to add the auth header, uvicorn to serve.
import anyio
import httpx2  # the HTTP client library that mcp itself uses
import uvicorn
# The MCP SDK: client and HTTP transport, server, and the auth pieces.
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token  # who is calling
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
# Starlette types for the plain /health route.
from starlette.requests import Request
from starlette.responses import JSONResponse

# The server's public identity, and the one token the demo verifier accepts.
PUBLIC_URL = "https://shop.example.com/mcp"  # what clients see, behind TLS
DEMO_TOKEN = "demo-token-123"


# Checks the bearer token on every /mcp request; the SDK calls it before any tool runs.
class DemoTokenVerifier:
    """Accepts one fixed token. In production, verify OAuth 2.1 access tokens from
    your authorization server: check the JWT signature, expiry, issuer and
    audience (or call its introspection endpoint), then build the AccessToken."""

    # Called by the auth middleware with the bearer token from each request.
    async def verify_token(self, token: str) -> AccessToken | None:
        if token != DEMO_TOKEN:
            return None  # the SDK answers 401
        # Who the caller is, what it may do, which server the token is for, and expiry.
        return AccessToken(token=token, client_id="support-bot", scopes=["orders:read"],
                           resource=PUBLIC_URL, expires_at=int(time.time()) + 3600)


# The server, with auth switched on: every /mcp request needs a valid token.
server = MCPServer(
    "shop",
    version="1.4.0",  # SEMVER: major = breaking change, minor = new tools, patch = fix
    token_verifier=DemoTokenVerifier(),
    auth=AuthSettings(
        issuer_url="https://auth.example.com",  # the authorization server
        resource_server_url=PUBLIC_URL,  # this server's identity, the token audience
        validate_token_resource=True,  # refuse tokens issued for another server
        required_scopes=["orders:read"],  # a token without this scope is refused
    ),
    log_level="WARNING",
)

# Monitoring and rate-limit state, plus the carrier's cached answers and simulated delays.
usage: collections.Counter[str] = collections.Counter()  # MONITORING: calls per tool
recent: dict[str, collections.deque[float]] = collections.defaultdict(collections.deque)
RATE_LIMIT, WINDOW = 3, 60.0  # calls per client per window, in seconds
ETA_CACHE = {"A-1001": "2026-10-14", "A-1002": "2026-10-09"}  # last known answers
CARRIER_DELAY = {"A-1001": 0.05, "A-1002": 5.0}  # the carrier hangs on A-1002


# Runs at the start of every tool call: usage counting plus the rate limit.
def admit(tool: str) -> None:
    """Count the call, then enforce a per-client rate limit (sliding window).
    With several replicas, keep these counters in a shared store, or limit at the
    gateway, since each process sees only its own traffic."""
    # Step 5: identify the caller from its verified token, and count the call.
    token = get_access_token()  # set by the auth middleware for this request
    client_id = token.client_id if token else "anonymous"
    usage[f"{client_id}/{tool}"] += 1
    # Forget calls older than the window, then check what is left.
    now, calls = time.monotonic(), recent[client_id]
    while calls and now - calls[0] > WINDOW:
        calls.popleft()
    if len(calls) >= RATE_LIMIT:  # the fourth call in a minute is refused
        raise ToolError(f"rate limit: {RATE_LIMIT} calls per {WINDOW:.0f}s, try later")
    calls.append(now)


# A stand-in for the carrier's API: fast for A-1001, hangs for A-1002.
async def carrier_eta(order_id: str) -> str:
    await anyio.sleep(CARRIER_DELAY.get(order_id, 0.05))  # stands in for HTTP
    return "2026-10-13"


# The tool: admit the call, ask the carrier with a timeout, fall back to the cache.
@server.tool()
async def get_shipping_eta(order_id: str) -> dict[str, str | bool]:
    """Get the carrier's delivery estimate for an order, e.g. A-1001."""
    admit("get_shipping_eta")  # Step 5: count it, refuse it if over the limit
    try:
        # Step 6, HARD TIMEOUT: a slow dependency must not hold the request open.
        with anyio.fail_after(0.5):
            eta = await carrier_eta(order_id)
        ETA_CACHE[order_id] = eta  # remember the fresh answer for next time
        return {"order_id": order_id, "eta": eta, "stale": False}  # Step 7: fresh
    except TimeoutError:
        # Step 7, GRACEFUL DEGRADATION: answer from the cache and say so, rather than fail.
        if order_id in ETA_CACHE:
            return {"order_id": order_id, "eta": ETA_CACHE[order_id], "stale": True}
        raise ToolError("the carrier did not answer in time; try again later")


# A plain HTTP route next to /mcp, outside the MCP protocol and outside auth.
@server.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    # Step 1, HEALTH: public (no token) and cheap, for load balancers and uptime checks.
    return JSONResponse({"status": "ok", "version": server.version})


# A plain HTTP probe, like a load balancer's health check or an unauthenticated caller.
def http_get(url: str) -> tuple[int, str]:
    """A plain GET with no token. Returns the status and body (or WWW-Authenticate)."""
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as e:  # a 401 says where to get a token
        return e.code, e.headers.get("WWW-Authenticate", "")


# Start the server on a free port, probe it, call it with a token, then stop it.
async def main() -> None:
    sock = socket.create_server(("127.0.0.1", 0))  # port 0: any free port
    base = f"http://127.0.0.1:{sock.getsockname()[1]}"
    # Serve the streamable-HTTP app (with /mcp and /health) in the background.
    config = uvicorn.Config(server.streamable_http_app(), log_level="warning")
    web = uvicorn.Server(config)
    task = asyncio.create_task(web.serve(sockets=[sock]))
    while not web.started:  # wait until it accepts connections
        await asyncio.sleep(0.05)
    try:
        # Steps 1-2: GETs without a token. urllib blocks, so it runs in a thread.
        for path in ("/health", "/mcp"):  # /health is public, /mcp needs a token
            status, text = await asyncio.to_thread(http_get, base + path)
            print(f"GET {path:<8} no token -> {status} {text}")

        # Step 3: every request from this HTTP client carries the bearer token.
        headers = {"Authorization": f"Bearer {DEMO_TOKEN}"}
        # The MCP client sends its requests through that HTTP client.
        async with httpx2.AsyncClient(headers=headers) as http, Client(
                streamable_http_client(base + "/mcp", http_client=http)) as client:
            version = client.server_info.version if client.server_info else "0"
            # Step 4, VERSIONING: refuse a server whose major version this client predates.
            if version.split(".")[0] != "1":
                raise RuntimeError(f"client supports shop 1.x, server is {version}")
            print(f"with token          -> connected to shop {version}")
            # Steps 5-7 per call: fresh, cached after a timeout, fresh, then rate-limited.
            for order_id in ("A-1001", "A-1002", "A-1001", "A-1001"):
                result = await client.call_tool(  # the client's own hard timeout
                    "get_shipping_eta", {"order_id": order_id}, read_timeout_seconds=5)
                shown = result.structured_content or result.content[0].text  # or the error
                print(f"get_shipping_eta({order_id}) -> {shown}")
    finally:
        # Stop the server whatever happened, then show the usage counter.
        web.should_exit = True
        await task
    print("usage:", dict(usage))


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())

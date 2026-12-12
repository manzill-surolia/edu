"""2C.01 · STDIO Transport — Local Servers and Process Communication

Problem: A host needs an MCP server for one user on one machine. Running it as a
network service would mean picking a port, setting up the network and keeping a
separate process alive, and the two sides still need a channel that carries
nothing but protocol messages.

Solution: Use the stdio transport. One file here is both an MCP server and its
client. The client starts the server as a child process, and the two exchange
JSON-RPC messages over the child's stdin and stdout: no ports, no network setup,
one user on one machine. Logs go to stderr so they never mix with the protocol.
When the client closes stdin, the session ends and the child exits.

Flow:
  Client: spawn this file as a child -> handshake on its pipes -> list and call tools -> close stdin
  Server: read requests from stdin -> reply on stdout, log to stderr -> exit on EOF

Run: pip install mcp, then python 2C.01.py (it spawns itself as the server;
`python 2C.01.py serve` runs the server alone on stdio, as a host would start it).
"""

# Standard library: asyncio runs the client, logging writes the server's logs,
# os gives process ids, and sys gives stderr, argv and the Python executable.
import asyncio
import logging
import os
import sys  # sys.executable starts the child on this same Python

# The MCP SDK: the client, the settings for spawning a stdio server, and the server.
from mcp import Client, StdioServerParameters  # how to start the child process
from mcp.server import MCPServer

# The server's data: two sample orders.
ORDERS = {
    "A-1001": {"sku": "SKU-7", "qty": 2, "status": "backordered"},  # order id -> order
    "A-1002": {"sku": "SKU-3", "qty": 1, "status": "shipped"},
}

# The server, and a logger for it (configured in serve() to write to stderr).
server = MCPServer("shop-stdio", version="1.0.0")
log = logging.getLogger("shop")


# A normal lookup tool. Its log line goes to stderr, never stdout.
@server.tool()
def get_order(order_id: str) -> dict[str, str | int]:
    """Look up an order by id, e.g. A-1001. Returns the SKU, quantity and status."""
    log.info("get_order(%s)", order_id)
    return ORDERS.get(order_id, {"error": f"no order {order_id}"})  # a dict: structured


# Shows the server is a separate process: its pid differs from the client's.
@server.tool()
def server_pid() -> int:
    """Report the server's process id, to show it runs apart from the client."""
    return os.getpid()


# The child's side: serve on stdin/stdout until the client hangs up.
def serve() -> None:
    # STDOUT IS THE PROTOCOL: every line the server writes to stdout must be a
    # JSON-RPC message, so a stray print() would corrupt the stream. Logs go to
    # stderr, which the client passes through to your terminal. (force=True replaces
    # the handler MCPServer installed, so the log lines carry this process's id.)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, force=True,
                        format=f"    [server pid {os.getpid()}] %(message)s")
    log.info("started, reading requests from stdin")
    # Steps 5-6: read each request from stdin, answer on stdout, log to stderr.
    server.run("stdio")  # returns when stdin closes: the client has hung up
    log.info("stdin closed, exiting")  # Step 7: EOF on stdin, so the child exits


# The parent's side: start the server, use it, then hang up.
async def main() -> None:
    # Step 1, SPAWN: the client launches the server itself, here this same file in
    # serve mode. sys.executable runs the child on the same Python (and venv) as the
    # parent. The SDK passes the child only a short list of safe environment
    # variables; add any the server needs with StdioServerParameters(env=...).
    params = StdioServerParameters(command=sys.executable, args=[__file__, "serve"])
    # Step 2: entering the block starts the child and runs the handshake over its pipes.
    async with Client(params) as client:
        info = client.server_info  # learned during the handshake
        print(f"client pid {os.getpid()} connected to {info.name if info else '?'}"
              f" (protocol {client.protocol_version})")
        # Step 3: list the tools, then call each one over the same pipes.
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])
        pid = await client.call_tool("server_pid", {})
        print("server pid:", pid.content[0].text)  # a different pid from the client's
        order = await client.call_tool("get_order", {"order_id": "A-1001"})
        print("get_order:", order.structured_content)  # the dict the tool returned
    # Step 4: leaving the block closes the child's stdin. The child reads EOF and
    # exits; the SDK waits briefly, then kills it if it is still running.
    print("client closed the connection")


# One file, two roles: "serve" makes this process the server, anything else the client.
if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        serve()  # started by the client (or a host) as a child process
    else:
        asyncio.run(main())

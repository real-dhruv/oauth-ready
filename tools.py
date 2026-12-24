"""The investigating agent's own tools, served over MCP stdio. Read-only by design."""
import json

from mcp.server.fastmcp import FastMCP

import web

mcp = FastMCP("oauth")


@mcp.tool()
def read_page(url: str, find: str = "") -> str:
    """Read a public web page as raw text. Pass find="phrase" to get only the passages around that phrase.
    Quote from this output word for word: a checker re-fetches the page and rejects quotes that are not there."""
    try:
        return web.read_page(url, find)
    except Exception as e:
        return f"Could not read page: {e}"


@mcp.tool()
def probe_oauth(authorize_url: str = "", mcp_url: str = "") -> str:
    """Test an OAuth authorize endpoint with an invalid client ID and read the server's published OAuth metadata
    (PKCE, dynamic client registration). Also pass the provider's official remote MCP server URL if it has one."""
    return json.dumps(web.probe_oauth(authorize_url, mcp_url))


if __name__ == "__main__":
    mcp.run()

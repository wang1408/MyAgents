"""LangChain MCP client used by agent workflows.

Agents receive tools from the standard Streamable HTTP endpoint instead of
importing tool implementations or business repositories.
"""

from __future__ import annotations

from app.core.config import Settings


class AgentMcpClient:
    def __init__(self, settings: Settings) -> None:
        self.url = settings.mcp_server_url.rstrip("/")

    async def get_tools(self):
        from langchain_mcp_adapters.client import MultiServerMCPClient

        client = MultiServerMCPClient(
            {
                "mediguide": {
                    "transport": "streamable_http",
                    "url": self.url,
                }
            }
        )
        return await client.get_tools()

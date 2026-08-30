"""Traditional-business adapter for the MCP route-planning contract."""

from app.mcp_server.tools.amap import AmapRouteInput, AmapRouteOutput, AmapRouteTool


class MapToolClient:
    """Keeps REST services dependent on a tool contract, never AMap HTTP."""

    def __init__(self, tool: AmapRouteTool) -> None:
        self._tool = tool

    def plan_route(self, **payload: object) -> AmapRouteOutput:
        return self._tool.invoke(AmapRouteInput.model_validate(payload))

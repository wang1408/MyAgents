"""MCP Streamable-HTTP server factory.

It is mounted at ``/mcp`` by the FastAPI application when the MCP dependency
is installed.  All exposed functions validate Pydantic tool inputs first.
"""

from app.mcp_server.tools.amap import AmapRouteInput, AmapRouteTool
from app.mcp_server.tools.hospital import (
    HospitalDepartmentsInput,
    HospitalKnowledgeInput,
    HospitalMcpTools,
)


def build_mcp_server(amap_tool: AmapRouteTool, hospital_tools: HospitalMcpTools | None = None):
    # ``FastMCP`` is the stable high-level interface shared by the MCP 1.x
    # release selected by langchain-mcp-adapters.
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("mediguide-tools")

    @server.tool(name=amap_tool.name)
    def amap_plan_route(
        origin_latitude: float, origin_longitude: float,
        destination_latitude: float, destination_longitude: float,
        destination_name: str, mode: str = "driving",
    ) -> dict:
        payload = AmapRouteInput(
            origin_latitude=origin_latitude, origin_longitude=origin_longitude,
            destination_latitude=destination_latitude, destination_longitude=destination_longitude,
            destination_name=destination_name, mode=mode,
        )
        return amap_tool.invoke(payload).model_dump(mode="json")

    if hospital_tools is not None:
        @server.tool(name="list_hospital_departments")
        def list_hospital_departments(hospital_id: int) -> dict:
            return hospital_tools.list_departments(
                HospitalDepartmentsInput(hospital_id=hospital_id)
            ).model_dump(mode="json")

        @server.tool(name="query_hospital_knowledge")
        def query_hospital_knowledge(hospital_id: int, question: str) -> dict:
            return hospital_tools.query_knowledge(
                HospitalKnowledgeInput(hospital_id=hospital_id, question=question)
            ).model_dump(mode="json")

    return server


def build_mcp_asgi_app(amap_tool: AmapRouteTool, hospital_tools: HospitalMcpTools | None = None):
    """Return the SDK-owned Streamable HTTP ASGI application."""
    return build_mcp_server(amap_tool, hospital_tools).streamable_http_app()

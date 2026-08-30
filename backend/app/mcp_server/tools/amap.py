"""AMap MCP tool contract and in-process client facade."""

from pydantic import BaseModel, ConfigDict, Field

from app.mcp_server.providers.amap import AmapRouteProvider, RouteMode
from app.core.config import Settings


class AmapRouteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin_latitude: float = Field(ge=-90, le=90)
    origin_longitude: float = Field(ge=-180, le=180)
    destination_latitude: float = Field(ge=-90, le=90)
    destination_longitude: float = Field(ge=-180, le=180)
    destination_name: str = Field(min_length=1, max_length=200)
    mode: RouteMode = "driving"


class AmapRouteOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    distance_meters: int | None
    duration_seconds: int | None
    navigation_url: str
    status: str


class AmapRouteTool:
    """Tool implementation shared by MCP transport and REST-facing facade."""

    name = "amap_plan_route"

    def __init__(self, provider: AmapRouteProvider) -> None:
        self.provider = provider

    def invoke(self, payload: AmapRouteInput) -> AmapRouteOutput:
        route = self.provider.plan_route(**payload.model_dump())
        return AmapRouteOutput(
            distance_meters=route.distance_meters,
            duration_seconds=route.duration_seconds,
            navigation_url=route.navigation_url,
            status=route.status,
        )


def create_amap_tool(settings: Settings) -> AmapRouteTool:
    """MCP-bound factory; keeps provider construction out of business code."""
    return AmapRouteTool(AmapRouteProvider(settings))

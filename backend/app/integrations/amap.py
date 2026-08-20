from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlencode

import httpx

from app.core.config import Settings


RouteMode = Literal["driving", "walking", "transit"]


@dataclass(frozen=True)
class RouteResult:
    distance_meters: int | None
    duration_seconds: int | None
    navigation_url: str
    status: Literal["available", "navigation_only"]


class AmapAdapter:
    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.amap_api_key
        self.base_url = settings.amap_api_base_url.rstrip("/")
        self.timeout = settings.amap_request_timeout_seconds

    def plan_route(
        self,
        *,
        origin_latitude: float,
        origin_longitude: float,
        destination_latitude: float,
        destination_longitude: float,
        destination_name: str,
        mode: RouteMode,
    ) -> RouteResult:
        navigation_url = self._navigation_url(
            origin_latitude=origin_latitude,
            origin_longitude=origin_longitude,
            destination_latitude=destination_latitude,
            destination_longitude=destination_longitude,
            destination_name=destination_name,
            mode=mode,
        )
        if not self.api_key:
            return RouteResult(None, None, navigation_url, "navigation_only")

        try:
            distance, duration = self._request_route(
                origin_latitude=origin_latitude,
                origin_longitude=origin_longitude,
                destination_latitude=destination_latitude,
                destination_longitude=destination_longitude,
                mode=mode,
            )
        except (httpx.HTTPError, KeyError, TypeError, ValueError, IndexError):
            return RouteResult(None, None, navigation_url, "navigation_only")
        return RouteResult(distance, duration, navigation_url, "available")

    def _request_route(
        self,
        *,
        origin_latitude: float,
        origin_longitude: float,
        destination_latitude: float,
        destination_longitude: float,
        mode: RouteMode,
    ) -> tuple[int, int]:
        endpoint = {
            "driving": "/v3/direction/driving",
            "walking": "/v3/direction/walking",
            "transit": "/v3/direction/transit/integrated",
        }[mode]
        params = {
            "key": self.api_key,
            "origin": f"{origin_longitude},{origin_latitude}",
            "destination": f"{destination_longitude},{destination_latitude}",
        }
        if mode == "transit":
            params["city"] = "全国"
        response = httpx.get(
            f"{self.base_url}{endpoint}", params=params, timeout=self.timeout
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "1":
            raise ValueError("Amap route service rejected the request")
        if mode == "transit":
            route = payload["route"]["transits"][0]
        else:
            route = payload["route"]["paths"][0]
        distance = int(float(route["distance"]))
        duration = int(float(route["duration"]))
        if distance < 0 or duration < 0:
            raise ValueError("Amap returned negative route metrics")
        return distance, duration

    @staticmethod
    def _navigation_url(
        *,
        origin_latitude: float,
        origin_longitude: float,
        destination_latitude: float,
        destination_longitude: float,
        destination_name: str,
        mode: RouteMode,
    ) -> str:
        amap_mode = {"driving": "car", "walking": "walk", "transit": "bus"}[mode]
        query = urlencode(
            {
                "from": f"{origin_longitude},{origin_latitude},当前位置",
                "to": (
                    f"{destination_longitude},{destination_latitude},"
                    f"{destination_name}"
                ),
                "mode": amap_mode,
                "src": "mediguide",
                "callnative": "0",
            }
        )
        return f"https://uri.amap.com/navigation?{query}"

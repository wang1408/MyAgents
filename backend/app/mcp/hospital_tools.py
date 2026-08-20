from hashlib import sha256
from time import perf_counter
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from app.repositories.hospital_repository import HospitalRepository
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.hospital import HospitalDepartmentList
from app.schemas.knowledge import (
    DepartmentRecommendationResponse,
    KnowledgeQueryResponse,
    ListDepartmentsToolInput,
    MatchDepartmentToolInput,
    SearchKnowledgeToolInput,
    ToolContext,
    ToolExecutionResult,
)
from app.services.hospital_service import HospitalService
from app.services.knowledge_service import HospitalKnowledgeService


class ToolExecutionError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class HospitalToolRegistry:
    WHITELIST = frozenset(
        {
            "list_hospital_departments",
            "search_hospital_knowledge",
            "match_hospital_department",
        }
    )

    def __init__(
        self,
        hospital_service: HospitalService,
        knowledge_service: HospitalKnowledgeService,
        hospital_repository: HospitalRepository,
        knowledge_repository: KnowledgeRepository,
    ) -> None:
        self.hospital_service = hospital_service
        self.knowledge_service = knowledge_service
        self.hospitals = hospital_repository
        self.knowledge = knowledge_repository

    def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        context: ToolContext,
    ) -> ToolExecutionResult:
        started_at = perf_counter()
        request_data = self._safe_request_data(arguments)
        try:
            if tool_name not in self.WHITELIST:
                raise ToolExecutionError("TOOL_NOT_ALLOWED", "工具不在白名单中")
            if "hospital_id" in arguments or "consultation_id" in arguments:
                raise ToolExecutionError(
                    "TOOL_CONTEXT_INJECTION",
                    "医院和会话标识只能由可信工作流上下文提供",
                )
            if self.hospitals.get_active(context.hospital_id) is None:
                raise ToolExecutionError("HOSPITAL_NOT_FOUND", "医院不存在或未启用")

            if tool_name == "list_hospital_departments":
                ListDepartmentsToolInput.model_validate(arguments)
                payload = self.hospital_service.departments(
                    context.hospital_id
                ).model_dump(mode="json")
                payload = self._validate_output(HospitalDepartmentList, payload)
                if payload["hospital_id"] != context.hospital_id:
                    raise ToolExecutionError("TOOL_OWNERSHIP_FAILED", "科室归属校验失败")
                department_ids = {item["id"] for item in payload["items"]}
                if (
                    payload["total"] != len(payload["items"])
                    or not self.knowledge.active_departments_owned(
                        context.hospital_id, department_ids
                    )
                ):
                    raise ToolExecutionError("TOOL_OWNERSHIP_FAILED", "科室归属校验失败")
            elif tool_name == "search_hospital_knowledge":
                validated = SearchKnowledgeToolInput.model_validate(arguments)
                payload = self.knowledge_service.query_knowledge(
                    context.hospital_id, validated.query
                ).model_dump(mode="json")
                payload = self._validate_output(KnowledgeQueryResponse, payload)
                if payload["hospital_id"] != context.hospital_id:
                    raise ToolExecutionError("TOOL_OWNERSHIP_FAILED", "知识归属校验失败")
                citations = payload["citations"]
                if (
                    payload["grounded"]
                    and not self.knowledge.citations_are_eligible(
                        context.hospital_id, citations
                    )
                ) or (not payload["grounded"] and citations):
                    raise ToolExecutionError("TOOL_OWNERSHIP_FAILED", "知识归属校验失败")
            else:
                MatchDepartmentToolInput.model_validate(arguments)
                if context.consultation_id is None:
                    raise ToolExecutionError(
                        "TOOL_CONTEXT_REQUIRED", "缺少可信会话上下文"
                    )
                consultation = self.knowledge_service.consultations.get_owned(
                    context.consultation_id, context.user_id
                )
                if (
                    consultation is None
                    or consultation.selected_hospital_id != context.hospital_id
                ):
                    raise ToolExecutionError(
                        "TOOL_OWNERSHIP_FAILED", "会话所选医院与工具上下文不一致"
                    )
                payload = self.knowledge_service.recommend_department(
                    context.consultation_id, context.user_id
                ).model_dump(mode="json")
                payload = self._validate_output(
                    DepartmentRecommendationResponse, payload
                )
                if payload["hospital"]["id"] != context.hospital_id:
                    raise ToolExecutionError("TOOL_OWNERSHIP_FAILED", "推荐归属校验失败")
                department = payload["department"]
                department_ids = {
                    item["id"] for item in payload["alternatives"]
                }
                if department:
                    department_ids.add(department["id"])
                if not self.knowledge.active_departments_owned(
                    context.hospital_id, department_ids
                ):
                    raise ToolExecutionError("TOOL_OWNERSHIP_FAILED", "推荐归属校验失败")
                if department:
                    if not self.knowledge.citations_are_eligible(
                        context.hospital_id,
                        payload["citations"],
                        department_id=department["id"],
                    ):
                        raise ToolExecutionError(
                            "TOOL_OWNERSHIP_FAILED", "推荐引用归属校验失败"
                        )
                elif payload["citations"] or payload["confidence"] != 0:
                    raise ToolExecutionError("TOOL_OUTPUT_INVALID", "无科室推荐结果不完整")

            result = ToolExecutionResult(
                tool_name=tool_name,
                hospital_id=context.hospital_id,
                data=payload,
            )
            self.knowledge.add_tool_audit(
                user_id=context.user_id,
                consultation_id=context.consultation_id,
                hospital_id=context.hospital_id,
                tool_name=tool_name,
                request_data=request_data,
                response_data=self._safe_response_data(result),
                status="success",
                duration_ms=self._duration_ms(started_at),
            )
            self.knowledge.commit()
            return result
        except (ValidationError, ToolExecutionError, HTTPException) as exc:
            code = (
                exc.code
                if isinstance(exc, ToolExecutionError)
                else (
                    str(exc.detail.get("code", "TOOL_EXECUTION_FAILED"))
                    if isinstance(exc, HTTPException) and isinstance(exc.detail, dict)
                    else "TOOL_INPUT_INVALID"
                )
            )
            self.knowledge.add_tool_audit(
                user_id=context.user_id,
                consultation_id=context.consultation_id,
                hospital_id=context.hospital_id,
                tool_name=tool_name,
                request_data=request_data,
                response_data=None,
                status="rejected",
                error_code=code,
                duration_ms=self._duration_ms(started_at),
            )
            self.knowledge.commit()
            raise ToolExecutionError(code, str(exc)) from exc
        except Exception as exc:
            self.knowledge.rollback()
            self.knowledge.add_tool_audit(
                user_id=context.user_id,
                consultation_id=context.consultation_id,
                hospital_id=context.hospital_id,
                tool_name=tool_name,
                request_data=request_data,
                response_data=None,
                status="failed",
                error_code="TOOL_EXECUTION_FAILED",
                duration_ms=self._duration_ms(started_at),
            )
            self.knowledge.commit()
            raise ToolExecutionError(
                "TOOL_EXECUTION_FAILED", "医院工具执行失败，请稍后重试"
            ) from exc

    @staticmethod
    def _duration_ms(started_at: float) -> int:
        return max(0, int((perf_counter() - started_at) * 1000))

    @staticmethod
    def _validate_output(schema: type, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return schema.model_validate(payload).model_dump(mode="json")
        except (ValidationError, TypeError, AttributeError) as exc:
            raise ToolExecutionError(
                "TOOL_OUTPUT_INVALID", "工具输出不符合契约"
            ) from exc

    @staticmethod
    def _safe_request_data(arguments: dict[str, Any]) -> dict[str, Any]:
        """Keep audit value without persisting symptom/question plaintext or secrets."""
        safe: dict[str, Any] = {"argument_keys": sorted(arguments)}
        query = arguments.get("query")
        if isinstance(query, str):
            safe["query_length"] = len(query)
            safe["query_sha256"] = sha256(query.encode("utf-8")).hexdigest()
        return safe

    @staticmethod
    def _safe_response_data(result: ToolExecutionResult) -> dict[str, Any]:
        data = result.data
        safe: dict[str, Any] = {"hospital_id": result.hospital_id}
        if "grounded" in data:
            safe["grounded"] = bool(data["grounded"])
            safe["citation_count"] = len(data.get("citations") or [])
        elif "items" in data:
            safe["item_count"] = len(data.get("items") or [])
        elif "department" in data:
            department = data.get("department")
            safe["department_id"] = department.get("id") if department else None
            safe["citation_count"] = len(data.get("citations") or [])
        return safe

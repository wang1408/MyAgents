import json
import re
from datetime import UTC, datetime

from app.core.errors import api_error
from app.business.models.hospital import HospitalDepartment
from app.business.services.department_display import (
    UNVERIFIED_LOCATION,
    UNVERIFIED_OPENING_HOURS,
    display_department_value,
)
from app.business.models.report import ReportInterpretation, ReportStatus
from app.agent.report_interpretation.agent import ReportAgent
from app.agent.report_interpretation.extraction import InvalidReportFile, ReportExtractionPipeline, abnormal_flag, parse_indicators, parse_numeric_value, qualified_abnormal_flag
from app.agent.report_interpretation.providers import ProviderUnavailable
from app.agent.rag.engine import HospitalRagEngine, RagEvidence
from app.business.repositories.hospital import HospitalRepository
from app.business.repositories.knowledge import KnowledgeRepository
from app.business.repositories.report import ReportRepository
from app.business.schemas.report import (
    AbnormalFinding,
    Citation,
    CriticalFinding,
    DepartmentBrief,
    FollowupDepartmentResponse,
    HospitalBrief,
    IndicatorView,
    ReportCreated,
    ReportEvidence,
    ReportExtractionResponse,
    ReportExtractionUpdate,
    ReportHospitalSelectionResponse,
    ReportResultResponse,
)
from app.business.services.knowledge_service import HospitalKnowledgeService

DISCLAIMER = "该解读用于帮助理解报告文字，不构成诊断、处方或用药建议。"
FOLLOWUP_DISCLAIMER = "该结果用于辅助选择复诊科室，不构成疾病诊断。"
NO_FOLLOWUP = "当前医院知识库中没有足够证据确定复诊科室，建议联系当前医院导诊台。"
CRITICAL_MARKERS = ("危急值", "危急", "立即处理")


class ReportService:
    def __init__(self, reports: ReportRepository, hospitals: HospitalRepository, knowledge: KnowledgeRepository, rag: HospitalRagEngine, extraction: ReportExtractionPipeline, agent_provider=None) -> None:
        self.reports = reports
        self.hospitals = hospitals
        self.knowledge = knowledge
        self.rag = rag
        self.extraction = extraction
        self.agent_provider = agent_provider

    def create(self, user_id: int, file_name: str, media_type: str, content: bytes) -> ReportCreated:
        try:
            storage_key, extracted = self.extraction.process(file_name, media_type, content)
        except InvalidReportFile as exc:
            raise api_error(422, "REPORT_FILE_INVALID", str(exc)) from exc
        except ProviderUnavailable as exc:
            raise api_error(503, "REPORT_EXTRACTION_UNAVAILABLE", "报告文字提取服务暂不可用，请稍后重试或上传文本版报告") from exc
        indicators = parse_indicators(extracted.raw_text, extracted.confidence)
        requires_confirmation = extracted.confidence < 0.8 or any(item["extraction_confidence"] < 0.8 for item in indicators) or (extracted.report_type == "laboratory" and not indicators)
        report = ReportInterpretation(
            user_id=user_id,
            status=ReportStatus.EXTRACTION_REVIEW,
            report_type=extracted.report_type,
            file_name=file_name,
            storage_key=storage_key,
            media_type=media_type,
            extraction_confidence=extracted.confidence,
            requires_manual_confirmation=requires_confirmation,
            critical_findings=[], abnormal_findings=[], evidence=[],
        )
        self.reports.session.add(report)
        self.reports.session.flush()
        self.reports.add_revision(report, extracted.raw_text, extracted.confidence, False, indicators)
        self.reports.commit()
        return ReportCreated(id=report.id, status=report.status.value, report_type=report.report_type, file_name=report.file_name, extraction_confidence=report.extraction_confidence, requires_manual_confirmation=report.requires_manual_confirmation, created_at=report.created_at)

    def extraction_result(self, report_id: int, user_id: int) -> ReportExtractionResponse:
        report = self._owned(report_id, user_id)
        revision = self.reports.current_revision(report)
        return self._extraction_response(report, revision)

    def update_extraction(self, report_id: int, user_id: int, payload: ReportExtractionUpdate) -> ReportExtractionResponse:
        report = self._owned(report_id, user_id)
        if report.status not in {ReportStatus.EXTRACTION_REVIEW, ReportStatus.EXTRACTION_CONFIRMED}:
            raise self._state_conflict()
        indicators: list[dict] = []
        for item in payload.indicators:
            corrected = item.model_dump()
            if corrected["source_text"] not in payload.raw_text and not corrected.pop("user_corrected_source"):
                raise api_error(422, "REPORT_SOURCE_INVALID", "指标来源必须来自报告文本或明确标记为用户修正")
            user_corrected = item.user_corrected_source or corrected["source_text"] not in payload.raw_text
            numeric, qualifier = parse_numeric_value(item.value)
            corrected.update(
                numeric_value=numeric,
                abnormal_flag=qualified_abnormal_flag(numeric, qualifier, item.unit, item.reference_low, item.reference_high),
                extraction_confidence=1.0,
                user_corrected_source=user_corrected,
            )
            indicators.append(corrected)
        revision = self.reports.add_revision(report, payload.raw_text, 1.0, payload.confirmed, indicators)
        report.status = ReportStatus.EXTRACTION_CONFIRMED if payload.confirmed else ReportStatus.EXTRACTION_REVIEW
        report.extraction_confidence = 1.0
        report.requires_manual_confirmation = not payload.confirmed
        report.interpretation = None
        report.critical_findings = []
        report.abnormal_findings = []
        report.evidence = []
        report.selected_hospital_id = None
        report.followup_department_id = None
        self.reports.clear_recommendations(report.id)
        self.reports.commit()
        return self._extraction_response(report, revision)

    def result(self, report_id: int, user_id: int) -> ReportResultResponse:
        report = self._owned(report_id, user_id)
        if report.status == ReportStatus.EXTRACTION_REVIEW:
            raise self._state_conflict()
        revision = self.reports.current_revision(report)
        if report.status == ReportStatus.EXTRACTION_CONFIRMED:
            abnormal, critical, evidence = self._findings(revision)
            fallback = self._safe_template(revision.indicators)
            report.interpretation = ReportAgent(self.agent_provider, self.reports).explain(report.id, user_id, evidence, fallback)
            report.abnormal_findings = abnormal
            report.critical_findings = critical
            report.evidence = evidence
            report.status = ReportStatus.INTERPRETED
            report.updated_at = datetime.now(UTC)
            self.reports.commit()
        department = self.hospitals.get_active_department(report.selected_hospital_id, report.followup_department_id) if report.selected_hospital_id and report.followup_department_id else None
        return ReportResultResponse(
            report_id=report.id, status=report.status.value, report_type=report.report_type,
            critical_findings=[CriticalFinding.model_validate(x) for x in report.critical_findings],
            abnormal_findings=[AbnormalFinding.model_validate(x) for x in report.abnormal_findings],
            interpretation=report.interpretation or self._safe_template(revision.indicators),
            evidence=[ReportEvidence.model_validate(x) for x in report.evidence],
            selected_hospital_id=report.selected_hospital_id,
            followup_department=self._department(department), disclaimer=DISCLAIMER,
        )

    def select_hospital(self, report_id: int, user_id: int, hospital_id: int) -> ReportHospitalSelectionResponse:
        report = self._owned(report_id, user_id)
        if report.status not in {ReportStatus.INTERPRETED, ReportStatus.HOSPITAL_SELECTED, ReportStatus.DEPARTMENT_RECOMMENDED}:
            raise self._state_conflict()
        hospital = self.hospitals.get_active(hospital_id)
        if hospital is None:
            raise api_error(404, "HOSPITAL_NOT_FOUND", "医院不存在或未启用")
        self.reports.clear_recommendations(report.id)
        report.selected_hospital_id = hospital.id
        report.followup_department_id = None
        report.status = ReportStatus.HOSPITAL_SELECTED
        self.reports.commit()
        return ReportHospitalSelectionResponse(report_id=report.id, status=report.status.value, selected_hospital_id=hospital.id, followup_department_id=None)

    def followup_department(self, report_id: int, user_id: int) -> FollowupDepartmentResponse:
        report = self._owned(report_id, user_id)
        if report.status not in {ReportStatus.HOSPITAL_SELECTED, ReportStatus.DEPARTMENT_RECOMMENDED} or report.selected_hospital_id is None:
            raise self._state_conflict()
        hospital = self.hospitals.get_active(report.selected_hospital_id)
        if hospital is None:
            raise api_error(404, "HOSPITAL_NOT_FOUND", "医院不存在或未启用")
        revision = self.reports.current_revision(report)
        query_payload = {
            "report_type": report.report_type,
            "abnormal_findings": [{"name": i.name, "value": i.value, "unit": i.unit, "source_text": i.source_text} for i in revision.indicators if i.abnormal_flag.value in {"low", "high"}],
        }
        query = json.dumps(query_payload, ensure_ascii=False)
        qualified = [item for item in self.hospitals.list_active_departments(hospital.id) if HospitalKnowledgeService._is_qualified(item, {})]
        evidence = self.rag.retrieve(query, hospital_id=hospital.id, eligible_chunks=self.knowledge.eligible_chunks(hospital.id, document_types={"department_scope"}), limit=10)
        qualified_ids = {item.id for item in qualified}
        grouped: dict[int, list[RagEvidence]] = {}
        for item in evidence:
            if item.chunk.department_id in qualified_ids:
                grouped.setdefault(item.chunk.department_id, []).append(item)
        if not grouped:
            return self._structured_followup(report, hospital, qualified, revision.indicators)
        department_id, items = max(grouped.items(), key=lambda pair: max(x.score for x in pair[1]))
        confidence = round(min(.99, max(x.score for x in items)), 2)
        if confidence < .2:
            return self._no_followup(report, hospital.id, hospital.name)
        department = next(item for item in qualified if item.id == department_id)
        citations = [self._citation(item) for item in items[:3]]
        if not citations or not self.knowledge.citations_are_eligible(hospital.id, [x.model_dump() for x in citations], department_id=department.id):
            return self._no_followup(report, hospital.id, hospital.name)
        reason = f"该院资料显示，{department.name}的接诊范围与已确认报告证据相符。"
        self.reports.add_recommendation(report.id, hospital.id, department.id, confidence, reason, [x.model_dump() for x in citations])
        report.followup_department_id = department.id
        report.status = ReportStatus.DEPARTMENT_RECOMMENDED
        self.reports.commit()
        return FollowupDepartmentResponse(report_id=report.id, hospital=HospitalBrief(id=hospital.id, name=hospital.name), followup_department=self._department(department), confidence=confidence, reason=reason, alternatives=[], citations=citations, disclaimer=FOLLOWUP_DISCLAIMER)

    def _no_followup(self, report: ReportInterpretation, hospital_id: int, hospital_name: str) -> FollowupDepartmentResponse:
        self.reports.add_recommendation(report.id, hospital_id, None, 0, NO_FOLLOWUP, [])
        report.followup_department_id = None
        report.status = ReportStatus.HOSPITAL_SELECTED
        self.reports.commit()
        return FollowupDepartmentResponse(report_id=report.id, hospital=HospitalBrief(id=hospital_id, name=hospital_name), followup_department=None, confidence=0, reason=NO_FOLLOWUP, alternatives=[], citations=[], disclaimer=FOLLOWUP_DISCLAIMER)

    def _structured_followup(self, report, hospital, qualified, indicators) -> FollowupDepartmentResponse:
        """Use verified directory metadata when a new department lacks RAG chunks."""
        if not qualified:
            return self._no_followup(report, hospital.id, hospital.name)
        text = " ".join(f"{item.name} {item.source_text}" for item in indicators if item.abnormal_flag.value in {"low", "high"})
        domain_terms = {"respiratory": ("白细胞", "中性粒", "C反应蛋白", "CRP", "咳", "呼吸"), "hematology": ("血红蛋白", "血小板", "白细胞", "血液"), "cardiovascular": ("肌钙蛋白", "心", "BNP"), "gastroenterology": ("肝", "胆", "胃", "腹", "淀粉酶")}
        department = max(qualified, key=lambda item: sum(term in text for term in domain_terms.get(item.standard_domain.code, ())))
        score = sum(term in text for term in domain_terms.get(department.standard_domain.code, ()))
        if not score:
            return self._no_followup(report, hospital.id, hospital.name)
        confidence = 0.55
        reason = f"依据已确认的异常指标与该院已核验科室目录，{department.name}是可优先咨询的候选科室；请由医生结合症状和完整报告判断。"
        self.reports.add_recommendation(report.id, hospital.id, department.id, confidence, reason, [])
        report.followup_department_id = department.id
        report.status = ReportStatus.DEPARTMENT_RECOMMENDED
        self.reports.commit()
        return FollowupDepartmentResponse(report_id=report.id, hospital=HospitalBrief(id=hospital.id, name=hospital.name), followup_department=self._department(department), confidence=confidence, reason=reason, alternatives=[], citations=[], disclaimer=FOLLOWUP_DISCLAIMER)

    def _findings(self, revision):
        abnormal, critical, evidence = [], [], []
        for item in revision.indicators:
            numeric, qualifier = parse_numeric_value(item.value)
            item.numeric_value = numeric
            item.abnormal_flag = qualified_abnormal_flag(numeric, qualifier, item.unit, item.reference_low, item.reference_high)
            flag = item.abnormal_flag.value if hasattr(item.abnormal_flag, "value") else item.abnormal_flag
            evidence.append({"indicator_id": item.id, "source_text": item.source_text})
            if flag in {"low", "high"}:
                abnormal.append({"indicator_id": item.id, "name": item.name, "value": item.value, "unit": item.unit, "abnormal_flag": flag, "source_text": item.source_text})
            source_critical = self._explicit_critical_marker(item.source_text)
            matched_rule = None
            if item.numeric_value is not None and item.unit:
                for rule in self.reports.critical_rules(item.name, item.unit):
                    if rule.population is None and self._compare(item.numeric_value, rule.comparator, rule.threshold):
                        matched_rule = rule
                        break
            if source_critical or matched_rule:
                critical.append({"indicator_id": item.id, "name": item.name, "value": item.value, "unit": item.unit, "reason": "报告原文明示危急结果" if source_critical else "命中版本化危急值规则", "source_text": item.source_text, "rule_version": "source-label-v1" if source_critical else matched_rule.version})
        return abnormal, critical, evidence

    @staticmethod
    def _compare(value: float, comparator: str, threshold: float) -> bool:
        return {">": value > threshold, ">=": value >= threshold, "<": value < threshold, "<=": value <= threshold}.get(comparator, False)

    @staticmethod
    def _explicit_critical_marker(source_text: str) -> str | None:
        negative = re.compile(
            r"(?:未见|未标记|未提示|无|没有|不是|否认|不存在|无需|不属于).{0,5}$"
        )
        for marker in CRITICAL_MARKERS:
            for match in re.finditer(re.escape(marker), source_text):
                prefix = source_text[max(0, match.start() - 12) : match.start()]
                if not negative.search(prefix):
                    return marker
        return None

    @staticmethod
    def _safe_template(indicators) -> str:
        if not indicators:
            return "当前确认文本中没有可按报告自身参考范围确定解释的结构化指标，请让医生结合原报告核对。"
        abnormal = []
        normal_count = 0
        for item in indicators:
            flag = item.abnormal_flag.value if hasattr(item.abnormal_flag, "value") else item.abnormal_flag
            if flag in {"low", "high"}:
                direction = "偏高" if flag == "high" else "偏低"
                abnormal.append(f"{item.name} {item.value}{(' ' + item.unit) if item.unit else ''}，比报告参考范围{direction}")
            elif flag == "normal":
                normal_count += 1
        if not abnormal:
            return f"先说结论：本次已确认的 {normal_count} 项指标都在报告参考范围内。仍建议结合不适症状和完整报告，由医生判断是否需要复查。"
        return "先说结论：有 " + str(len(abnormal)) + " 项指标需要结合症状进一步确认。重点是：" + "；".join(abnormal) + "。这不等于已经确诊某种疾病；如症状持续、加重或伴有明显不适，请尽快线下就医。"

    @staticmethod
    def _citation(item: RagEvidence) -> Citation:
        return Citation(document_id=item.chunk.document_id, document=item.chunk.document.title, section=item.chunk.section, chunk_id=item.chunk.id)

    @staticmethod
    def _department(item: HospitalDepartment | None) -> DepartmentBrief | None:
        return (
            DepartmentBrief(
                id=item.id,
                name=item.name,
                location=display_department_value(item.location, UNVERIFIED_LOCATION),
                opening_hours=display_department_value(item.opening_hours, UNVERIFIED_OPENING_HOURS),
            )
            if item
            else None
        )

    @staticmethod
    def _extraction_response(report, revision) -> ReportExtractionResponse:
        return ReportExtractionResponse(report_id=report.id, status=report.status.value, report_type=report.report_type, raw_text=revision.raw_text, extraction_confidence=revision.extraction_confidence, indicators=[IndicatorView(id=i.id, name=i.name, value=i.value, numeric_value=i.numeric_value, unit=i.unit, reference_low=i.reference_low, reference_high=i.reference_high, reference_text=i.reference_text, abnormal_flag=i.abnormal_flag.value if hasattr(i.abnormal_flag, "value") else i.abnormal_flag, extraction_confidence=i.extraction_confidence, source_text=i.source_text) for i in revision.indicators], requires_manual_confirmation=report.requires_manual_confirmation)

    def _owned(self, report_id: int, user_id: int):
        report = self.reports.get_owned(report_id, user_id)
        if report is None:
            raise api_error(404, "REPORT_NOT_FOUND", "报告解读不存在")
        return report

    @staticmethod
    def _state_conflict():
        return api_error(409, "REPORT_STATE_CONFLICT", "当前报告状态不允许执行此操作")

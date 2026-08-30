import re
from hashlib import sha256
from time import perf_counter

from app.agent.report_interpretation.providers import ProviderUnavailable, ReportAgentOutput, ReportAgentProvider
from app.business.repositories.report import ReportRepository


class ReportAgent:
    """Independent report agent with a fixed, non-preconsultation tool surface."""

    TOOL_WHITELIST = frozenset({"interpret_confirmed_report", "match_followup_department"})
    PROMPT_VERSION = "report-v1"

    def __init__(self, provider: ReportAgentProvider | None, repository: ReportRepository) -> None:
        self.provider = provider
        self.repository = repository

    def explain(self, report_id: int, user_id: int, evidence: list[dict], fallback: str) -> str:
        started = perf_counter()
        input_hash = sha256(repr(evidence).encode("utf-8")).hexdigest()
        provider_name = getattr(self.provider, "name", "safe-template")
        try:
            if self.provider is None:
                raise ProviderUnavailable("provider not configured")
            raw_output = self.provider.interpret(evidence)
            output = ReportAgentOutput.model_validate(
                {"interpretation": getattr(raw_output, "interpretation", None)}
            ).interpretation
            if not self._facts_grounded(output, evidence):
                raise ProviderUnavailable("ungrounded numeric fact")
            status, error = "success", None
            result = output
        except Exception:
            status, error, result = "degraded", "REPORT_AGENT_FALLBACK", fallback
        self.repository.add_agent_run(
            report_id=report_id,
            user_id=user_id,
            provider=provider_name,
            prompt_version=self.PROMPT_VERSION,
            input_hash=input_hash,
            output_data={"template_fallback": status != "success", "character_count": len(result)},
            status=status,
            error_code=error,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
        )
        return result

    @staticmethod
    def _facts_grounded(output: str, evidence: list[dict]) -> bool:
        source = " ".join(str(item.get("source_text", "")) for item in evidence)
        return all(number in source for number in re.findall(r"-?\d+(?:\.\d+)?", output))

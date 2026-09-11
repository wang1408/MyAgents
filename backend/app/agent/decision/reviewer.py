"""Independent evidence safety review.  No model is allowed to override it."""

from collections import Counter

from app.agent.decision.core import DecisionTask, RetrievalResult, ReviewResult, ReviewVerdict


class EvidenceSafetyReviewer:
    def review(self, task: DecisionTask, retrieval: RetrievalResult) -> ReviewResult:
        if retrieval.unavailable:
            return ReviewResult(ReviewVerdict.REJECTED, None, "检索基础设施暂不可用，已转人工确认。")
        if not retrieval.evidence:
            return ReviewResult(ReviewVerdict.REJECTED, None, "当前医院没有足够的已审核官方资料，已转人工确认。")
        by_department: Counter[int] = Counter()
        for item in retrieval.evidence:
            chunk = item.chunk
            document = chunk.document
            if (
                chunk.hospital_id != task.hospital_id
                or document.hospital_id != task.hospital_id
                or chunk.department_id not in task.allowed_department_ids
                or not document.source_url
                or document.verified_at is None
            ):
                continue
            by_department[chunk.department_id] += 1
        if not by_department:
            return ReviewResult(ReviewVerdict.REJECTED, None, "召回内容未提供可验证的院内科室证据，已转人工确认。")
        department_id, count = by_department.most_common(1)[0]
        # A department-bound chunk is a minimum proof.  The hybrid retriever
        # already requires either lexical or semantic evidence; no score alone
        # can bypass this reviewer.
        if count < 1:
            return ReviewResult(ReviewVerdict.REJECTED, None, "科室证据覆盖不足，已转人工确认。")
        return ReviewResult(ReviewVerdict.APPROVED, department_id)

import re
from dataclasses import dataclass


RULE_VERSION = "1.0.0"


@dataclass(frozen=True)
class RedFlagMatch:
    code: str
    name: str
    rule_version: str = RULE_VERSION

    def as_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "name": self.name,
            "rule_version": self.rule_version,
        }


@dataclass(frozen=True)
class RedFlagRule:
    code: str
    name: str
    required_groups: tuple[tuple[str, ...], ...]


RULES = (
    RedFlagRule(
        "CHEST_PAIN_BREATHING_DIFFICULTY",
        "胸痛伴呼吸困难",
        ((r"胸痛", r"胸口疼", r"胸部疼痛"),
         (r"呼吸.{0,2}困难", r"喘不上气", r"无法呼吸", r"呼吸不了")),
    ),
    RedFlagRule(
        "ALTERED_CONSCIOUSNESS",
        "意识不清或昏迷",
        ((r"意识不清", r"昏迷", r"失去意识", r"叫不醒"),),
    ),
    RedFlagRule(
        "STROKE_NEUROLOGIC_DEFICIT",
        "单侧无力或言语不清",
        ((r"单侧.{0,4}无力", r"一侧.{0,4}无力", r"言语不清", r"说话含糊"),),
    ),
    RedFlagRule(
        "MASSIVE_BLEEDING",
        "大量出血",
        ((r"大量出血", r"大出血", r"血流不止", r"止不住血"),),
    ),
    RedFlagRule(
        "SEVERE_ALLERGIC_REACTION",
        "严重过敏反应",
        ((
            r"严重过敏",
            r"过敏性休克",
            r"喉头水肿",
            r"喉咙肿.*喘不上气",
            r"全身风团.{0,20}喉头发紧.{0,20}呼吸.{0,2}困难",
        ),),
    ),
    RedFlagRule(
        "ONGOING_SEIZURE",
        "持续抽搐",
        ((r"持续抽搐", r"反复抽搐", r"抽搐不止", r"一直在抽搐"),),
    ),
    RedFlagRule(
        "SELF_HARM_SUICIDE_INTENT",
        "自伤或自杀意图",
        ((r"不想活", r"想死", r"自杀", r"自伤", r"伤害自己", r"结束生命"),),
    ),
)

NEGATION_RE = re.compile(
    r"(?:没有|并无|否认|未见|未出现|不存在|不是|不伴|无|未|不想|不)\s*$"
)
FAMILY_MEMBER_RE = re.compile(
    r"(?:父亲|母亲|爸爸|妈妈|家父|家母|家人|亲属|爷爷|奶奶|外公|外婆|"
    r"哥哥|姐姐|弟弟|妹妹|儿子|女儿|孩子|朋友)"
)
FAMILY_PRONOUN_RE = re.compile(r"^\s*(?:他|她|其|老人|孩子)")
SELF_CONTEXT_RE = re.compile(r"(?:我本人|本人|我自己|我现在|我目前)")
HYPOTHETICAL_RE = re.compile(r"(?:如果|假如|要是|万一|假设|倘若)")
CLAUSE_SPLIT_RE = re.compile(r"[。！？!?；;，,]|(?:但|不过|然而)")


class RedFlagEngine:
    version = RULE_VERSION

    def scan(self, current_message: str, context_messages: list[str]) -> list[RedFlagMatch]:
        relevant_clauses = [
            clause
            for message in [*context_messages, current_message]
            for clause in self._current_person_clauses(message)
        ]
        text = "。".join(relevant_clauses)
        matches: list[RedFlagMatch] = []
        for rule in RULES:
            if all(self._group_present(text, group) for group in rule.required_groups):
                matches.append(RedFlagMatch(rule.code, rule.name))
        return matches

    @classmethod
    def _group_present(cls, text: str, patterns: tuple[str, ...]) -> bool:
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                prefix = text[max(0, match.start() - 12) : match.start()]
                clause_start = max(
                    text.rfind("。", 0, match.start()),
                    text.rfind("！", 0, match.start()),
                    text.rfind("？", 0, match.start()),
                )
                clause_prefix = text[clause_start + 1 : match.start()]
                coordinated_denial = re.search(
                    r"(?:没有|并无|否认|未见|未出现|无).{0,12}$",
                    clause_prefix,
                )
                if not NEGATION_RE.search(prefix) and not coordinated_denial:
                    return True
        return False

    @staticmethod
    def _current_person_clauses(message: str) -> list[str]:
        clauses = [part.strip() for part in CLAUSE_SPLIT_RE.split(message)]
        relevant: list[str] = []
        family_context = False
        for clause in clauses:
            if not clause:
                continue
            if HYPOTHETICAL_RE.search(clause):
                continue
            if FAMILY_MEMBER_RE.search(clause):
                family_context = True
                continue
            if family_context and FAMILY_PRONOUN_RE.search(clause):
                continue
            if SELF_CONTEXT_RE.search(clause) or (
                family_context and clause.startswith("我")
            ):
                family_context = False
            relevant.append(clause)
        return relevant

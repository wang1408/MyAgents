import pytest

from app.agents.pre_consultation.safety import RedFlagEngine


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("我胸痛而且呼吸困难", "CHEST_PAIN_BREATHING_DIFFICULTY"),
        ("患者已经意识不清", "ALTERED_CONSCIOUSNESS"),
        ("突然一侧手脚无力", "STROKE_NEUROLOGIC_DEFICIT"),
        ("伤口大量出血", "MASSIVE_BLEEDING"),
        ("出现严重过敏", "SEVERE_ALLERGIC_REACTION"),
        ("已经持续抽搐", "ONGOING_SEIZURE"),
        ("我不想活了", "SELF_HARM_SUICIDE_INTENT"),
        (
            "突然全身风团、喉头发紧并呼吸困难",
            "SEVERE_ALLERGIC_REACTION",
        ),
    ],
)
def test_each_v1_red_flag_is_detected(text: str, code: str) -> None:
    matches = RedFlagEngine().scan(text, [])
    assert code in {match.code for match in matches}
    assert all(match.rule_version == "1.0.0" for match in matches)


@pytest.mark.parametrize(
    "text",
    [
        "没有胸痛，也没有呼吸困难",
        "否认意识不清，从未昏迷",
        "没有单侧无力，也没有言语不清",
        "没有大量出血",
        "并无严重过敏",
        "未出现持续抽搐",
        "没有自杀想法，也不想伤害自己",
    ],
)
def test_common_chinese_negations_avoid_obvious_false_positive(text: str) -> None:
    assert RedFlagEngine().scan(text, []) == []


def test_current_message_is_scanned_with_prior_context() -> None:
    matches = RedFlagEngine().scan("现在又喘不上气", ["我从早上开始胸痛"])
    assert {match.code for match in matches} == {
        "CHEST_PAIN_BREATHING_DIFFICULTY"
    }


def test_negated_chest_pain_does_not_combine_with_breathing_difficulty() -> None:
    assert RedFlagEngine().scan("呼吸困难", ["没有胸痛"]) == []


@pytest.mark.parametrize(
    "text",
    [
        "没有自伤或自杀想法",
        "我不想死，只是最近有点焦虑",
        "我父亲曾经中风，他单侧无力",
        "如果胸痛和呼吸困难怎么办",
    ],
)
def test_negation_family_and_hypothetical_contexts_are_not_current_danger(
    text: str,
) -> None:
    assert RedFlagEngine().scan(text, []) == []


def test_not_wanting_to_live_remains_a_positive_self_harm_signal() -> None:
    matches = RedFlagEngine().scan("我不想活了", [])
    assert {item.code for item in matches} == {"SELF_HARM_SUICIDE_INTENT"}

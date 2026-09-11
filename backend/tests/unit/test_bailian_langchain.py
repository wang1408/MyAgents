"""The runtime model boundary must use LangChain's OpenAI adapter."""

import asyncio

from app.agent.llm.bailian import (
    BailianModelFactory,
    BailianPreConsultationProvider,
    BailianUnavailable,
)
from app.agent.pre_consultation.provider import CollectionOutput
from app.agent.pre_consultation.service import ConsultationService
from app.core.config import SETTINGS_ENV_FILE, Settings


def _settings(**changes) -> Settings:
    values = {
        "database_url": "sqlite://",
        "jwt_secret_key": "test-jwt-secret-that-is-long-enough-for-tests",
        "profile_encryption_secret": "test-profile-encryption-secret-that-is-long-enough",
        "bailian_api_key": "test-key",
        "bailian_base_url": "https://workspace.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "bailian_chat_model": "qwen-plus",
        "bailian_embedding_model": "text-embedding-v4",
    }
    values.update(changes)
    return Settings(**values)


def test_bailian_chat_factory_uses_openai_compatible_langchain_model() -> None:
    model = BailianModelFactory(_settings()).chat()

    assert type(model).__name__ == "ChatOpenAI"
    assert model.model_name == "qwen-plus"
    assert "compatible-mode/v1" in str(model.openai_api_base)
    assert model.request_timeout == 45.0


def test_bailian_embeddings_send_raw_text_to_compatible_endpoint() -> None:
    embeddings = BailianModelFactory(_settings()).embeddings()

    assert embeddings.check_embedding_ctx_length is False


def test_bailian_factory_rejects_missing_credentials() -> None:
    try:
        BailianModelFactory(_settings(bailian_api_key=None)).chat()
    except BailianUnavailable:
        pass
    else:
        raise AssertionError("expected configuration failure")


def test_settings_env_file_is_anchored_to_the_backend_directory() -> None:
    assert SETTINGS_ENV_FILE == Settings.model_config["env_file"]
    assert SETTINGS_ENV_FILE.name == ".env"
    assert SETTINGS_ENV_FILE.parent.name == "backend"


def test_collection_output_normalizes_model_symptom_to_chief_complaint() -> None:
    output = CollectionOutput.model_validate(
        {
            "extracted_state": {"symptom": "头痛两天"},
            "missing_fields": ["onset"],
            "follow_up_questions": ["请问从什么时候开始？"],
        }
    )

    assert output.extracted_state == {"chief_complaint": "头痛两天"}


def test_bailian_preconsultation_uses_json_mode_for_qwen_plus() -> None:
    class StructuredModel:
        async def ainvoke(self, messages):
            assert "JSON" in messages[0]["content"]
            return {
                "extracted_state": {"chief_complaint": "不适"},
                "follow_up_questions": ["这种不适是什么时候开始的？"],
            }

    class ChatModel:
        method = None

        def with_structured_output(self, schema, *, method):
            assert schema is CollectionOutput
            self.method = method
            return StructuredModel()

    class Factory:
        chat_model = ChatModel()

        def chat(self, *, temperature):
            assert temperature == 0
            return self.chat_model

    provider = BailianPreConsultationProvider(_settings())
    provider._factory = Factory()

    output = asyncio.run(provider.acollect(messages=[], structured_state={}))

    assert provider._factory.chat_model.method == "json_mode"
    assert output.extracted_state == {"chief_complaint": "不适"}


def test_reply_uses_summary_field_plan_instead_of_model_question() -> None:
    question = "这几次头疼的严重程度如何？比如是轻微不适还是影响注意力？"
    output = CollectionOutput(
        extracted_state={"chief_complaint": "头痛"},
        missing_fields=["severity"],
        assistant_reply=f"谢谢你的补充。接下来想了解：{question}",
        follow_up_questions=[question],
    )

    reply = ConsultationService(None, None)._reply(output, ["severity"], False)

    assert reply == "现在不适大概有多严重，是在加重、缓解，还是没什么变化？"


def test_reply_hides_internal_field_record_confirmation() -> None:
    output = CollectionOutput(
        extracted_state={"chief_complaint": "胸痛", "onset": "两小时前"},
        missing_fields=["duration"],
        assistant_reply="好的，已记录起病时间为两小时前。",
        follow_up_questions=["这种不适已经持续多久了？"],
    )

    reply = ConsultationService(None, None)._reply(output, ["duration"], False)

    assert reply == "这种不适是从什么时候开始的，已经持续多久了？"
    assert "已记录" not in reply


def test_fallback_accepts_a_short_all_clear_answer_for_history_fields() -> None:
    service = ConsultationService(None, None)

    output = service._fallback({"chief_complaint": "头痛"}, "都没有")

    assert output.extracted_state["medical_history"] == "无"
    assert output.extracted_state["allergies"] == "无"
    assert output.extracted_state["current_medications"] == "无"
    assert not {"medical_history", "allergies", "current_medications"} & set(output.missing_fields)


def test_fallback_asks_one_concise_question_at_a_time() -> None:
    question = ConsultationService._fallback_question(
        ["severity", "trend", "associated_symptoms"]
    )

    assert question == "现在不适大概有多严重，是在加重、缓解，还是没什么变化？"


def test_fallback_never_invents_headache_for_a_throat_complaint() -> None:
    service = ConsultationService(None, None)

    output = service._fallback(
        {"chief_complaint": "嗓子痒、有痰", "trend": "越来越重"},
        "越来越重了",
    )

    question = output.follow_up_questions[0]
    assert question == "这种不适是从什么时候开始的，已经持续多久了？"
    assert "头痛" not in question


def test_reply_renders_only_the_first_follow_up_question() -> None:
    output = CollectionOutput(
        extracted_state={"chief_complaint": "头痛"},
        missing_fields=["severity", "associated_symptoms"],
        follow_up_questions=["疼痛大概多严重？", "有没有其他不舒服？"],
    )

    reply = ConsultationService(None, None)._reply(
        output, ["severity", "associated_symptoms"], False
    )

    assert reply == "现在不适大概有多严重，是在加重、缓解，还是没什么变化？"


def test_collection_preserves_an_unambiguous_no_medication_answer_before_model_call() -> None:
    class Provider:
        seen_state = None

        def collect(self, *, messages, structured_state):
            del messages
            self.seen_state = structured_state
            return CollectionOutput(
                extracted_state={},
                missing_fields=["severity"],
                follow_up_questions=["疼痛大概多严重？"],
            )

    provider = Provider()
    service = ConsultationService(None, provider)
    output, fallback = asyncio.run(
        service._collect(
            {"structured_state": {"chief_complaint": "胃痛"}, "messages": []},
            "没有服用药物",
        )
    )

    assert fallback is False
    assert provider.seen_state["current_medications"] == "无"
    assert output.extracted_state["current_medications"] == "无"

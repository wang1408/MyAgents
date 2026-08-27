"""Contract tests for the POST-SSE pre-consultation transport."""

from app.agents.pre_consultation.provider import CollectionOutput


class StreamingProvider:
    """Small provider double; transport chunking is owned by the API."""

    def collect(self, *, messages, structured_state) -> CollectionOutput:
        return CollectionOutput(
            extracted_state={"chief_complaint": "咳嗽"},
            missing_fields=["severity"],
            follow_up_questions=["症状严重程度如何？"],
        )


def test_message_stream_emits_ack_tokens_and_authoritative_done(
    client, auth_headers
) -> None:
    client.app.state.preconsult_provider = StreamingProvider()
    consultation_id = client.post(
        "/api/v1/pre-consultations", json={}, headers=auth_headers
    ).json()["id"]

    with client.stream(
        "POST",
        f"/api/v1/pre-consultations/{consultation_id}/messages/stream",
        json={"content": "我咳嗽三天"},
        headers=auth_headers,
    ) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: accepted" in body
    assert "event: token" in body
    assert "症状严重程度如何？" in body
    assert "event: done" in body
    assert '"status": "collecting"' in body

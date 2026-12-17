"""Check what Scubadive sends and reads against the official OpenAI SDK models."""

import json
import typing

import pytest

openai_types = pytest.importorskip("openai.types")
from openai.types.realtime import realtime_client_event, realtime_server_event  # noqa: E402
from pydantic import BaseModel, TypeAdapter  # noqa: E402

from scubadive.realtime import Live  # noqa: E402


def unknown(model, path="event"):
    """Keys an SDK model did not recognize, at any depth."""
    found = []
    if isinstance(model, BaseModel):
        found += [f"{path}.{key}" for key in model.model_extra or {}]
        for name in type(model).model_fields:
            found += unknown(getattr(model, name), f"{path}.{name}")
    elif isinstance(model, list):
        for i, item in enumerate(model):
            found += unknown(item, f"{path}[{i}]")
    return found


def sent_events():
    live = Live("ws://127.0.0.1:9/v1/realtime?model=m")
    live.configure("control", 1440, 810)
    live.say('{"task": "Open Notepad"}')
    live.frame(b"jpeg")
    live.respond()
    live.result("call_1", "done")
    live.listen(b"\x00\x01")
    events = []
    while not live.outbox.empty():
        events.append(json.loads(live.outbox.get()))
    return events


@pytest.mark.parametrize("event", sent_events(), ids=lambda e: e["type"])
def test_client_events_match_the_realtime_schema(event):
    model = TypeAdapter(realtime_client_event.RealtimeClientEvent).validate_python(event)
    assert unknown(model) == []


def test_session_update_configures_audio_tools_and_vad():
    event = sent_events()[0]
    model = TypeAdapter(realtime_client_event.RealtimeClientEvent).validate_python(event)
    session = model.session
    assert session.type == "realtime"
    assert session.audio.input.format.rate == 24000
    assert session.audio.input.turn_detection.type == "server_vad"
    assert session.tools[0].name == "computer"


def server_types():
    found = {}
    union = realtime_server_event.RealtimeServerEvent
    members = typing.get_args(typing.get_args(union)[0]) or typing.get_args(union)
    for member in members:
        field = getattr(member, "model_fields", {}).get("type")
        for value in typing.get_args(field.annotation) if field else ():
            found[value] = member
    return found


@pytest.mark.parametrize(
    ("kind", "fields"),
    [
        ("response.output_audio.delta", ["delta"]),
        ("response.output_audio_transcript.done", ["transcript"]),
        ("response.output_text.done", ["text"]),
        ("response.function_call_arguments.done", ["call_id", "name", "arguments"]),
        ("response.done", ["response"]),
        ("conversation.item.input_audio_transcription.completed", ["transcript"]),
        ("input_audio_buffer.speech_started", []),
        ("error", ["error"]),
    ],
)
def test_server_events_scubadive_reads_exist(kind, fields):
    member = server_types().get(kind)
    assert member is not None, kind
    assert all(name in member.model_fields for name in fields)


def fits(data, typed):
    """Keys allowed by an SDK TypedDict, with the required ones present."""
    keys = set(typed.__required_keys__) | set(typed.__optional_keys__)
    return set(data) <= keys and set(typed.__required_keys__) <= set(data)


def test_vision_request_matches_chat_completions(monkeypatch):
    from openai.types.chat import (
        ChatCompletionContentPartImageParam,
        ChatCompletionContentPartTextParam,
        ChatCompletionSystemMessageParam,
        ChatCompletionUserMessageParam,
    )
    from openai.types.chat.chat_completion_content_part_image_param import ImageURL

    from scubadive import provider

    bodies = []

    def post(self, path, **kwargs):
        bodies.append(kwargs["json"])
        step = {"kind": "click", "message": "Open", "x": 1, "y": 1}
        return {"choices": [{"message": {"content": json.dumps(step)}}]}

    monkeypatch.setattr(provider.Provider, "post", post)
    p = provider.Provider("https://api.openai.com/v1", "gpt-4.1-mini", key="test")
    p.plan("Open", "control", b"now", 10, 10, [{"kind": "wait"}], {"elements": []}, b"was")
    system, user = bodies[0]["messages"]
    assert fits(system, ChatCompletionSystemMessageParam)
    assert fits(user, ChatCompletionUserMessageParam)
    for part in user["content"]:
        if part["type"] == "text":
            assert fits(part, ChatCompletionContentPartTextParam)
        else:
            assert fits(part, ChatCompletionContentPartImageParam)
            assert fits(part["image_url"], ImageURL)
    images = [part for part in user["content"] if part["type"] == "image_url"]
    assert [i["image_url"].get("detail") for i in images] == ["low", None]

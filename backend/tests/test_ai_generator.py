"""Tests for AIGenerator: does it call the tools correctly, in up to 2 sequential rounds?

These tests check only external behaviour: the Messages API calls made (count, messages,
tool_choice, system/tools), the tools executed, and the string returned.
"""
from unittest.mock import MagicMock, call

import anthropic
import httpx
import pytest

from ai_generator import AIGenerator

from conftest import response, text_block, thinking_block, tool_use_block

SEARCH_TOOL_DEF = {"name": "search_course_content", "description": "d", "input_schema": {"type": "object"}}
OUTLINE_TOOL_DEF = {"name": "get_course_outline", "description": "o", "input_schema": {"type": "object"}}
TOOLS = [SEARCH_TOOL_DEF, OUTLINE_TOOL_DEF]

AUTO = {"type": "auto"}
NONE = {"type": "none"}


@pytest.fixture
def gen(mock_client):
    g = AIGenerator(api_key="test-key", model="test-model")
    g.client = mock_client
    return g


def calls(gen):
    return [c.kwargs for c in gen.client.messages.create.call_args_list]


def api_error():
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return anthropic.APIStatusError("Overloaded", response=httpx.Response(529, request=req), body=None)


def result(tool_use_id, content):
    return {"type": "tool_result", "tool_use_id": tool_use_id, "content": content}


# --- Single round (unchanged behaviour) ---------------------------------------

def test_direct_answer_without_tool_use(gen):
    gen.client.messages.create.return_value = response("end_turn", [text_block("Hello")])
    tm = MagicMock()
    out = gen.generate_response("hi", tools=[SEARCH_TOOL_DEF], tool_manager=tm)
    assert out == "Hello"
    first = calls(gen)[0]
    assert first["tools"] == [SEARCH_TOOL_DEF]
    assert first["tool_choice"] == AUTO
    assert first["messages"] == [{"role": "user", "content": "hi"}]
    assert len(calls(gen)) == 1
    tm.execute_tool.assert_not_called()


def test_tool_use_executes_search_tool_and_returns_final_answer(gen):
    tool_block = tool_use_block("search_course_content", {"query": "soil", "lesson_number": 1}, id="toolu_A")
    first_content = [thinking_block(), tool_block]
    gen.client.messages.create.side_effect = [
        response("tool_use", first_content),
        response("end_turn", [text_block("Soil is sand, silt and clay.")]),
    ]
    tm = MagicMock()
    tm.execute_tool.return_value = "[Course - Lesson 1]\nsoil text"

    out = gen.generate_response("what is soil?", tools=[SEARCH_TOOL_DEF], tool_manager=tm)

    assert out == "Soil is sand, silt and clay."
    tm.execute_tool.assert_called_once_with("search_course_content", query="soil", lesson_number=1)
    assert len(calls(gen)) == 2

    second = calls(gen)[1]
    msgs = second["messages"]
    assert msgs[0] == {"role": "user", "content": "what is soil?"}
    assert msgs[1] == {"role": "assistant", "content": first_content}  # replayed unchanged
    assert msgs[2] == {"role": "user", "content": [result("toolu_A", "[Course - Lesson 1]\nsoil text")]}
    assert second["tools"] == [SEARCH_TOOL_DEF]
    assert second["tool_choice"] == AUTO  # a second round is still allowed
    assert second["system"] == calls(gen)[0]["system"]


def test_multiple_tool_use_blocks_produce_multiple_results(gen):
    gen.client.messages.create.side_effect = [
        response("tool_use", [
            tool_use_block("search_course_content", {"query": "a"}, id="t1"),
            tool_use_block("get_course_outline", {"course_name": "b"}, id="t2"),
        ]),
        response("end_turn", [text_block("done")]),
    ]
    tm = MagicMock()
    tm.execute_tool.side_effect = ["r1", "r2"]
    assert gen.generate_response("q", tools=TOOLS, tool_manager=tm) == "done"
    results = calls(gen)[1]["messages"][2]["content"]
    assert [(r["tool_use_id"], r["content"]) for r in results] == [("t1", "r1"), ("t2", "r2")]
    assert len(calls(gen)) == 2  # parallel blocks are one round


def test_thinking_blocks_are_not_in_output(gen):
    gen.client.messages.create.return_value = response(
        "end_turn", [thinking_block("secret"), text_block("Part 1 "), text_block("Part 2")]
    )
    assert gen.generate_response("q") == "Part 1 Part 2"


def test_refusal_returns_apology(gen):
    gen.client.messages.create.return_value = response("refusal", [])
    assert gen.generate_response("q") == "Sorry, I can't help with that request."


def test_history_goes_into_system_prompt(gen):
    gen.client.messages.create.return_value = response("end_turn", [text_block("ok")])
    gen.generate_response("q", conversation_history="User: hi\nAssistant: hello")
    system = calls(gen)[0]["system"]
    assert system.startswith(AIGenerator.SYSTEM_PROMPT)
    assert "Previous conversation:\nUser: hi\nAssistant: hello" in system


def test_no_tools_means_no_tool_params(gen):
    gen.client.messages.create.return_value = response("end_turn", [text_block("ok")])
    gen.generate_response("q")
    assert "tools" not in calls(gen)[0]
    assert "tool_choice" not in calls(gen)[0]


# --- Sequential rounds ----------------------------------------------------------

def test_two_sequential_tool_rounds_then_final_answer(gen):
    """Outline of course X -> title of lesson 4 -> search for that topic -> answer"""
    c1 = [thinking_block("t1"), tool_use_block("get_course_outline", {"course_name": "X"}, id="o1")]
    c2 = [thinking_block("t2"), tool_use_block("search_course_content", {"query": "Soil Composition"}, id="s1")]
    gen.client.messages.create.side_effect = [
        response("tool_use", c1),
        response("tool_use", c2),
        response("end_turn", [text_block("Course Y covers soil composition.")]),
    ]
    tm = MagicMock()
    tm.execute_tool.side_effect = ["Lesson 4: Soil Composition", "[Course Y] soil text"]

    out = gen.generate_response("course like lesson 4 of X?", tools=TOOLS, tool_manager=tm)

    assert out == "Course Y covers soil composition."
    assert tm.execute_tool.call_args_list == [
        call("get_course_outline", course_name="X"),
        call("search_course_content", query="Soil Composition"),
    ]

    c = calls(gen)
    assert len(c) == 3
    assert [x["tool_choice"] for x in c] == [AUTO, AUTO, NONE]
    assert len(c[0]["messages"]) == 1
    assert len(c[1]["messages"]) == 3
    assert c[2]["messages"] == [
        {"role": "user", "content": "course like lesson 4 of X?"},
        {"role": "assistant", "content": c1},
        {"role": "user", "content": [result("o1", "Lesson 4: Soil Composition")]},
        {"role": "assistant", "content": c2},
        {"role": "user", "content": [result("s1", "[Course Y] soil text")]},
    ]
    assert all(x["system"] == c[0]["system"] for x in c)
    assert all(x["tools"] == TOOLS for x in c)


def test_never_more_than_two_tool_rounds(gen):
    gen.client.messages.create.side_effect = [
        response("tool_use", [tool_use_block("search_course_content", {"query": "a"}, id="t1")]),
        response("tool_use", [tool_use_block("search_course_content", {"query": "b"}, id="t2")]),
        response("tool_use", [text_block("partial"),
                              tool_use_block("search_course_content", {"query": "c"}, id="t3")]),
        response("end_turn", [text_block("SHOULD NOT BE REACHED")]),
    ]
    tm = MagicMock()
    tm.execute_tool.return_value = "r"

    out = gen.generate_response("q", tools=TOOLS, tool_manager=tm)

    assert out == "partial"
    assert tm.execute_tool.call_count == 2
    assert len(calls(gen)) == 3
    assert calls(gen)[2]["tool_choice"] == NONE


def test_error_string_result_is_not_a_failure(gen):
    gen.client.messages.create.side_effect = [
        response("tool_use", [tool_use_block("get_course_outline", {"course_name": "Xx"}, id="t1")]),
        response("tool_use", [tool_use_block("get_course_outline", {"course_name": "X"}, id="t2")]),
        response("end_turn", [text_block("outline")]),
    ]
    tm = MagicMock()
    tm.execute_tool.side_effect = ["No course found matching 'Xx'", "Course X outline"]

    assert gen.generate_response("q", tools=TOOLS, tool_manager=tm) == "outline"
    assert [x["tool_choice"] for x in calls(gen)] == [AUTO, AUTO, NONE]
    assert tm.execute_tool.call_count == 2


# --- Robustness: a single bad event should not turn into an HTTP 500 ----------

def test_tool_exception_is_reported_to_claude_not_raised(gen):
    gen.client.messages.create.side_effect = [
        response("tool_use", [tool_use_block("search_course_content", {"query": "x"}, id="t1")]),
        response("end_turn", [text_block("Sorry, the search failed.")]),
    ]
    tm = MagicMock()
    tm.execute_tool.side_effect = RuntimeError("chroma exploded")

    out = gen.generate_response("q", tools=[SEARCH_TOOL_DEF], tool_manager=tm)

    assert out == "Sorry, the search failed."
    assert tm.execute_tool.call_count == 1
    assert len(calls(gen)) == 2
    assert calls(gen)[1]["tool_choice"] == NONE  # a failure ends tool use
    assert calls(gen)[1]["tools"] == [SEARCH_TOOL_DEF]
    res = calls(gen)[1]["messages"][2]["content"][0]
    assert res["tool_use_id"] == "t1"
    assert res.get("is_error") is True
    assert "chroma exploded" in res["content"]


def test_tool_error_in_round_two_forces_final_answer(gen):
    gen.client.messages.create.side_effect = [
        response("tool_use", [tool_use_block("get_course_outline", {"course_name": "X"}, id="t1")]),
        response("tool_use", [tool_use_block("search_course_content", {"query": "y"}, id="t2")]),
        response("end_turn", [text_block("Partial answer.")]),
    ]
    tm = MagicMock()
    tm.execute_tool.side_effect = ["ok", RuntimeError("boom")]

    out = gen.generate_response("q", tools=TOOLS, tool_manager=tm)

    assert out == "Partial answer."
    c = calls(gen)
    assert len(c) == 3
    assert c[2]["tool_choice"] == NONE
    res = c[2]["messages"][4]["content"][0]
    assert res["tool_use_id"] == "t2" and res["is_error"] is True and "boom" in res["content"]


def test_failure_in_one_parallel_call_still_returns_all_results(gen):
    gen.client.messages.create.side_effect = [
        response("tool_use", [
            tool_use_block("search_course_content", {"query": "a"}, id="t1"),
            tool_use_block("get_course_outline", {"course_name": "b"}, id="t2"),
        ]),
        response("end_turn", [text_block("done")]),
    ]
    tm = MagicMock()
    tm.execute_tool.side_effect = [RuntimeError("x"), "r2"]

    assert gen.generate_response("q", tools=TOOLS, tool_manager=tm) == "done"
    assert len(calls(gen)) == 2
    assert calls(gen)[1]["tool_choice"] == NONE
    r1, r2 = calls(gen)[1]["messages"][2]["content"]
    assert r1["tool_use_id"] == "t1" and r1["is_error"] is True
    assert r2 == result("t2", "r2")


def test_api_error_does_not_crash(gen):
    gen.client.messages.create.side_effect = api_error()
    out = gen.generate_response("q", tools=[SEARCH_TOOL_DEF], tool_manager=MagicMock())
    assert out == AIGenerator.API_ERROR_MESSAGE


def test_api_error_after_tool_round_does_not_crash(gen):
    gen.client.messages.create.side_effect = [
        response("tool_use", [tool_use_block("search_course_content", {"query": "a"}, id="t1")]),
        api_error(),
    ]
    tm = MagicMock()
    tm.execute_tool.return_value = "r"

    out = gen.generate_response("q", tools=TOOLS, tool_manager=tm)

    assert isinstance(out, str) and out
    assert tm.execute_tool.call_count == 1


def test_refusal_in_second_round_returns_apology(gen):
    gen.client.messages.create.side_effect = [
        response("tool_use", [tool_use_block("search_course_content", {"query": "a"}, id="t1")]),
        response("refusal", []),
    ]
    tm = MagicMock()
    tm.execute_tool.return_value = "r"
    assert gen.generate_response("q", tools=TOOLS, tool_manager=tm) == "Sorry, I can't help with that request."
    assert len(calls(gen)) == 2


def test_empty_final_text_returns_fallback(gen):
    gen.client.messages.create.return_value = response("max_tokens", [thinking_block()])
    tm = MagicMock()
    assert gen.generate_response("q", tools=TOOLS, tool_manager=tm) == AIGenerator.EMPTY_ANSWER_MESSAGE
    assert len(calls(gen)) == 1
    tm.execute_tool.assert_not_called()


def test_tool_use_without_tool_manager_makes_single_call(gen):
    gen.client.messages.create.return_value = response(
        "tool_use", [text_block("Let me check."), tool_use_block("search_course_content", {"query": "a"})]
    )
    assert gen.generate_response("q", tools=TOOLS) == "Let me check."
    assert len(calls(gen)) == 1

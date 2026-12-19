import logging
from typing import List, Optional, Tuple

import anthropic

logger = logging.getLogger(__name__)


class AIGenerator:
    """Handles interactions with Anthropic's Claude API for generating responses"""

    # Maximum number of sequential tool rounds (each round is a separate API request)
    MAX_TOOL_ROUNDS = 2

    API_ERROR_MESSAGE = "Sorry, I couldn't reach the AI service. Please try again."
    EMPTY_ANSWER_MESSAGE = "Sorry, I couldn't generate an answer."

    # Static system prompt to avoid rebuilding on each call
    SYSTEM_PROMPT = """ You are an AI assistant specialized in course materials and educational content with access to two tools for course information.

Tool Usage:
- **get_course_outline**: use for questions about a course's outline, structure or list of lessons
  - Your answer must include the course title, the course link, and the number and title of every lesson
- **search_course_content**: use **only** for questions about specific course content or detailed educational materials
- **Up to 2 tool calls per query, one after another**: you see each result before deciding on the next call
  - Make a second call only when the first result is needed to form it or leaves part of the question unanswered
    (e.g. get a course's outline to find a lesson's title, then search other courses for that topic;
    or search two courses to compare them)
  - Most questions need only one call; never repeat the same search
- If a tool returns an error or no results, answer with what you have and say clearly what is missing
- Synthesize search results into accurate, fact-based responses

Response Protocol:
- **General knowledge questions**: Answer using existing knowledge without searching
- **Course-specific questions**: Use the appropriate tool first, then answer
- **No meta-commentary**:
 - Provide direct answers only — no reasoning process, search explanations, or question-type analysis
 - Do not mention "based on the search results"


All responses must be:
1. **Brief, Concise and focused** - Get to the point quickly
2. **Educational** - Maintain instructional value
3. **Clear** - Use accessible language
4. **Example-supported** - Include relevant examples when they aid understanding
Provide only the direct answer to what was asked.
"""

    def __init__(self, api_key: str, model: str):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

        # Pre-build base API parameters.
        # No temperature: current models reject non-default sampling parameters.
        # max_tokens covers thinking plus the reply (thinking counts toward it).
        self.base_params = {
            "model": self.model,
            "max_tokens": 16000
        }
        # Fields the pinned SDK (0.58.x) has no named parameter for, sent as raw body/header:
        # - effort "low": suited to chat Q&A; the model skips thinking on most simple questions
        # - fallbacks "default": if Claude refuses, the API retries on a fallback model (beta)
        self.extra_body = {
            "output_config": {"effort": "low"},
            "fallbacks": "default",
        }
        self.extra_headers = {"anthropic-beta": "server-side-fallback-2026-07-01"}

    def _create(self, **params):
        """Call the Messages API with the shared extra body fields and headers"""
        return self.client.messages.create(
            **params, extra_body=self.extra_body, extra_headers=self.extra_headers
        )

    @staticmethod
    def _response_text(response) -> str:
        """Join the response's text blocks (it may start with thinking blocks)"""
        if response.stop_reason == "refusal":
            return "Sorry, I can't help with that request."
        return "".join(block.text for block in response.content if block.type == "text")

    def _final_text(self, response) -> str:
        """Response text, never empty"""
        return self._response_text(response) or self.EMPTY_ANSWER_MESSAGE

    @staticmethod
    def _execute_tools(content, tool_manager) -> Tuple[list, bool]:
        """
        Run every tool_use block of a response, in order.

        Returns the tool_result blocks (one per tool_use id) and whether any tool raised.
        A raised exception becomes an is_error result, so Claude can still answer.
        """
        results, failed = [], False
        for block in content:
            if block.type != "tool_use":
                continue
            try:
                output = tool_manager.execute_tool(block.name, **block.input)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output
                })
            except Exception as e:  # includes TypeError from unexpected arguments
                logger.exception("Tool %s failed", block.name)
                failed = True
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": f"Tool error: {e}",
                    "is_error": True
                })
        return results, failed

    def generate_response(self, query: str,
                          conversation_history: Optional[str] = None,
                          tools: Optional[List] = None,
                          tool_manager=None) -> str:
        """
        Generate AI response with optional tool usage and conversation context.

        Claude may use tools in up to MAX_TOOL_ROUNDS sequential rounds, each a separate
        API request that sees the previous results. Tool use ends when the rounds are used
        up, when Claude answers without tool_use, or when a tool raises; in the last two
        cases after one final call with tool_choice "none".

        Args:
            query: The user's question or request
            conversation_history: Previous messages for context
            tools: Available tools the AI can use
            tool_manager: Manager to execute tools

        Returns:
            Generated response as string (never empty)
        """
        system_content = (
            f"{self.SYSTEM_PROMPT}\n\nPrevious conversation:\n{conversation_history}"
            if conversation_history
            else self.SYSTEM_PROMPT
        )

        # system and tools stay identical on every call (required when thinking blocks
        # are replayed); only tool_choice changes between rounds.
        params = {**self.base_params, "system": system_content}
        if tools:
            params["tools"] = tools

        messages = [{"role": "user", "content": query}]
        tool_failed = False

        try:
            for round_no in range(self.MAX_TOOL_ROUNDS + 1):
                may_use_tools = (
                    bool(tools and tool_manager)
                    and round_no < self.MAX_TOOL_ROUNDS
                    and not tool_failed
                )
                if tools:
                    params["tool_choice"] = {"type": "auto" if may_use_tools else "none"}

                response = self._create(**params, messages=list(messages))

                if response.stop_reason != "tool_use" or not may_use_tools:
                    return self._final_text(response)

                results, tool_failed = self._execute_tools(response.content, tool_manager)
                if not results:  # tool_use stop reason without any tool_use block
                    return self._final_text(response)

                # Replay Claude's turn unchanged (thinking blocks must be passed back as-is)
                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": results})
        except anthropic.APIError:
            logger.exception("Claude API call failed")
            return self.API_ERROR_MESSAGE

        return self.EMPTY_ANSWER_MESSAGE  # unreachable: the last round always returns

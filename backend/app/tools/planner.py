from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import ValidationError

from app.tools.registry import ToolRegistry
from app.tools.schemas import AgentPlan, ToolCall, ToolExecution
from app.tools.fast_router import FastToolRouter

logger = logging.getLogger(__name__)


class ToolPlanner:
    """LLM planner that chooses the next tools from a registry-provided catalog."""

    def __init__(self, model: BaseChatModel, registry: ToolRegistry, max_calls_per_step: int, fast_router: FastToolRouter | None = None) -> None:
        self._model = model
        self._registry = registry
        self._max_calls_per_step = max_calls_per_step
        self._fast_router = fast_router or FastToolRouter()

    async def plan(self, user_message: str, history: Sequence[BaseMessage], observations: Sequence[ToolExecution]) -> AgentPlan:
        catalog = self._registry.planner_catalog()
        if not catalog:
            return AgentPlan(complete=True, reasoning="No tools are available.")
        if not observations:
            fast_plan = self._fast_router.plan(user_message, {str(entry["name"]) for entry in catalog})
            if fast_plan is not None:
                return fast_plan
        messages = [
            SystemMessage(content=_planner_instructions(self._max_calls_per_step)),
            HumanMessage(
                content=json.dumps(
                    {
                        "current_server_date": datetime.now().astimezone().date().isoformat(),
                        "user_request": user_message,
                        "recent_conversation": _history_payload(history),
                        "available_tools": catalog,
                        "observations": _observation_payload(observations),
                    },
                    ensure_ascii=False,
                )
            ),
        ]
        for attempt in range(2):
            try:
                plan = await self._request_plan(messages)
            except (ValidationError, ValueError, TypeError, json.JSONDecodeError) as error:
                logger.warning("Tool planner returned an invalid plan: %s", type(error).__name__)
                return AgentPlan(complete=True, reasoning="Planner output was invalid; answer without tools.")
            except Exception as error:
                logger.warning("Tool planner failed: %s", type(error).__name__, exc_info=True)
                return AgentPlan(complete=True, reasoning="Planner unavailable; answer without tools.")

            sanitized, errors = self._sanitize_plan(plan, user_message, observations)
            if not errors:
                return sanitized
            if attempt == 0:
                messages.append(SystemMessage(content=f"Your last plan was rejected by tool input validation: {'; '.join(errors)}. Return one corrected JSON plan. Do not mark complete solely because the prior plan was invalid."))

        return AgentPlan(complete=True, reasoning="Planner could not create a valid tool plan.")

    async def _request_plan(self, messages: list[BaseMessage]) -> AgentPlan:
        tool_definitions = self._registry.native_tool_definitions()
        if tool_definitions:
            try:
                response = await self._model.bind_tools(tool_definitions, parallel_tool_calls=False).ainvoke(messages)
                native_calls = getattr(response, "tool_calls", [])
                if native_calls:
                    return AgentPlan(
                        complete=False,
                        tool_calls=[ToolCall(name=call["name"], arguments=call.get("args", {})) for call in native_calls],
                        reasoning="Native tool call selected by planner.",
                    )
                content = _content_to_text(response.content)
                if content.strip():
                    return AgentPlan.model_validate(_parse_json(content))
                return AgentPlan(complete=True, reasoning="The planner selected no further tools.")
            except Exception as error:
                logger.info("Native tool calling unavailable; using JSON planner fallback: %s", type(error).__name__)
        response = await self._model.ainvoke(messages)
        return AgentPlan.model_validate(_parse_json(_content_to_text(response.content)))

    def _sanitize_plan(self, plan: AgentPlan, user_message: str, observations: Sequence[ToolExecution]) -> tuple[AgentPlan, list[str]]:
        available = {entry["name"] for entry in self._registry.planner_catalog()}
        errors: list[str] = []
        calls: list[ToolCall] = []
        for call in plan.tool_calls[: self._max_calls_per_step]:
            if call.name not in available:
                errors.append(f"'{call.name}' is not available")
                continue
            tool = self._registry.get(call.name)
            if tool is not None and not tool.allows_repeated_calls and any(execution.tool_name == call.name for execution in observations):
                errors.append(f"{call.name} has already run for this request; use its observation, another available tool, or complete")
                continue
            if tool is not None and tool.requires_numeric_provenance and not _has_numeric_provenance(call.arguments, user_message, observations):
                errors.append(f"{call.name} expression contains numbers that are not supplied by the user, current server date, or a prior tool observation")
                continue
            try:
                validated = tool.validate(call.arguments) if tool is not None else None
            except ValidationError as error:
                errors.append(f"{call.name} arguments are invalid: {error.errors()[0]['msg']}")
                continue
            if validated is not None:
                normalized_arguments = validated.model_dump()
                if any(execution.tool_name == call.name and execution.input == normalized_arguments for execution in observations):
                    errors.append(f"{call.name} has already run with the same arguments; use that observation or complete")
                    continue
                calls.append(ToolCall(name=call.name, arguments=normalized_arguments))
        if plan.complete or not calls:
            return AgentPlan(complete=True, tool_calls=[], reasoning=plan.reasoning), errors
        return AgentPlan(
            complete=False,
            tool_calls=calls,
            continue_after_execution=_requires_dependent_step(user_message, calls),
            reasoning=plan.reasoning,
        ), errors


def _planner_instructions(max_calls_per_step: int) -> str:
    return f"""You are CortexAI-Agent's tool planner. Decide the NEXT action only; do not answer the user.
Use the supplied available_tools catalog, whose input_schema defines valid arguments. Think from the user request and observations.

Use a native function/tool call for the next action whenever the provider supports it. If native tool calls are unavailable, return only one valid JSON object with exactly these keys:
{{"complete": boolean, "tool_calls": [{{"name": string, "arguments": object}}], "reasoning": string}}

Rules:
- If evidence is sufficient to answer, return complete=true and no tool_calls.
- Never call a tool for greetings, acknowledgements, casual conversation, or general capability questions. A tool call must be directly necessary for the user's actual request; never substitute an unrelated query such as "current events".
- If information is missing and a tool can obtain or calculate it, return complete=false with the next tool call(s).
- Choose exactly one next tool call whenever a tool is needed. Never schedule a second call that depends on the first call's result; inspect the observation and plan again.
- Use calculator only with a fully concrete, safe mathematical expression. Never put prose, names, variables, ISO dates, or code in its expression. Convert a known date to the required numeric values first.
- Call calculator only when the user explicitly requests a numerical calculation. Never calculate years, durations, scores, dates, or any other numbers merely because they appear in a search result.
- For calculator calls, use only numeric values explicitly supplied by the user, available from current_server_date, or returned by a prior observation. Obtain missing numbers with tools first.
- Use the current_server_date for date-aware reasoning. If a fact is uncertain, use a search tool before calculating. Do not assume the result of a tool you have not yet observed.
- Verify that a search result is about the requested entity before using it. An unrelated title or ambiguous result is not evidence; refine the search or finish by asking the user to clarify.
- Prefer Tavily or DuckDuckGo for current facts and ambiguous names. Use Wikipedia when the entity is sufficiently identified and the fact is stable.
- If only a birth year is provided, do not claim an exact age; the final answer must explain the possible range unless a full birthday is known.
- Never repeat an identical tool call. Use its existing observation, choose a different justified call, or complete.
- Do not use unavailable or unlisted tools, shell commands, Python, or invented observations.
- Tool failures are observations. Try an appropriate different available tool when useful; otherwise complete and let the answer explain the limitation."""


def _requires_dependent_step(user_message: str, calls: Sequence[ToolCall]) -> bool:
    """Allow another plan only when a tool result is needed for an explicit calculation.

    Most search, encyclopedia, repository, and video requests can be answered directly
    from their first successful result. A mathematical request that depends on facts
    returned by a preceding tool is the common case that genuinely needs another turn.
    This is intent-based rather than tied to any person, site, or question template.
    """
    if not calls or all(call.name == "calculator" for call in calls):
        return False
    return bool(
        re.search(
            r"(?:\b(?:calculate|compute|evaluate|solve|sum|difference|subtract|minus|multiply|times|divide|percentage|percent|modulo|power)\b|[\w)]\s*[+*/%^]|[\w)]\s+-\s*[\w(])",
            user_message,
            flags=re.IGNORECASE,
        )
    )


def _history_payload(history: Sequence[BaseMessage]) -> list[dict[str, str]]:
    return [
        {"role": "user" if message.type == "human" else "assistant", "content": message.text[:1_500]}
        for message in history[-6:]
    ]


def _observation_payload(observations: Sequence[ToolExecution]) -> list[dict[str, object]]:
    """Keep planning context small without losing the latest evidence and errors."""
    payload: list[dict[str, object]] = []
    for observation in observations[-4:]:
        items: list[dict[str, object]] = []
        for item in observation.output[:3]:
            items.append(
                {
                    key: value[:700] if isinstance(value, str) else value
                    for key, value in item.items()
                }
            )
        payload.append(
            {
                "tool_name": observation.tool_name,
                "input": observation.input,
                "output": items,
                "success": observation.success,
                "error": observation.error,
                "sources": [source.model_dump(mode="json") for source in observation.sources[:3]],
            }
        )
    return payload


def _has_numeric_provenance(arguments: dict[str, object], user_message: str, observations: Sequence[ToolExecution]) -> bool:
    expression = arguments.get("expression")
    if not isinstance(expression, str):
        return False
    allowed = set(re.findall(r"\d+(?:\.\d+)?", user_message))
    today = datetime.now().astimezone().date()
    allowed.update({str(today.year), str(today.month), str(today.day), f"{today.month:02d}", f"{today.day:02d}"})
    for observation in observations:
        allowed.update(re.findall(r"\d+(?:\.\d+)?", json.dumps(observation.model_dump(mode="json"), ensure_ascii=False)))
    return all(number in allowed for number in re.findall(r"(?<![A-Za-z_])\d+(?:\.\d+)?", expression))


def _content_to_text(content: str | list[str | dict[object, object]]) -> str:
    if isinstance(content, str):
        return content
    return "".join(part if isinstance(part, str) else str(part.get("text", "")) for part in content)


def _parse_json(content: str) -> object:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else ""
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            raise
        return json.loads(cleaned[start : end + 1])

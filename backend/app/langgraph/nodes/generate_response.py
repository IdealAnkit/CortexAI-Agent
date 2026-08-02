from langgraph.config import get_stream_writer

from app.langgraph.state import GraphState
from app.langgraph.utils import node_completed, node_started
from app.rag.generator import ResponseGenerator


class GenerateResponseNode:
    def __init__(self, generator: ResponseGenerator) -> None:
        self._generator = generator

    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("GenerateResponseNode")
        fallback = state.get("fallback_response")
        if fallback:
            if state.get("stream"):
                get_stream_writer()(fallback)
            node_completed("GenerateResponseNode", started_at, fallback=True)
            return {"response": fallback}

        prompt = state.get("prompt", [])
        if not prompt:
            raise RuntimeError("No prompt was prepared for generation.")
        if not state.get("stream"):
            response = await self._generator.generate(prompt)
            node_completed("GenerateResponseNode", started_at, characters=len(response))
            return {"response": response}

        writer = get_stream_writer()
        parts: list[str] = []
        async for token in self._generator.stream(prompt):
            parts.append(token)
            writer(token)
        response = "".join(parts)
        node_completed("GenerateResponseNode", started_at, characters=len(response), streamed=True)
        return {"response": response}

from collections.abc import Sequence

from langchain_core.documents import Document
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

RAG_SYSTEM_PROMPT = """You are CortexAI-Agent's document assistant. Answer only using the retrieved document context.
Do not use outside knowledge or make assumptions. If the answer is not explicitly supported by the context, reply exactly:
I couldn't find that information in your uploaded documents.
When you answer, be concise and do not invent citations."""


def build_rag_messages(question: str, history: Sequence[BaseMessage], documents: Sequence[Document]) -> list[BaseMessage]:
    context = "\n\n".join(
        f"[Source: {document.metadata.get('filename', 'Document')} | Page: {int(document.metadata.get('page_number', 0)) + 1}]\n{document.page_content}"
        for document in documents
    )
    return [
        SystemMessage(content=RAG_SYSTEM_PROMPT),
        *history,
        SystemMessage(content=f"Retrieved document context:\n{context}"),
        HumanMessage(content=question),
    ]

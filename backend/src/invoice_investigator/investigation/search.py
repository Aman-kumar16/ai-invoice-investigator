"""Search the evidence supplied by the session-scoped invoice lookup."""

import json

from google.genai import types
from pydantic import BaseModel

from ..infrastructure import gemini
from .agent import _Decision, _SAFETY, _CLASSIFY, _resolve, _uncertain


class Lookup(BaseModel):
    # The model can search again after reading a referenced document.
    query: str | None
    fetch_ids: list[str]
    finished: bool


def investigate_documents(client, facts, evidence):
    catalog = {doc.id: doc for doc in evidence["catalog"]}
    visible = set()
    fetched = {}
    trace = []
    orders = evidence["order"]

    def ask(instruction, schema):
        context = {
            "invoice": facts,
            "order": [d.model_dump() for d in orders],
            "tool_results": trace,
            "documents": [d.model_dump() for d in fetched.values()],
        }
        payload = json.dumps(context, ensure_ascii=False)
        if len(payload.encode()) > 16000:
            raise ValueError("Evidence size limit reached")
        answer = client.models.generate_content(
            model=gemini.model_name(),
            contents=payload,
            config=types.GenerateContentConfig(
                system_instruction=_SAFETY + "\n" + instruction,
                response_mime_type="application/json",
                response_json_schema=schema.model_json_schema(),
                max_output_tokens=1536,
            ),
        )
        return schema.model_validate_json(answer.text or "")

    def incomplete(message):
        result = _uncertain(message, orders)
        result.tool_trace = trace
        return result

    for _ in range(8):
        lookup = ask(
            "Choose read-only tools. Search using a short literal PO, keyword or discovered reference. "
            "Search returns IDs and titles. Fetch relevant returned IDs in batches. Follow conditions "
            "in draft agreements until you find the authorized decision. Set finished when ready.",
            Lookup,
        )
        if lookup.finished and not lookup.query and not lookup.fetch_ids:
            break
        if lookup.query:
            query = lookup.query.strip()
            if not 1 <= len(query) <= 120:
                return incomplete("Invalid search terms.")
            hits = [doc for doc in catalog.values() if query.casefold() in doc.text.casefold()][:10]
            visible.update(d.id for d in hits)
            trace.append(
                {"tool": "search", "query": query, "hits": [(d.id, d.title) for d in hits]}
            )
        if lookup.fetch_ids:
            if len(lookup.fetch_ids) > 10 or not set(lookup.fetch_ids) <= visible:
                return incomplete("Requested document was outside the search results.")
            fetched.update({k: catalog[k] for k in lookup.fetch_ids})
            trace.append({"tool": "fetch", "ids": lookup.fetch_ids})
        if lookup.finished:
            break

    else:
        return incomplete("Search limit reached before the decision was verified.")

    decision = ask(
        _CLASSIFY + " Cite relevant agreements and the final authorized decision. "
        "Distinguish a proposal from a binding amendment.",
        _Decision,
    )
    cited = [d for d in fetched.values() if d.id in decision.citation_ids]
    decisive = []
    for doc in cited:
        item = json.loads(doc.text)
        if (
            item.get("type") == "email"
            and item.get("sender_role", "").casefold().startswith("authorized procurement")
            and decision.email_quote
            and decision.email_quote.strip() in item.get("body", "")
        ):
            decisive.append(doc)
    result = _resolve(
        facts,
        {
            "order": orders,
            "correspondence": decisive,
            "documents": [d for d in fetched.values() if d not in decisive],
        },
        decision,
    )
    result.tool_trace = trace
    return result

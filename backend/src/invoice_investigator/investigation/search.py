"""Search the evidence supplied by the session-scoped invoice lookup."""

import json

from google.genai import types
from pydantic import BaseModel

from .agent import _CLASSIFY, _SAFETY, _Decision, _OverBudget, _resolve, _uncertain

DOCUMENT_CLASSIFICATION = (
    _CLASSIFY + " For a chain with a draft agreement, include the purchase order, the draft "
    "agreement being assessed, and the original authorized decision as separate citation_ids. "
    "A forwarded summary cannot replace the original decision. "
    "Distinguish a proposal from a binding amendment."
)


class Lookup(BaseModel):
    # The model can search again after reading a referenced document.
    query: str | None
    fetch_ids: list[str]
    finished: bool


def investigate_documents(generate, facts, evidence):
    catalog = {doc.id: doc for doc in evidence["catalog"]}
    visible = set()
    orders = evidence["order"]
    # Give the model a starting point using only records explicitly linked to this order.
    # Related agreements and decisions still require search and fetch.
    direct_ids = [
        doc.id
        for doc in catalog.values()
        if facts["po_number"] in json.loads(doc.text).get("related_po_numbers", [])
    ][:10]
    fetched = {key: catalog[key] for key in direct_ids}
    trace = [{"tool": "fetch_linked", "ids": direct_ids}] if direct_ids else []

    def ask(instruction, schema):
        context = {
            "invoice": facts,
            "order": [d.model_dump() for d in orders],
            "tool_results": trace,
            "documents": [d.model_dump() for d in fetched.values()],
        }
        payload = json.dumps(context, ensure_ascii=False)
        if len(payload.encode()) > 16000:
            raise _OverBudget
        answer = generate(
            payload,
            types.GenerateContentConfig(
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
            "Search returns IDs and titles, not document contents. Fetch relevant returned IDs "
            "in batches, including the first matching records, to read their contents. Follow "
            "references and conditions in draft agreements until you read the authorized decision "
            "or exhaust relevant leads. If a fetched document names an unread draft or decision "
            "reference, search for it before finishing. Use prior search results when possible. "
            "Set finished only on a turn with no search or fetch.",
            Lookup,
        )
        # A step requesting evidence must give the model another turn to read it.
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

    else:
        return incomplete("Search limit reached before the decision was verified.")

    decision = ask(DOCUMENT_CLASSIFICATION, _Decision)
    result = resolve_documents(facts, orders, list(fetched.values()), decision)
    result.tool_trace = trace
    return result


def resolve_documents(facts, orders, documents, decision):
    cited = [d for d in documents if d.id in decision.citation_ids]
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
    return _resolve(
        facts,
        {
            "order": orders,
            "correspondence": decisive,
            "documents": [d for d in documents if d not in decisive],
        },
        decision,
    )

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .schemas import AssistantInput, AssistantResult, Offer, SearchQuery
from .search import Search, rank


class AssistantState(TypedDict, total=False):
    request: AssistantInput
    offers: list[Offer]
    output: AssistantResult


def build_assistant(search: Search):
    async def retrieve(state: AssistantState):
        request = state["request"]
        result = await search.run(SearchQuery(
            q=request.query, currency=request.currency, max_price=request.budget_minor,
        ))
        return {"offers": [offer for p in result.products for offer in p.offers]}

    def answer(state: AssistantState):
        offers = sorted(
            [
                offer for offer in state["offers"]
                if offer.total_minor is not None and not offer.stale and offer.availability == "in_stock"
            ],
            key=lambda offer: (offer.source != "live", rank(offer)),
        )[:3]
        if offers:
            best = offers[0]
            amount = best.total_minor
            assert amount is not None
            prefix = "Demo example. " if best.source == "demo" else ""
            answer_text = (
                f"{prefix}{best.seller} has the lowest eligible total I found, "
                f"{best.currency} {amount // 100:,}.{amount % 100:02d}. "
                f"Only the catalog results and the specified budget were considered. Evidence {best.id}."
            )
            offers = [offer for offer in offers if offer.source == best.source]
        else:
            answer_text = "I found no current, in-stock offer with a known total for this search and budget."
        return {"output": AssistantResult(answer=answer_text, evidence=offers)}

    graph = StateGraph(AssistantState)
    graph.add_node("retrieve", retrieve)
    graph.add_node("answer", answer)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "answer")
    graph.add_edge("answer", END)
    return graph.compile()

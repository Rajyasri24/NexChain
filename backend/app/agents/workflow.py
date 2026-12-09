from __future__ import annotations
from typing import TypedDict, Any
from langgraph.graph import StateGraph, START, END
from sqlalchemy.orm import Session
from app.models.entities import Disruption
from app.services.prediction import delay_model
from app.services.impact import calculate_impact
from app.services.optimization import optimize_recovery


class RecoveryState(TypedDict, total=False):
    disruption_id: int
    predicted_delay_days: float
    impact: dict[str, Any]
    recovery: dict[str, Any]
    requires_recovery: bool


def build_recovery_graph(db: Session):
    def prediction_agent(state: RecoveryState):
        disruption = db.get(Disruption, state["disruption_id"])
        if not disruption:
            raise ValueError("Disruption not found")
        delay = delay_model.predict_delay(disruption)
        disruption.predicted_delay_days = delay
        disruption.status = "NEEDS_ACTION" if delay > 0.25 else "ON_TRACK"
        db.commit()
        return {"predicted_delay_days": delay, "requires_recovery": delay > 0.25}

    def impact_agent(state: RecoveryState):
        return {"impact": calculate_impact(db, state["disruption_id"])}

    def recovery_agent(state: RecoveryState):
        impact = state["impact"]
        plan = optimize_recovery(impact["affected_orders"], impact["inventory_by_part"])
        return {"recovery": plan}

    def route_after_prediction(state: RecoveryState):
        return "impact" if state.get("requires_recovery") else "end"

    graph = StateGraph(RecoveryState)
    graph.add_node("prediction", prediction_agent)
    graph.add_node("impact", impact_agent)
    graph.add_node("recovery", recovery_agent)
    graph.add_edge(START, "prediction")
    graph.add_conditional_edges("prediction", route_after_prediction, {"impact": "impact", "end": END})
    graph.add_edge("impact", "recovery")
    graph.add_edge("recovery", END)
    return graph.compile()

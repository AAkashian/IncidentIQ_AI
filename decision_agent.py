"""Risk classification and approval proposal for an RCA report."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


Risk = Literal["LOW", "MEDIUM", "HIGH"]


class DecisionProposal(BaseModel):
    risk: Risk
    requires_human_approval: bool = True
    corrective_actions_enabled: bool = False
    actions: list[dict]
    rationale: str = Field(max_length=500)

    class Config:
        extra = "forbid"


def assess_decision(report: dict) -> DecisionProposal:
    """Classify the recommendations and keep execution behind a human gate."""
    actions = report.get("recommended_actions", [])
    ranks = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
    risk = max((item.get("risk", "LOW") for item in actions), key=lambda item: ranks.get(item, 1), default="LOW")
    if report.get("root_cause") and report["root_cause"].get("confidence") == "HIGH":
        rationale = "Strong evidence supports the diagnosis, but the proposed operational actions still need an authorized reviewer."
    elif report.get("root_cause"):
        rationale = "The diagnosis remains a hypothesis; verify its evidence before authorizing any operational action."
    else:
        rationale = "Evidence is insufficient for a corrective change; review the investigation and gather more data first."
    return DecisionProposal(
        risk=risk,
        actions=actions,
        rationale=rationale,
    )

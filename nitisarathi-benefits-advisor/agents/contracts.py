"""
Agent Contracts - Data structures for inter-agent communication

Defines standard interfaces for all agents in the NitiSarathi pipeline.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class AgentStatus(str, Enum):
    """Status returned by agent operations."""
    SUCCESS = "SUCCESS"
    MISSING_INFO = "MISSING_INFO"
    ERROR = "ERROR"


class Stage(str, Enum):
    """Pipeline stages for the benefits advisor workflow."""
    INTAKE = "INTAKE"
    SCHEME_RETRIEVAL = "SCHEME_RETRIEVAL"
    ELIGIBILITY = "ELIGIBILITY"
    STACKING = "STACKING"
    DOCUMENT = "DOCUMENT"
    EXPLANATION = "EXPLANATION"
    COMPLETE = "COMPLETE"


class IntakeStage(str, Enum):
    """Sub-stages within the Intake agent."""
    LANGUAGE = "LANGUAGE"
    LOCATION = "LOCATION"
    PRIMARY_MEMBER = "PRIMARY_MEMBER"
    OTHER_MEMBERS = "OTHER_MEMBERS"
    HOUSEHOLD = "HOUSEHOLD"
    COMPLETE = "COMPLETE"


@dataclass
class AgentResponse:
    """
    Standard response structure for all agents.

    Attributes:
        status: Operation result (SUCCESS, MISSING_INFO, ERROR)
        data: Output data from the agent
        required_fields: Fields still needed (if MISSING_INFO)
        message: Human-readable message (for user display or error info)
        next_question: Next question to ask user (for INTAKE agent)
    """
    status: AgentStatus
    data: Dict[str, Any] = field(default_factory=dict)
    required_fields: List[str] = field(default_factory=list)
    message: Optional[str] = None
    next_question: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "status": self.status.value,
            "data": self.data,
            "required_fields": self.required_fields,
            "message": self.message,
            "next_question": self.next_question,
        }

    @classmethod
    def success(cls, data: Dict[str, Any], message: Optional[str] = None) -> "AgentResponse":
        """Create a SUCCESS response."""
        return cls(status=AgentStatus.SUCCESS, data=data, message=message)

    @classmethod
    def missing_info(
        cls,
        required_fields: List[str],
        next_question: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> "AgentResponse":
        """Create a MISSING_INFO response."""
        return cls(
            status=AgentStatus.MISSING_INFO,
            data=data or {},
            required_fields=required_fields,
            next_question=next_question,
        )

    @classmethod
    def error(cls, message: str, data: Optional[Dict[str, Any]] = None) -> "AgentResponse":
        """Create an ERROR response."""
        return cls(status=AgentStatus.ERROR, data=data or {}, message=message)

    @property
    def reason(self) -> Optional[str]:
        """Alias for message (backward compatibility)."""
        return self.message


@dataclass
class ProfileData:
    """
    Family profile collected by the Intake agent.

    Matches the output format specified in the plan.
    """
    location: Dict[str, Any] = field(default_factory=lambda: {
        "state": None,
        "district": None,
        "is_rural": None,
    })
    family_members: List[Dict[str, Any]] = field(default_factory=list)
    household: Dict[str, Any] = field(default_factory=lambda: {
        "total_annual_income": None,
        "land_acres": None,
        "ration_card_type": None,
    })
    preferred_language: str = "en"

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "location": self.location,
            "family_members": self.family_members,
            "household": self.household,
            "preferred_language": self.preferred_language,
        }

    def has_required_fields(self) -> bool:
        """Check if all required fields are present."""
        # Required: state, district, at least 1 family member, income
        has_location = bool(self.location.get("state") and self.location.get("district"))
        has_member = len(self.family_members) >= 1
        has_income = self.household.get("total_annual_income") is not None
        return has_location and has_member and has_income

    def get_missing_required_fields(self) -> List[str]:
        """Get list of missing required fields."""
        missing = []
        if not self.location.get("state"):
            missing.append("state")
        if not self.location.get("district"):
            missing.append("district")
        if len(self.family_members) < 1:
            missing.append("primary_member")
        if self.household.get("total_annual_income") is None:
            missing.append("total_annual_income")
        return missing


@dataclass
class SchemeCandidate:
    """A scheme that may be eligible based on initial filtering."""
    scheme_id: str
    scheme_name: str
    category: str
    match_reason: str


@dataclass
class EligibleScheme:
    """A scheme with eligibility evaluation completed."""
    scheme_id: str
    scheme_name: str
    eligibility_score: float  # 0.0 to 1.0
    reasoning: str
    benefit_amount: int
    benefit_frequency: str
    documents_required: List[str]


@dataclass
class StackingResult:
    """Result of scheme conflict resolution and benefit calculation."""
    final_schemes: List[EligibleScheme]
    total_benefit: int
    conflicts_resolved: List[Dict[str, Any]]

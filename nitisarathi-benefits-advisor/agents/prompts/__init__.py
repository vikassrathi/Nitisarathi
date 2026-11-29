"""
Agent Prompts Package

Chain-of-thought prompts for all NitiSarathi agents.
"""

from agents.prompts.intake import (
    INTAKE_SYSTEM_PROMPT,
    INTAKE_EXTRACTION_PROMPT,
    INTAKE_QUESTIONS,
)
from agents.prompts.supervisor import SUPERVISOR_SYSTEM_PROMPT
from agents.prompts.eligibility import (
    ELIGIBILITY_SYSTEM_PROMPT,
    ELIGIBILITY_REASONING_PROMPT,
    build_eligibility_reasoning_prompt,
)

__all__ = [
    "INTAKE_SYSTEM_PROMPT",
    "INTAKE_EXTRACTION_PROMPT",
    "INTAKE_QUESTIONS",
    "SUPERVISOR_SYSTEM_PROMPT",
    "ELIGIBILITY_SYSTEM_PROMPT",
    "ELIGIBILITY_REASONING_PROMPT",
    "build_eligibility_reasoning_prompt",
]

"""
Supervisor Agent - LangGraph Orchestrator

Coordinates all agent nodes in the NitiSarathi pipeline:
INTAKE -> SCHEME_RETRIEVAL -> ELIGIBILITY -> STACKING -> DOCUMENT -> EXPLANATION -> COMPLETE
"""

import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from agents.contracts import AgentResponse, AgentStatus, IntakeStage, Stage
from agents.intake import IntakeAgent
from agents.scheme_retrieval import SchemeRetrievalAgent
from agents.eligibility import EligibilityAgent
from agents.stacking import StackingAgent
from agents.document import DocumentAgent
from agents.explanation import ExplanationAgent

logger = logging.getLogger(__name__)


class SupervisorState(TypedDict):
    """State managed by the Supervisor across the LangGraph pipeline."""
    # Session identification
    session_id: str

    # Pipeline stage
    stage: str  # Stage enum value: INTAKE, SCHEME_RETRIEVAL, etc.

    # Intake sub-stage
    intake_stage: str  # IntakeStage enum value: LANGUAGE, LOCATION, etc.

    # Profile data collected by Intake
    profile: Dict[str, Any]

    # Scheme processing results
    candidate_schemes: List[Dict[str, Any]]
    eligible_schemes: List[Dict[str, Any]]
    final_schemes: List[Dict[str, Any]]
    total_benefit: int

    # Near-miss schemes (for guidance on how to qualify)
    near_miss_schemes: List[Dict[str, Any]]
    alternate_schemes: List[Dict[str, Any]]

    # Stacking results
    conflicts_resolved: List[Dict[str, Any]]
    stacks_detected: List[Dict[str, Any]]
    benefit_breakdown: Dict[str, Any]
    application_plan: List[Dict[str, Any]]
    optimization_summary: Dict[str, Any]

    # Document and explanation results
    documents_required: List[Dict[str, Any]]
    explanation: Optional[str]
    roadmap_steps: List[str]

    # User interaction
    user_message: str
    language: str
    response: str
    next_question: Optional[str]
    last_asked_question: Optional[str]
    pending_fields: List[str]
    intake_progress: Dict[str, Any]

    # Error handling
    retry_count: Dict[str, int]
    error_message: Optional[str]

    # Conversation history
    conversation_history: List[Dict[str, str]]


def create_initial_state(session_id: str = None, language: str = "en") -> SupervisorState:
    """Create initial state for a new session."""
    return SupervisorState(
        session_id=session_id or str(uuid.uuid4()),
        stage=Stage.INTAKE.value,
        intake_stage=IntakeStage.LANGUAGE.value,
        profile={
            "location": {},
            "family_members": [],
            "household": {},
            "preferred_language": language
        },
        candidate_schemes=[],
        eligible_schemes=[],
        final_schemes=[],
        total_benefit=0,
        near_miss_schemes=[],
        alternate_schemes=[],
        conflicts_resolved=[],
        stacks_detected=[],
        benefit_breakdown={},
        application_plan=[],
        optimization_summary={},
        documents_required=[],
        explanation=None,
        roadmap_steps=[],
        user_message="",
        language=language,
        response="",
        next_question=None,
        last_asked_question=None,
        pending_fields=[],
        intake_progress={},
        retry_count={},
        error_message=None,
        conversation_history=[]
    )


class Supervisor:
    """
    LangGraph-based supervisor that orchestrates all agent nodes.

    Architecture:
                        +------------------+
                        |   Supervisor     |
                        +--------+---------+
                                 |
            +--------------------+--------------------+
            |          |         |         |         |
       +----v---+ +----v----+ +--v---+ +---v--+ +----v----+
       | Intake | | Scheme  | | Elig | | Stack| | Explain |
       | Node   | | Retrieval| | Node | | Node | |  Node   |
       +--------+ +---------+ +------+ +------+ +---------+
    """

    def __init__(self, session_store=None, scheme_store=None):
        """
        Initialize the Supervisor.

        Args:
            session_store: Optional session store for state persistence
                          (must have get_session and update_session methods)
            scheme_store: Optional SchemeStore for DynamoDB access
        """
        self.session_store = session_store
        self.intake_agent = IntakeAgent()
        self.scheme_retrieval_agent = SchemeRetrievalAgent(scheme_store=scheme_store)
        self.eligibility_agent = EligibilityAgent(max_retries=1)
        self.stacking_agent = StackingAgent()
        self.document_agent = DocumentAgent()
        self.explanation_agent = ExplanationAgent()
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state machine."""
        graph = StateGraph(SupervisorState)

        # Add nodes for each agent
        graph.add_node("route", self._route_node)
        graph.add_node("intake", self._intake_node)
        graph.add_node("scheme_retrieval", self._scheme_retrieval_node)
        graph.add_node("eligibility", self._eligibility_node)
        graph.add_node("stacking", self._stacking_node)
        graph.add_node("document", self._document_node)
        graph.add_node("explanation", self._explanation_node)
        graph.add_node("respond", self._respond_node)

        # Entry point is routing
        graph.add_edge(START, "route")

        # Conditional routing based on current stage
        graph.add_conditional_edges(
            "route",
            self._decide_next_node,
            {
                "intake": "intake",
                "scheme_retrieval": "scheme_retrieval",
                "eligibility": "eligibility",
                "stacking": "stacking",
                "document": "document",
                "explanation": "explanation",
                "respond": "respond",
                "end": END,
            }
        )

        # Each processing node goes back to route for next step
        graph.add_edge("intake", "route")
        graph.add_edge("scheme_retrieval", "route")
        graph.add_edge("eligibility", "route")
        graph.add_edge("stacking", "route")
        graph.add_edge("document", "route")
        graph.add_edge("explanation", "route")

        # Respond node ends the graph
        graph.add_edge("respond", END)

        return graph.compile()

    def _decide_next_node(self, state: SupervisorState) -> str:
        """
        Decide which node to route to based on current state.

        This implements the routing logic described in the supervisor prompt.
        """
        stage = state.get("stage", Stage.INTAKE.value)
        intake_stage = state.get("intake_stage", IntakeStage.LANGUAGE.value)
        error_message = state.get("error_message")

        logger.debug(f"Routing decision: stage={stage}, intake_stage={intake_stage}")

        # If there's an error, go to respond to report it
        if error_message:
            return "respond"

        # Route based on current stage
        if stage == Stage.INTAKE.value:
            # Check if intake is complete
            if intake_stage == IntakeStage.COMPLETE.value:
                # Advance to next stage
                return "scheme_retrieval"
            else:
                # Stay in intake - but if we have a response ready, send it
                if state.get("next_question"):
                    return "respond"
                return "intake"

        elif stage == Stage.SCHEME_RETRIEVAL.value:
            # Check if we have candidate schemes
            if state.get("candidate_schemes"):
                return "eligibility"
            return "scheme_retrieval"

        elif stage == Stage.ELIGIBILITY.value:
            # Check if eligibility is done
            if state.get("eligible_schemes"):
                return "stacking"
            return "eligibility"

        elif stage == Stage.STACKING.value:
            # Check if stacking is done
            if state.get("final_schemes"):
                return "document"
            return "stacking"

        elif stage == Stage.DOCUMENT.value:
            # The document node moves the stage to EXPLANATION when done.
            # (documents_required starts as [], so it can't signal completion.)
            return "document"

        elif stage == Stage.EXPLANATION.value:
            # Check if explanation is ready
            if state.get("explanation"):
                return "respond"
            return "explanation"

        elif stage == Stage.COMPLETE.value:
            return "respond"

        else:
            # Unknown stage, start from intake
            return "intake"

    def _route_node(self, state: SupervisorState) -> SupervisorState:
        """
        Route node - determines the next node to execute.
        This is mostly a pass-through that helps with state inspection.
        """
        logger.debug(f"Route node: stage={state.get('stage')}, intake_stage={state.get('intake_stage')}")
        return state

    def _intake_node(self, state: SupervisorState) -> SupervisorState:
        """
        Intake node - collects family profile through conversation.

        Uses the IntakeAgent with chain-of-thought prompting.
        """
        logger.info("Executing intake node")

        user_message = state.get("user_message", "")
        profile = state.get("profile", {})
        intake_stage = state.get("intake_stage", IntakeStage.LANGUAGE.value)
        language = state.get("language", "en")

        # Get retry count for current intake stage
        retry_counts = state.get("retry_count", {})
        current_retry = retry_counts.get(f"intake_{intake_stage}", 0)

        if user_message.lower().strip() in {"edit last answer", "edit", "change answer"}:
            new_state = dict(state)
            replay_question = state.get("last_asked_question") or state.get("next_question")
            if not replay_question:
                replay_question = self.intake_agent._question_for_stage(  # pylint: disable=protected-access
                    IntakeStage(state.get("intake_stage", intake_stage)),
                    state.get("language", language),
                )
            new_state["next_question"] = replay_question
            new_state["pending_fields"] = state.get("pending_fields", [])
            new_state["intake_progress"] = self._build_intake_progress(
                state.get("intake_stage", intake_stage),
                new_state["pending_fields"]
            )
            return SupervisorState(**new_state)

        # Process with intake agent
        response = self.intake_agent.process(
            user_message=user_message,
            profile=profile,
            intake_stage=intake_stage,
            language=language,
            retry_count=current_retry
        )

        # Update state based on response
        new_state = dict(state)

        if response.status == AgentStatus.SUCCESS:
            # Intake complete
            new_state["profile"] = response.data.get("profile", profile)
            new_state["intake_stage"] = IntakeStage.COMPLETE.value
            new_state["stage"] = Stage.SCHEME_RETRIEVAL.value
            new_state["next_question"] = None
            new_state["pending_fields"] = []
            new_state["intake_progress"] = self._build_intake_progress(
                IntakeStage.COMPLETE.value,
                []
            )
            logger.info("Intake complete, advancing to scheme retrieval")

        elif response.status == AgentStatus.MISSING_INFO:
            # Need more info
            new_state["profile"] = response.data.get("profile", profile)
            new_state["intake_stage"] = response.data.get("intake_stage", intake_stage)
            new_state["next_question"] = response.next_question
            new_state["pending_fields"] = response.required_fields or []
            new_state["language"] = response.data.get("profile", {}).get("preferred_language", language)
            new_state["intake_progress"] = self._build_intake_progress(
                new_state["intake_stage"],
                new_state["pending_fields"]
            )

            # Update retry count if stage changed
            if response.data.get("retry_count"):
                retry_counts[f"intake_{intake_stage}"] = response.data["retry_count"]
                new_state["retry_count"] = retry_counts

            logger.info(f"Intake needs more info: {response.required_fields}")

        else:
            # Error occurred
            new_state["error_message"] = response.message
            logger.error(f"Intake error: {response.message}")

        return SupervisorState(**new_state)

    def _build_intake_progress(self, intake_stage: str, pending_fields: List[str]) -> Dict[str, Any]:
        """Build user-facing intake progress metadata for frontend chips/progress."""
        stage_order = {
            IntakeStage.LANGUAGE.value: 1,
            IntakeStage.LOCATION.value: 2,
            IntakeStage.PRIMARY_MEMBER.value: 3,
            IntakeStage.OTHER_MEMBERS.value: 4,
            IntakeStage.HOUSEHOLD.value: 5,
            IntakeStage.COMPLETE.value: 6,
        }
        current_step = stage_order.get(intake_stage, 1)
        total_steps = 6
        return {
            "current_step": current_step,
            "total_steps": total_steps,
            "intake_stage": intake_stage,
            "pending_fields": pending_fields or [],
        }

    def _scheme_retrieval_node(self, state: SupervisorState) -> SupervisorState:
        """
        Scheme Retrieval node - filters schemes by state and family characteristics.

        Uses SchemeRetrievalAgent to load and filter schemes from DynamoDB.
        This is a deterministic node (NO LLM).
        """
        logger.info("Executing scheme retrieval node")

        new_state = dict(state)
        profile = state.get("profile", {})

        response = self.scheme_retrieval_agent.process(profile)

        if response.status == AgentStatus.SUCCESS:
            new_state["candidate_schemes"] = response.data.get("candidate_schemes", [])
            new_state["stage"] = Stage.ELIGIBILITY.value
            logger.info(
                f"Retrieved {len(new_state['candidate_schemes'])} schemes "
                f"(categories: {response.data.get('categories_matched', [])})"
            )
        elif response.status == AgentStatus.MISSING_INFO:
            # Missing state - should not happen if intake is complete
            new_state["error_message"] = response.message
            logger.warning(f"Scheme retrieval missing info: {response.required_fields}")
        else:
            new_state["error_message"] = response.message
            logger.error(f"Scheme retrieval failed: {response.message}")

        return SupervisorState(**new_state)

    def _eligibility_node(self, state: SupervisorState) -> SupervisorState:
        """
        Eligibility node - evaluates each candidate scheme against profile.

        Uses EligibilityAgent with deterministic rules + LLM for reasoning.
        """
        logger.info("Executing eligibility node")

        new_state = dict(state)

        try:
            profile = state.get("profile", {})
            candidate_schemes = state.get("candidate_schemes", [])
            language = state.get("language", "en")
            requested_category = profile.get("requested_category")

            # Use EligibilityAgent to evaluate all schemes
            response = self.eligibility_agent.process(
                profile=profile,
                candidate_schemes=candidate_schemes,
                language=language,
                requested_category=requested_category
            )

            if response.status == AgentStatus.SUCCESS:
                eligible_schemes = response.data.get("eligible_schemes", [])
                ineligible_schemes = response.data.get("ineligible_schemes", [])
                near_miss_schemes = response.data.get("near_miss_schemes", [])
                alternate_schemes = response.data.get("alternate_schemes", [])
                missing_fields = response.data.get("missing_fields", [])

                new_state["eligible_schemes"] = eligible_schemes
                new_state["near_miss_schemes"] = near_miss_schemes
                new_state["alternate_schemes"] = alternate_schemes
                new_state["stage"] = Stage.STACKING.value

                logger.info(
                    f"Eligibility complete: {len(eligible_schemes)} eligible, "
                    f"{len(ineligible_schemes)} ineligible, "
                    f"{len(near_miss_schemes)} near-miss"
                )

                # Log summary of eligible schemes
                for scheme in eligible_schemes[:3]:  # Log first 3
                    logger.info(
                        f"  Eligible: {scheme['scheme_id']} "
                        f"(score: {scheme['eligibility_score']}, "
                        f"qualifying: {scheme.get('qualifying_member_names', [])})"
                    )

                # Log near-miss schemes
                for nm in near_miss_schemes[:2]:
                    logger.info(
                        f"  Near-miss: {nm['scheme_id']} "
                        f"(score: {nm['near_miss_score']}, "
                        f"guidance: {nm.get('how_to_qualify', [])[:1]})"
                    )

            elif response.status == AgentStatus.MISSING_INFO:
                # Some fields missing but we can still proceed
                new_state["eligible_schemes"] = response.data.get("eligible_schemes", [])
                new_state["near_miss_schemes"] = response.data.get("near_miss_schemes", [])
                new_state["alternate_schemes"] = response.data.get("alternate_schemes", [])
                new_state["stage"] = Stage.STACKING.value
                logger.warning(f"Eligibility has missing fields: {response.data.get('missing_fields', [])}")

            else:
                new_state["error_message"] = response.message
                logger.error(f"Eligibility agent error: {response.message}")

        except Exception as e:
            logger.error(f"Eligibility error: {e}", exc_info=True)
            new_state["error_message"] = f"Failed to evaluate eligibility: {str(e)}"

        return SupervisorState(**new_state)

    def _stacking_node(self, state: SupervisorState) -> SupervisorState:
        """
        Stacking node - resolves conflicts and calculates total benefit.

        Uses StackingAgent for:
        - Per-member conflict resolution (highest eligibility_score wins)
        - Total annual benefit calculation
        - Stack detection with progress tracking

        This is a deterministic node (NO LLM).
        """
        logger.info("Executing stacking node")

        new_state = dict(state)

        try:
            eligible_schemes = state.get("eligible_schemes", [])
            profile = state.get("profile", {})

            # Use StackingAgent to process schemes
            response = self.stacking_agent.process(
                eligible_schemes=eligible_schemes,
                profile=profile
            )

            if response.status == AgentStatus.SUCCESS:
                data = response.data

                new_state["final_schemes"] = data.get("final_schemes", [])
                new_state["total_benefit"] = data.get("total_annual_benefit", 0)
                new_state["conflicts_resolved"] = data.get("conflicts_resolved", [])
                new_state["stacks_detected"] = data.get("stacks_detected", [])
                new_state["benefit_breakdown"] = data.get("benefit_breakdown", {})
                new_state["application_plan"] = data.get("application_plan", [])
                new_state["optimization_summary"] = data.get("optimization_summary", {})
                new_state["stage"] = Stage.DOCUMENT.value

                logger.info(
                    f"Stacking complete: {len(new_state['final_schemes'])} schemes, "
                    f"Rs. {new_state['total_benefit']:,} annual benefit, "
                    f"{len(new_state['conflicts_resolved'])} conflicts resolved, "
                    f"{len(new_state['stacks_detected'])} stacks detected"
                )

                # Log conflict resolutions
                for conflict in new_state["conflicts_resolved"]:
                    logger.info(
                        f"  Conflict: Removed {conflict['removed_scheme_id']} "
                        f"(kept {conflict['kept_scheme_id']}): {conflict['reason']}"
                    )

                # Log stack detections
                for stack in new_state["stacks_detected"]:
                    status = "COMPLETE" if stack["is_complete"] else f"{len(stack['matched_schemes'])}/{stack['total_in_stack']}"
                    logger.info(f"  Stack: {stack['stack_name']} [{status}]")

            else:
                new_state["error_message"] = response.message
                logger.error(f"Stacking agent error: {response.message}")

        except Exception as e:
            logger.error(f"Stacking error: {e}", exc_info=True)
            new_state["error_message"] = f"Failed to process scheme stacking: {str(e)}"

        return SupervisorState(**new_state)

    def _document_node(self, state: SupervisorState) -> SupervisorState:
        """
        Document node - consolidates required documents across schemes.

        Uses DocumentAgent for:
        - Document deduplication and normalization
        - Availability checking against user's documents
        - Priority-based checklist generation

        This is a deterministic node (NO LLM).
        """
        logger.info("Executing document node")

        new_state = dict(state)

        try:
            final_schemes = state.get("final_schemes", [])
            profile = state.get("profile", {})

            # Use DocumentAgent to process documents
            response = self.document_agent.process(
                final_schemes=final_schemes,
                profile=profile
            )

            if response.status == AgentStatus.SUCCESS:
                data = response.data

                new_state["documents_required"] = data.get("document_checklist", [])
                new_state["stage"] = Stage.EXPLANATION.value

                logger.info(
                    f"Document processing complete: "
                    f"{data.get('total_documents', 0)} total, "
                    f"{data.get('available_count', 0)} available, "
                    f"{data.get('missing_count', 0)} missing, "
                    f"readiness {data.get('readiness_score', 0):.0%}"
                )

                # Log missing documents
                for doc in data.get("documents_missing", [])[:3]:
                    logger.info(
                        f"  Missing: {doc.get('display_name')} "
                        f"(unlocks {doc.get('unlock_count', 0)} schemes)"
                    )

            else:
                new_state["error_message"] = response.message
                logger.error(f"Document agent error: {response.message}")

        except Exception as e:
            logger.error(f"Document processing error: {e}", exc_info=True)
            new_state["error_message"] = f"Failed to process documents: {str(e)}"

        return SupervisorState(**new_state)

    def _explanation_node(self, state: SupervisorState) -> SupervisorState:
        """
        Explanation node - generates human-friendly summary and roadmap.

        Uses ExplanationAgent for:
        - LLM-generated personalized summary
        - Step-by-step application roadmap
        - Benefit card for UI display
        - Near-miss guidance for requested categories

        This node uses LLM for natural language generation.
        """
        logger.info("Executing explanation node")

        new_state = dict(state)

        try:
            profile = state.get("profile", {})
            final_schemes = state.get("final_schemes", [])
            total_benefit = state.get("total_benefit", 0)
            documents_required = state.get("documents_required", [])
            conflicts_resolved = state.get("conflicts_resolved", [])
            stacks_detected = state.get("stacks_detected", [])
            near_miss_schemes = state.get("near_miss_schemes", [])
            application_plan = state.get("application_plan", [])
            optimization_summary = state.get("optimization_summary", {})
            benefit_breakdown = state.get("benefit_breakdown", {})

            # Use ExplanationAgent to generate explanation
            response = self.explanation_agent.process(
                profile=profile,
                final_schemes=final_schemes,
                total_benefit=total_benefit,
                documents_required=documents_required,
                conflicts_resolved=conflicts_resolved,
                stacks_detected=stacks_detected,
                near_miss_schemes=near_miss_schemes,
                application_plan=application_plan,
                optimization_summary=optimization_summary,
                benefit_breakdown=benefit_breakdown,
            )

            if response.status == AgentStatus.SUCCESS:
                data = response.data

                new_state["explanation"] = data.get("summary_text", "")
                new_state["roadmap_steps"] = data.get("roadmap_steps", [])
                new_state["stage"] = Stage.COMPLETE.value

                logger.info(
                    f"Explanation generated: {len(final_schemes)} schemes, "
                    f"{len(data.get('roadmap_steps', []))} roadmap steps, "
                    f"~{data.get('total_estimated_days', 0)} days total"
                )

            else:
                new_state["error_message"] = response.message
                logger.error(f"Explanation agent error: {response.message}")

        except Exception as e:
            logger.error(f"Explanation generation error: {e}", exc_info=True)
            new_state["error_message"] = f"Failed to generate explanation: {str(e)}"

        return SupervisorState(**new_state)

    def _handle_followup_question(self, state: SupervisorState) -> Optional[str]:
        """
        Handle follow-up questions after eligibility explanation is shown.

        Returns a response string if a follow-up is detected, None otherwise.
        """
        user_message = state.get("user_message", "").lower().strip()
        final_schemes = state.get("final_schemes", [])
        near_miss_schemes = state.get("near_miss_schemes", [])
        alternate_schemes = state.get("alternate_schemes", [])
        stacks_detected = state.get("stacks_detected", [])
        language = state.get("language", "en")

        # Patterns for asking about scheme names
        scheme_name_patterns = [
            "which scheme", "scheme name", "name of scheme", "list scheme",
            "tell me scheme", "what scheme", "konsa scheme", "scheme ka naam",
            "scheme batao", "schemes batao", "yojana ka naam", "yojana batao",
            "konsi yojana", "which yojana", "tell scheme"
        ]

        # Check if user is asking about scheme names
        is_scheme_query = any(pattern in user_message for pattern in scheme_name_patterns)

        # Patterns for asking about getting additional schemes
        more_scheme_patterns = [
            "more", "more?", "eligible in more", "more schemes", "any more",
            "how to qualify", "qualify for more", "what next", "next steps",
            "aur", "aur yojana", "aur kya", "aur kaise", "zyada scheme"
        ]
        is_more_query = any(pattern in user_message for pattern in more_scheme_patterns)

        if is_more_query:
            actionable_near_miss = []
            for nm in near_miss_schemes or []:
                name = nm.get("scheme_name") or nm.get("name")
                steps = [s for s in (nm.get("how_to_qualify") or []) if s]
                if name and steps:
                    actionable_near_miss.append((name, steps))

            partial_bundles = [s for s in (stacks_detected or []) if not s.get("is_complete")]

            if language == "hi":
                lines = ["आप और योजनाओं के लिए भी पात्र हो सकते हैं. अगले कदम:"]
                if partial_bundles:
                    for stack in partial_bundles[:2]:
                        lines.append(
                            f"- {stack.get('stack_name', 'Bundle')}: "
                            f"{len(stack.get('matched_schemes', []))}/{stack.get('total_in_stack', 0)} पूरा. "
                            f"{stack.get('unlock_hint', '')}".strip()
                        )
                for name, steps in actionable_near_miss[:3]:
                    lines.append(f"- {name}: {steps[0]}")
                if len(lines) == 1:
                    lines.append("- अभी आपके लिए उपलब्ध मुख्य योजनाएं पहले से सक्रिय हैं. CSC केंद्र पर दस्तावेज़ सत्यापन कराएँ.")
                return "\n".join(lines)

            lines = ["Great progress. Here is how you can become eligible for more schemes:"]
            if partial_bundles:
                for stack in partial_bundles[:2]:
                    lines.append(
                        f"- {stack.get('stack_name', 'Bundle')}: "
                        f"{len(stack.get('matched_schemes', []))}/{stack.get('total_in_stack', 0)} completed. "
                        f"{stack.get('unlock_hint', '')}".strip()
                    )
            for name, steps in actionable_near_miss[:3]:
                lines.append(f"- {name}: {steps[0]}")
            if len(lines) == 1:
                lines.append("- Your currently actionable schemes are already matched. Visit CSC/Panchayat for document verification to unlock more.")
            for alt in (alternate_schemes or [])[:3]:
                if alt.get("scheme_name") and alt.get("message"):
                    lines.append(f"- {alt['scheme_name']}: {alt['message']}")
            return "\n".join(lines)

        if not is_scheme_query or not final_schemes:
            return None

        # Build response with scheme names organized by member
        member_schemes: Dict[str, List[str]] = {}

        for scheme in final_schemes:
            scheme_name = scheme.get("scheme_name", scheme.get("scheme_id", "Unknown"))
            qualifying_members = scheme.get("qualifying_member_names", [])

            if qualifying_members:
                for member in qualifying_members:
                    if member not in member_schemes:
                        member_schemes[member] = []
                    member_schemes[member].append(scheme_name)
            else:
                # Family-level scheme
                if "Family" not in member_schemes:
                    member_schemes["Family"] = []
                member_schemes["Family"].append(scheme_name)

        # Format response based on language
        if language == "hi":
            response_lines = ["**आपके परिवार के लिए योग्य योजनाएं:**\n"]
            for member, schemes in member_schemes.items():
                response_lines.append(f"**{member}:**")
                for i, scheme in enumerate(schemes, 1):
                    response_lines.append(f"  {i}. {scheme}")
                response_lines.append("")
        else:
            response_lines = ["**Eligible schemes for your family:**\n"]
            for member, schemes in member_schemes.items():
                response_lines.append(f"**{member}:**")
                for i, scheme in enumerate(schemes, 1):
                    response_lines.append(f"  {i}. {scheme}")
                response_lines.append("")

        return "\n".join(response_lines)

    def _respond_node(self, state: SupervisorState) -> SupervisorState:
        """
        Respond node - prepares final response to user.
        """
        logger.info("Executing respond node")

        new_state = dict(state)
        stage = state.get("stage", Stage.INTAKE.value)

        # Check for errors
        if state.get("error_message"):
            new_state["response"] = f"An error occurred: {state['error_message']}"
            return SupervisorState(**new_state)

        # Handle follow-up questions in COMPLETE stage
        if stage == Stage.COMPLETE.value:
            followup_response = self._handle_followup_question(state)
            if followup_response:
                new_state["response"] = followup_response
                # Add to conversation history
                history = list(state.get("conversation_history", []))
                if state.get("user_message"):
                    history.append({"role": "user", "content": state["user_message"]})
                history.append({"role": "assistant", "content": followup_response})
                new_state["conversation_history"] = history
                return SupervisorState(**new_state)

        # Generate response based on stage
        if stage == Stage.INTAKE.value:
            # Return the next question
            new_state["response"] = state.get("next_question", "")
            if new_state.get("response"):
                new_state["last_asked_question"] = new_state["response"]

        elif stage == Stage.COMPLETE.value:
            # Return the final explanation
            new_state["response"] = state.get("explanation", "Processing complete.")

        else:
            # Processing stages - return progress message
            new_state["response"] = f"Processing... (Stage: {stage})"

        # Add to conversation history
        history = list(state.get("conversation_history", []))
        if state.get("user_message"):
            history.append({"role": "user", "content": state["user_message"]})
        if new_state.get("response"):
            history.append({"role": "assistant", "content": new_state["response"]})
        new_state["conversation_history"] = history

        return SupervisorState(**new_state)

    def orchestrate(
        self,
        session_id: str,
        user_message: str,
        language: str = "en"
    ) -> Dict[str, Any]:
        """
        Main entry point for processing user messages.

        Args:
            session_id: Session identifier
            user_message: User's input message
            language: Preferred language (en, hi, mr)

        Returns:
            Response dict with 'response' text and state info
        """
        logger.info(f"Orchestrating session {session_id}")

        # Load existing state or create new
        state = None
        if self.session_store:
            state = self.session_store.get_session(session_id)

        if not state:
            state = create_initial_state(session_id, language)
        else:
            # Ensure state has all required fields
            initial = create_initial_state(session_id, language)
            # Deep merge profile to preserve transient fields like _followup_member_index
            if 'profile' in state and state['profile']:
                merged_profile = {**initial.get('profile', {}), **state['profile']}
                state['profile'] = merged_profile
            state = SupervisorState(**{**initial, **state})

        # Update with new message
        state["user_message"] = user_message
        state["language"] = language
        # Clear previous response state to ensure fresh processing
        state["next_question"] = None
        state["response"] = ""
        state["error_message"] = None

        # Run the graph
        try:
            result = self.graph.invoke(state)
        except Exception as e:
            logger.error(f"Graph execution error: {e}")
            result = dict(state)
            result["response"] = f"An error occurred: {str(e)}"
            result["error_message"] = str(e)

        # Derive response contract fields for API consumers
        stage = result.get("stage", Stage.INTAKE.value)
        has_error = bool(result.get("error_message"))
        status = "ERROR" if has_error else ("COMPLETE" if stage == Stage.COMPLETE.value else "PENDING")
        progress_map = {
            Stage.INTAKE.value: 20,
            Stage.SCHEME_RETRIEVAL.value: 40,
            Stage.ELIGIBILITY.value: 60,
            Stage.STACKING.value: 75,
            Stage.DOCUMENT.value: 90,
            Stage.EXPLANATION.value: 95,
            Stage.COMPLETE.value: 100,
        }
        result["status"] = status
        result["is_complete"] = status == "COMPLETE"
        result["progress"] = progress_map.get(stage, 0)
        if "pending_fields" not in result:
            result["pending_fields"] = []
        if "intake_progress" not in result:
            result["intake_progress"] = self._build_intake_progress(
                result.get("intake_stage", IntakeStage.LANGUAGE.value),
                result.get("pending_fields", [])
            )

        # Save state
        if self.session_store:
            self.session_store.update_session(session_id, dict(result))

        # Return response
        return {
            "session_id": session_id,
            "status": result.get("status", "PENDING"),
            "is_complete": result.get("is_complete", False),
            "response": result.get("response", ""),
            "stage": result.get("stage"),
            "progress": result.get("progress", 0),
            "pending_fields": result.get("pending_fields", []),
            "intake_progress": result.get("intake_progress", {}),
            "intake_stage": result.get("intake_stage"),
            "profile": result.get("profile"),
            "final_schemes": result.get("final_schemes"),
            "total_benefit": result.get("total_benefit"),
            "documents_required": result.get("documents_required"),
            "roadmap_steps": result.get("roadmap_steps"),
            "conflicts_resolved": result.get("conflicts_resolved"),
            "stacks_detected": result.get("stacks_detected"),
            "near_miss_schemes": result.get("near_miss_schemes"),
            "alternate_schemes": result.get("alternate_schemes"),
            "benefit_breakdown": result.get("benefit_breakdown"),
            "application_plan": result.get("application_plan"),
            "optimization_summary": result.get("optimization_summary"),
            "explanation": result.get("explanation"),
        }

    def start_session(self, session_id: str = None, language: str = "en") -> Dict[str, Any]:
        """
        Start a new session and return the initial question.

        Args:
            session_id: Optional session ID (generated if not provided)
            language: Initial language preference

        Returns:
            Response with session_id and initial question
        """
        if not session_id:
            session_id = str(uuid.uuid4())

        # Create initial state
        state = create_initial_state(session_id, language)

        # Get initial question from intake agent
        response = self.intake_agent.get_initial_question(language)

        state["next_question"] = response.next_question
        state["response"] = response.next_question

        # Save state
        if self.session_store:
            self.session_store.update_session(session_id, dict(state))

        return {
            "session_id": session_id,
            "response": response.next_question,
            "stage": Stage.INTAKE.value,
            "intake_stage": IntakeStage.LANGUAGE.value,
        }


def create_supervisor(session_store=None, scheme_store=None) -> Supervisor:
    """
    Factory function to create a Supervisor instance.

    Args:
        session_store: Optional session store for persistence
        scheme_store: Optional SchemeStore for DynamoDB scheme access

    Returns:
        Configured Supervisor instance
    """
    return Supervisor(session_store=session_store, scheme_store=scheme_store)

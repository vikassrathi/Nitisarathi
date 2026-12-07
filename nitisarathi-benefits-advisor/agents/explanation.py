"""
Explanation Agent - Generates human-friendly summaries and roadmaps.

Creates personalized explanations using LLM, including:
- Summary text with benefit overview
- Step-by-step application roadmap
- Benefit card data for display

Uses LLM for natural language generation.
"""

import logging
import re
from typing import Any, Dict, List, Optional

from agents.contracts import AgentResponse
from utils.llm import invoke_llm

logger = logging.getLogger(__name__)

# Default time estimates for roadmap steps
DEFAULT_ESTIMATES = {
    "document_collection": 7,  # days
    "application_submission": 14,  # days
    "processing_time": 30,  # days
}


def _drop_incomplete_tail(text: str) -> str:
    """Remove a dangling last line (e.g. a lone "8" when output was cut off)."""
    lines = (text or "").rstrip().split("\n")
    while lines and re.fullmatch(r"\s*(\d+[.)]?|[-•*])?\s*", lines[-1]):
        lines.pop()
    if lines and not re.search(r"[.!?।:)\]\"'”]\s*$", lines[-1]):
        lines.pop()  # cut mid-sentence
    return "\n".join(lines).rstrip()


class ExplanationAgent:
    """
    Agent for generating human-friendly explanations and roadmaps.

    Responsibilities:
    1. Generate personalized summary text using LLM
    2. Create step-by-step application roadmap
    3. Generate benefit card data for UI display
    4. Include conflict resolution and stack progress info
    """

    def __init__(self):
        """Initialize ExplanationAgent."""
        pass

    def _safe_amount(self, value: Any) -> int:
        """Return an integer amount that is safe for currency formatting."""
        try:
            if value is None:
                return 0
            return int(float(value))
        except (TypeError, ValueError):
            return 0

    def _filter_near_miss_schemes(self, near_miss_schemes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Keep only near-miss entries with valid scheme name and specific actionable guidance."""
        filtered = []
        for nm in near_miss_schemes or []:
            scheme_name = nm.get("scheme_name")
            if not scheme_name:
                continue
            steps = [s for s in (nm.get("how_to_qualify") or []) if s and "Contact your nearest CSC center" not in s]
            if not steps:
                continue
            cleaned = dict(nm)
            cleaned["how_to_qualify"] = steps
            filtered.append(cleaned)
        return filtered

    def _generate_summary_text(
        self,
        profile: Dict[str, Any],
        final_schemes: List[Dict[str, Any]],
        total_benefit: int,
        conflicts_resolved: List[Dict[str, Any]],
        stacks_detected: List[Dict[str, Any]],
        near_miss_schemes: List[Dict[str, Any]] = None,
        optimization_summary: Optional[Dict[str, Any]] = None,
        benefit_breakdown: Optional[Dict[str, Any]] = None,
        language: str = "hi"
    ) -> str:
        """
        Generate personalized summary text using LLM.

        Args:
            profile: User profile
            final_schemes: List of final schemes
            total_benefit: Total annual benefit amount
            conflicts_resolved: List of resolved conflicts
            stacks_detected: List of detected stacks
            language: Output language

        Returns:
            Summary text
        """
        try:
            # Build context
            location = profile.get("location", {})
            members = profile.get("family_members", [])
            state = location.get("state", "")
            district = location.get("district", "")

            # Get head of household name
            head_name = "आपका परिवार" if language == "hi" else "Your family"
            for member in members:
                if member.get("relationship") == "self":
                    head_name = member.get("name", head_name)
                    break

            # Build scheme list with application details
            scheme_details = []
            scheme_app_details = []
            for scheme in final_schemes[:5]:
                short_name = scheme.get("scheme_name", scheme.get("scheme_id", ""))
                full_name = (scheme.get("name_hi") if language == "hi" else None) or scheme.get("full_name", "")
                # Format: "प्रधानमंत्री जन आरोग्य योजना (PM-JAY)": the full name first, acronym in brackets
                name = f"{full_name} ({short_name})" if full_name else short_name
                amount = self._safe_amount(scheme.get("benefit_amount", 0))
                frequency = scheme.get("benefit_frequency", "yearly")
                qualifying = scheme.get("qualifying_member_names", [])
                kind = scheme.get("benefit_type", "")
                if kind in ("insurance", "health_insurance", "life_insurance", "accident_insurance") or "insurance" in kind:
                    detail = f"- {name}: insurance COVER of Rs. {amount:,} (not cash; paid only on claim)"
                elif "loan" in kind or "credit" in kind:
                    detail = f"- {name}: LOAN access up to Rs. {amount:,} (not cash)"
                else:
                    detail = f"- {name}: Rs. {amount:,} ({frequency})"
                if qualifying:
                    detail += f" [for: {', '.join(qualifying[:2])}]"
                scheme_details.append(detail)

                # Build application details
                app_info = scheme.get("application", {})
                offline_office = ((app_info.get("offline_office_hi") if language == "hi" else None)
                                  or app_info.get("offline_office", "CSC Center or Panchayat office"))
                portal = app_info.get("portal", "")
                app_detail = f"- {short_name}: Apply at {offline_office}"
                if portal:
                    app_detail += f" or online at {portal}"
                scheme_app_details.append(app_detail)

            schemes_text = "\n".join(scheme_details)
            scheme_app_text = "\n".join(scheme_app_details)

            # Build conflict info
            conflict_text = ""
            if conflicts_resolved:
                conflict_text = f"\n\nNote: {len(conflicts_resolved)} scheme conflict(s) were resolved. "
                for conflict in conflicts_resolved[:2]:
                    conflict_text += f"'{conflict.get('removed_scheme_name')}' was replaced by '{conflict.get('kept_scheme_name')}' (higher eligibility). "

            # Build stack info
            stack_text = ""
            complete_stacks = [s for s in stacks_detected if s.get("is_complete")]
            partial_stacks = [s for s in stacks_detected if not s.get("is_complete")]

            if complete_stacks:
                stack_names = ", ".join(s.get("stack_name", "") for s in complete_stacks[:2])
                stack_text += f"\n\nYou have complete benefit bundles: {stack_names}!"

            if False:  # partial bundles carry internal scheme ids; not useful to read aloud
                for stack in partial_stacks[:1]:
                    progress = f"{len(stack.get('matched_schemes', []))}/{stack.get('total_in_stack', 0)}"
                    hint = stack.get("unlock_hint", "")
                    stack_text += f"\n\nPartial bundle '{stack.get('stack_name')}' ({progress}). {hint}"

            # Language instruction
            lang_instruction = {
                "hi": ("Write EVERYTHING in simple, correct Hindi (Devanagari script), including the section headings. "
                       "Do not use English words or Latin script, except an acronym in brackets after the full Hindi "
                       "scheme name, e.g. 'प्रधानमंत्री जन आरोग्य योजना (PM-JAY)'. Numbers may stay as digits. "
                       "Be warm and encouraging. Use familiar terms like 'सरकारी योजना', 'लाभ', 'राशि'."),
                "mr": "Write in simple Marathi using Devanagari script. Be warm and encouraging.",
                "en": "Write in simple English that a rural user can understand. Be warm and encouraging."
            }.get(language, "Write in simple Hindi using Devanagari script.")

            # Build near-miss guidance section if user requested a specific category
            near_miss_text = ""
            meaningful_near_miss = self._filter_near_miss_schemes(near_miss_schemes or [])
            if meaningful_near_miss:
                near_miss_text = "\n\nNEAR-MISS SCHEMES (user requested this category but didn't qualify):\n"
                for nm in meaningful_near_miss[:3]:  # Limit to top 3
                    guidance = "; ".join(nm.get("how_to_qualify", [])[:2])
                    near_miss_text += f"- {nm['scheme_name']}: {guidance}\n"

            optimization_text = ""
            if optimization_summary:
                optimization_text += (
                    "\n\nOPTIMIZATION SUMMARY:\n"
                    f"- Selected schemes: {optimization_summary.get('selected_count', 0)}\n"
                    f"- Dropped alternatives: {optimization_summary.get('dropped_count', 0)}\n"
                )
            if benefit_breakdown:
                optimization_text += (
                    f"- Monthly recurring cash: Rs. {int(benefit_breakdown.get('monthly_cash', 0)):,}/month (Rs. {int(benefit_breakdown.get('annual_cash', 0)):,}/yr)\n"
                    f"- One-time grants & capital subsidies: Rs. {int(benefit_breakdown.get('one_time', 0)):,}\n"
                    f"- Monthly pension after age 60: Rs. {int(benefit_breakdown.get('future_pension_monthly', 0)):,}/month (Rs. {int(benefit_breakdown.get('future_pension_annual', 0)):,}/yr)\n"
                    f"- Estimated lifetime direct benefit (cash + subsidies + pension): Rs. {int(benefit_breakdown.get('estimated_lifetime_benefit', 0)):,}\n"
                    f"- Insurance cover (not cash): Rs. {int(benefit_breakdown.get('insurance_cover', 0)):,}\n"
                    f"- Loan access (credit, not free cash): Rs. {int(benefit_breakdown.get('loan_access', 0)):,}\n"
                )

            headings, example_name = {
                "hi": (("मुख्य योजनाएँ", "आगे क्या करें", "और योजनाओं के लिए पात्र कैसे बनें"),
                       "प्रधानमंत्री जन आरोग्य योजना (PM-JAY)"),
                "mr": (("मुख्य योजना", "पुढे काय करावे", "आणखी योजनांसाठी पात्र कसे व्हावे"),
                       "प्रधानमंत्री जन आरोग्य योजना (PM-JAY)"),
            }.get(language, (("KEY SCHEMES", "WHAT TO DO NEXT", "HOW TO QUALIFY FOR MORE SCHEMES"),
                             "Pradhan Mantri Jan Arogya Yojana (PM-JAY)"))

            prompt = f"""Generate a warm, personalized eligibility summary for {head_name} ji.

Location: {district}, {state}
Family / Team size: {len(members)}
Direct Grants, Subsidies & Cash Total: Rs. {total_benefit:,} (ALWAYS keep recurring yearly cash, one-time grants/subsidies, and loans/insurance cover clearly separated)

Eligible Schemes:
{schemes_text}
{conflict_text}
{stack_text}
{optimization_text}

SCHEME APPLICATION DETAILS:
{scheme_app_text}
{near_miss_text}

{lang_instruction}

ADVICE RULES:
- Only give practical, legitimate advice: e.g. "if your income reaches X you can qualify", getting land recorded in
  your name, a document, a bank account, joining a self-help group. Never suggest lowering income, changing age or
  caste, or splitting/re-registering land just to qualify (that is misrepresentation).
- No emojis. Never show internal ids such as "WOMEN-001" or "HEALTH-002".
- Insurance cover and loan access are NOT cash in hand: never call them yearly money.
- Only state facts given above; do not invent what a scheme does.

IMPORTANT FORMATTING RULES:
- Do NOT use markdown symbols like ** or __ or #
- Use plain text formatting only
- For emphasis, use ALL CAPS or quotes instead

Format (in user's preferred language):
1. Start with a warm one-line opener in the user's selected language, followed IMMEDIATELY by clear bullet points (one bullet per benefit type that has > 0 amount) explicitly naming WHICH eligible schemes provide each:
   - Monthly benefit (Rs./month & Rs./year) — via [Scheme names]
   - One-time subsidies & grants (Rs.) — via [Scheme names]
   - Monthly pension after 60 (Rs./month) — via [Scheme names]
   - Estimated lifetime direct benefit (Rs.) — via [top direct schemes]
   - Eligible loans (up to Rs.) — via [Loan scheme names]
   - Insurance cover (Rs.) — via [Insurance/cover scheme names]
2. Add one clear sentence on current completed benefits that can be used right away, if any.
3. {headings[0]} section - list each scheme with:
   - Full name first, acronym in brackets: "{example_name}"
   - Benefit amount and who qualifies
   - One-line description

4. {headings[1]} section - This is CRITICAL. Generate specific, actionable steps:
   a) "Visit the nearest Common Service Centre (CSC) or Panchayat office"
   b) "Bring these documents: Aadhaar card, ration card, bank passbook, family details"
   c) For each scheme, specify:
      - Scheme name
      - Where to apply (CSC/specific office)
      - What to tell the officer (e.g., "Ask the officer to activate PM-JAY for you")
   d) "IMPORTANT: Always collect an acknowledgement receipt for your application"
   e) "Keep the receipt safe for tracking your application status"

Example {headings[1]} format (translate into the user's language):
"{headings[1]}:
1. Visit the nearest Common Service Centre (CSC) or Gram Panchayat office
2. Bring your Aadhaar card, ration card, bank passbook, and family member details
3. For PM-JAY: Ask the officer to check your eligibility and activate your health card
4. For PMAY-G: Request the officer to submit your housing scheme application
5. IMPORTANT: Collect acknowledgement receipts for each application
6. Keep receipts safe - use them to track your application status"

5. If there are near-miss schemes, add a section:
   "{headings[2]}:"
   - List the specific steps needed for each near-miss scheme

6. End with an encouraging close in the same language.

Keep it 150-200 words (it may be read aloud), warm, clear, and highly actionable. Always finish the last sentence."""

            # Try LLM with retry logic
            summary = None
            for attempt in range(2):
                try:
                    summary = _drop_incomplete_tail(invoke_llm(prompt, max_tokens=1200, temperature=0.4))
                    if summary and len(summary) > 50:  # Valid response
                        break
                except Exception as e:
                    logger.warning(f"LLM attempt {attempt + 1} failed: {e}")

            if summary:
                return summary

            # LLM failed after retries, use fallback
            raise ValueError("LLM failed to generate summary after retries")

        except Exception as e:
            logger.error(f"Failed to generate summary: {e}")
            # Fallback summary with scheme names
            schemes_summary = "; ".join(
                f"{(s.get('name_hi') if language == 'hi' else None) or s.get('full_name', '')} ({s.get('scheme_name')})"
                for s in final_schemes[:3]
            )

            # Include near-miss guidance in fallback
            near_miss_fallback = ""
            meaningful_near_miss = self._filter_near_miss_schemes(near_miss_schemes or [])
            if meaningful_near_miss:
                near_miss_fallback = " और योजनाओं के लिए: " if language == "hi" else " HOW TO QUALIFY FOR MORE: "
                for nm in meaningful_near_miss[:2]:
                    guidance = ", ".join(nm.get("how_to_qualify", [])[:1])
                    near_miss_fallback += f"{nm['scheme_name']}: {guidance}. "

            bb = benefit_breakdown or {}
            monthly = int(bb.get("monthly_cash", 0))
            recurring = int(bb.get("annual_cash", 0))
            one_time = int(bb.get("one_time", 0))
            cover = int(bb.get("insurance_cover", 0))
            loans = int(bb.get("loan_access", 0))
            future_pen_mo = int(bb.get("future_pension_monthly", 0))
            future_pen = int(bb.get("future_pension_annual", 0))
            lifetime = int(bb.get("estimated_lifetime_benefit", 0))
            direct_tot = int(bb.get("direct_total", total_benefit))
            overall_tot = int(bb.get("total_package", direct_tot + cover + loans))
            contribs = bb.get("contributors") or {}

            def _attrib(key: str, amt_key: str, sfx: str = "", limit: int = 4) -> str:
                items = contribs.get(key) or []
                out = []
                for it in items[:limit]:
                    nm = (it.get("name_hi") if language == "hi" else None) or it.get("scheme_name") or it.get("scheme_id")
                    val = int(it.get(amt_key) or 0)
                    out.append(f"{nm} (Rs. {val:,}{sfx})" if val > 0 else str(nm))
                if len(items) > limit:
                    more = len(items) - limit
                    out.append(f"+{more} अन्य" if language == "hi" else f"+{more} more")
                return ", ".join(out)

            if language == "hi":
                bullets = []
                if recurring:
                    bullets.append(f"• मासिक लाभ: Rs. {monthly:,}/माह (Rs. {recurring:,}/साल) — {_attrib('monthly', 'amount_monthly', '/माह')}")
                if one_time:
                    bullets.append(f"• एकमुश्त सब्सिडी व अनुदान: Rs. {one_time:,} — {_attrib('one_time', 'amount')}")
                if future_pen_mo:
                    bullets.append(f"• 60+ मासिक पेंशन: Rs. {future_pen_mo:,}/माह (Rs. {future_pen:,}/साल) — {_attrib('future_pension', 'amount_monthly', '/माह')}")
                if lifetime:
                    bullets.append(f"• अनुमानित आजीवन सीधा लाभ: Rs. {lifetime:,} — {_attrib('lifetime', 'amount', limit=3)}")
                if loans:
                    bullets.append(f"• पात्र लोन सीमा: Rs. {loans:,} तक — {_attrib('loans', 'amount')}")
                if cover:
                    bullets.append(f"• बीमा कवर: Rs. {cover:,} — {_attrib('insurance', 'amount')}")
                detail = "\n".join(bullets)
                return f"नमस्ते {head_name} जी! आप {len(final_schemes)} योजनाओं के लिए पात्र हैं:\n{detail}\n(कुल पात्र सहायता: Rs. {overall_tot:,})।{near_miss_fallback}"
            if language == "mr":
                bullets = []
                if recurring:
                    bullets.append(f"• मासिक रोख: Rs. {monthly:,}/महिना (Rs. {recurring:,}/वर्ष) — {_attrib('monthly', 'amount_monthly', '/महिना')}")
                if one_time:
                    bullets.append(f"• एकवेळ अनुदान/सबसिडी: Rs. {one_time:,} — {_attrib('one_time', 'amount')}")
                if future_pen_mo:
                    bullets.append(f"• 60+ पेन्शन: Rs. {future_pen_mo:,}/महिना — {_attrib('future_pension', 'amount_monthly', '/महिना')}")
                if lifetime:
                    bullets.append(f"• अंदाजे आयुष्यभराचा लाभ: Rs. {lifetime:,} — {_attrib('lifetime', 'amount', limit=3)}")
                if loans:
                    bullets.append(f"• कर्ज पात्रता: Rs. {loans:,} पर्यंत — {_attrib('loans', 'amount')}")
                if cover:
                    bullets.append(f"• विमा संरक्षण: Rs. {cover:,} — {_attrib('insurance', 'amount')}")
                detail = "\n".join(bullets)
                return f"नमस्कार {head_name} जी! तुम्ही {len(final_schemes)} योजनांसाठी पात्र आहात:\n{detail}\n(एकूण पात्र सहाय्य: Rs. {overall_tot:,}).{near_miss_fallback}"
            bullets = []
            if recurring:
                bullets.append(f"• Monthly benefit: Rs. {monthly:,}/month (Rs. {recurring:,}/yr) — via {_attrib('monthly', 'amount_monthly', '/mo')}")
            if one_time:
                bullets.append(f"• One-time subsidies & grants: Rs. {one_time:,} — via {_attrib('one_time', 'amount')}")
            if future_pen_mo:
                bullets.append(f"• Monthly pension (60+): Rs. {future_pen_mo:,}/month (Rs. {future_pen:,}/yr) — via {_attrib('future_pension', 'amount_monthly', '/mo')}")
            if lifetime:
                bullets.append(f"• Est. lifetime direct benefit: Rs. {lifetime:,} — via {_attrib('lifetime', 'amount', limit=3)}")
            if loans:
                bullets.append(f"• Eligible loans: up to Rs. {loans:,} — via {_attrib('loans', 'amount')}")
            if cover:
                bullets.append(f"• Insurance cover: Rs. {cover:,} — via {_attrib('insurance', 'amount')}")
            detail = "\n".join(bullets)
            return f"Namaste {head_name} ji! You are eligible for {len(final_schemes)} schemes:\n{detail}\n(Overall eligible package: Rs. {overall_tot:,}).{near_miss_fallback}"

    def _generate_roadmap_steps(
        self,
        final_schemes: List[Dict[str, Any]],
        documents_required: List[Dict[str, Any]],
        profile: Dict[str, Any],
        application_plan: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Generate step-by-step roadmap for applications.

        Args:
            final_schemes: List of final schemes
            documents_required: List of required documents
            profile: User profile

        Returns:
            List of roadmap steps
        """
        steps = []
        step_num = 1

        # Step 1: Document collection (if any missing)
        missing_docs = [d for d in documents_required if d.get("status") == "missing"]
        if missing_docs:
            doc_names = [d.get("name", d.get("doc_type", "")) for d in missing_docs[:5]]
            steps.append({
                "step_number": step_num,
                "title": "Collect Missing Documents",
                "title_hi": "ज़रूरी दस्तावेज़ जुटाएँ",
                "description": f"Gather: {', '.join(doc_names)}",
                "description_hi": f"ये दस्तावेज़ जुटाएँ: {', '.join(doc_names)}",
                "documents": [d.get("doc_type") for d in missing_docs],
                "estimated_days": DEFAULT_ESTIMATES["document_collection"],
                "status": "pending",
                "action_type": "document_collection"
            })
            step_num += 1

        # Steps for each scheme application
        plan_by_scheme = {p.get("scheme_id"): p for p in (application_plan or [])}
        for scheme in final_schemes:
            scheme_id = scheme.get("scheme_id", "")
            scheme_name = scheme.get("scheme_name", scheme_id)
            benefit_amount = scheme.get("benefit_amount", 0)
            benefit_frequency = scheme.get("benefit_frequency", "yearly")
            qualifying_members = scheme.get("qualifying_member_names", [])

            # Determine applicant
            applicant = qualifying_members[0] if qualifying_members else "Head of Household"
            plan = plan_by_scheme.get(scheme_id, {})

            steps.append({
                "step_number": step_num,
                "title": f"Apply for {scheme_name}",
                "title_hi": f"{scheme.get('name_hi') or scheme_name} ({scheme_name}) के लिए आवेदन करें",
                "description_hi": f"{scheme.get('name_hi') or scheme_name} का आवेदन जमा करें",
                "visit_office_hi": (scheme.get("application") or {}).get("offline_office_hi"),
                "scheme_id": scheme_id,
                "scheme_name": scheme_name,
                "description": f"Submit application for {scheme_name}",
                "benefit_amount": benefit_amount,
                "benefit_frequency": benefit_frequency,
                "applicant": applicant,
                "application_mode": "Online/CSC Center",
                "visit_office": plan.get("visit_office", "Nearest CSC / Panchayat office"),
                "apply_online": plan.get("apply_online"),
                "required_documents": plan.get("required_documents", []),
                "estimated_days": DEFAULT_ESTIMATES["application_submission"],
                "status": "pending",
                "action_type": "application"
            })
            step_num += 1

        # Final step: Track applications
        if final_schemes:
            steps.append({
                "step_number": step_num,
                "title": "Track Application Status",
                "title_hi": "आवेदन की स्थिति देखते रहें",
                "description": "Monitor all application statuses and follow up if needed",
                "description_hi": "हर आवेदन की रसीद संभालकर रखें और उसकी स्थिति पता करते रहें; ज़रूरत हो तो दफ़्तर जाकर पूछें",
                "estimated_days": DEFAULT_ESTIMATES["processing_time"],
                "status": "pending",
                "action_type": "tracking"
            })

        return steps

    def _generate_benefit_card(
        self,
        profile: Dict[str, Any],
        final_schemes: List[Dict[str, Any]],
        total_benefit: int,
        stacks_detected: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Generate benefit card data for UI display.

        Args:
            profile: User profile
            final_schemes: List of final schemes
            total_benefit: Total annual benefit
            stacks_detected: List of detected stacks

        Returns:
            Benefit card dictionary
        """
        location = profile.get("location", {})
        members = profile.get("family_members", [])

        # Find head of household
        head_name = "Household"
        for member in members:
            if member.get("relationship") == "self":
                head_name = member.get("name", "Household")
                break

        # Build scheme list
        scheme_list = []
        for scheme in final_schemes:
            scheme_list.append({
                "scheme_id": scheme.get("scheme_id"),
                "name": scheme.get("scheme_name", scheme.get("scheme_id")),
                "full_name": scheme.get("full_name", ""),
                "benefit_amount": scheme.get("benefit_amount", 0),
                "benefit_frequency": scheme.get("benefit_frequency", "yearly"),
                "qualifying_members": scheme.get("qualifying_member_names", []),
            })

        # Count complete stacks
        complete_stacks = [s for s in stacks_detected if s.get("is_complete")]

        return {
            "beneficiary_name": head_name,
            "location": f"{location.get('district', '')}, {location.get('state', '')}",
            "family_size": len(members),
            "schemes_count": len(final_schemes),
            "total_annual_benefit": total_benefit,
            "schemes": scheme_list,
            "complete_bundles": len(complete_stacks),
            "bundle_names": [s.get("stack_name") for s in complete_stacks],
        }

    def process(
        self,
        profile: Dict[str, Any],
        final_schemes: List[Dict[str, Any]],
        total_benefit: int,
        documents_required: List[Dict[str, Any]] = None,
        conflicts_resolved: List[Dict[str, Any]] = None,
        stacks_detected: List[Dict[str, Any]] = None,
        near_miss_schemes: List[Dict[str, Any]] = None,
        application_plan: List[Dict[str, Any]] = None,
        optimization_summary: Dict[str, Any] = None,
        benefit_breakdown: Dict[str, Any] = None
    ) -> AgentResponse:
        """
        Generate explanation, roadmap, and benefit card.

        Args:
            profile: User profile
            final_schemes: List of final schemes from StackingAgent
            total_benefit: Total annual benefit amount
            documents_required: List of required documents from DocumentAgent
            conflicts_resolved: List of resolved conflicts from StackingAgent
            stacks_detected: List of detected stacks from StackingAgent

        Returns:
            AgentResponse with summary_text, roadmap_steps, benefit_card
        """
        try:
            documents_required = documents_required or []
            conflicts_resolved = conflicts_resolved or []
            stacks_detected = stacks_detected or []
            near_miss_schemes = self._filter_near_miss_schemes(near_miss_schemes or [])

            language = profile.get("preferred_language", "hi")

            if not final_schemes:
                # Even with no eligible schemes, show near-miss guidance if available
                near_miss_guidance = ""
                if near_miss_schemes:
                    near_miss_guidance = " However, here's how you can qualify: "
                    for nm in near_miss_schemes[:2]:
                        guidance = ", ".join(nm.get("how_to_qualify", [])[:1])
                        near_miss_guidance += f"{nm['scheme_name']}: {guidance}. "

                if language == "hi":
                    summary = f"क्षमा करें, आपके प्रोफ़ाइल के आधार पर कोई पात्र योजनाएं नहीं मिलीं।{near_miss_guidance}"
                elif language == "mr":
                    summary = f"माफ करा, तुमच्या प्रोफाइलनुसार सध्या कोणत्याही योजना पात्र ठरत नाहीत.{near_miss_guidance}"
                else:
                    summary = f"Sorry, no eligible schemes found based on your profile.{near_miss_guidance}"

                return AgentResponse.success(
                    data={
                        "summary_text": summary,
                        "roadmap_steps": [],
                        "benefit_card": {
                            "beneficiary_name": "",
                            "schemes_count": 0,
                            "total_annual_benefit": 0,
                            "schemes": []
                        },
                        "near_miss_schemes": near_miss_schemes,
                        "language": language
                    },
                    message="No schemes to explain"
                )

            # Step 1: Generate summary text with LLM
            summary_text = self._generate_summary_text(
                profile=profile,
                final_schemes=final_schemes,
                total_benefit=total_benefit,
                conflicts_resolved=conflicts_resolved,
                stacks_detected=stacks_detected,
                near_miss_schemes=near_miss_schemes,
                optimization_summary=optimization_summary,
                benefit_breakdown=benefit_breakdown,
                language=language
            )

            # Step 2: Generate roadmap steps
            roadmap_steps = self._generate_roadmap_steps(
                final_schemes=final_schemes,
                documents_required=documents_required,
                profile=profile,
                application_plan=application_plan,
            )

            # Step 3: Generate benefit card
            benefit_card = self._generate_benefit_card(
                profile=profile,
                final_schemes=final_schemes,
                total_benefit=total_benefit,
                stacks_detected=stacks_detected
            )

            # Calculate total estimated days
            total_days = sum(step.get("estimated_days", 0) for step in roadmap_steps)

            logger.info(
                f"Explanation generated: {len(final_schemes)} schemes, "
                f"{len(roadmap_steps)} roadmap steps, ~{total_days} days total"
            )

            return AgentResponse.success(
                data={
                    "summary_text": summary_text,
                    "roadmap_steps": roadmap_steps,
                    "benefit_card": benefit_card,
                    "total_estimated_days": total_days,
                    "application_plan": application_plan or [],
                    "optimization_summary": optimization_summary or {},
                    "benefit_breakdown": benefit_breakdown or {},
                    "language": language
                },
                message=f"Generated explanation for {len(final_schemes)} schemes"
            )

        except Exception as e:
            logger.error(f"Explanation generation error: {e}", exc_info=True)
            return AgentResponse.error(f"Explanation generation failed: {str(e)}")

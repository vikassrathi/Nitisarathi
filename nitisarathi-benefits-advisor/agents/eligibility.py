"""
Eligibility Agent - Evaluates scheme eligibility for family profiles.

Combines deterministic rule evaluation with LLM reasoning for human-readable explanations.
Part of the NitiSarathi multi-agent pipeline.
"""

import logging
import os
from collections import Counter
from typing import Any, Dict, List, Optional

from agents.contracts import AgentResponse
from agents.eligibility_engine import (
    SchemeEvaluationResult,
    evaluate_scheme_eligibility,
)
from agents.reasons import approval_conditions, scheme_reasons
from agents.prompts.eligibility import (
    ELIGIBILITY_SYSTEM_PROMPT,
    build_eligibility_reasoning_prompt,
)
from utils.llm import invoke_with_json_output

logger = logging.getLogger(__name__)


STEPS_HI = {
    "income": "परिवार की सालाना आय {amount} तक पहुँचने पर आप पात्र हो सकते हैं",
    "land": "तहसील कार्यालय में ज़मीन का रिकॉर्ड (नामांतरण / खतौनी) अपने नाम पर करवाएँ",
    "bank": "बैंक खाता खुलवाएँ (प्रधानमंत्री जन धन: शून्य बैलेंस, किसी भी बैंक या बैंक मित्र पर)",
    "dpiit": "startupindia.gov.in पर निःशुल्क DPIIT स्टार्टअप मान्यता प्राप्त करें",
    "udyam": "udyamregistration.gov.in पर निःशुल्क उद्यम (Udyam) MSME पंजीकरण कराएँ",
    "entity": "इस योजना के लिए कंपनी को Pvt Ltd / LLP के रूप में पंजीकृत करें",
}


def _practical_step_hi(rule: Any) -> Optional[str]:
    """Hindi version of _practical_step."""
    if not isinstance(rule, dict) or not rule.get("field"):
        return None
    field, op, value = rule["field"], rule.get("operator"), rule.get("value")
    if field == "household.total_annual_income" and op in (">", ">=") and value:
        return STEPS_HI["income"].format(amount=f"₹{int(value):,}")
    if field in ("household.land_acres", "household.assets.land_acres") and op in (">", ">=") and not value:
        return STEPS_HI["land"]
    if field == "household.has_bank_account" and value is True:
        return STEPS_HI["bank"]
    if field == "startup.dpiit_registered" and value is True:
        return STEPS_HI["dpiit"]
    if field == "startup.udyam_registered" and value is True:
        return STEPS_HI["udyam"]
    if field == "startup.entity_type":
        return STEPS_HI["entity"]
    return None


def _practical_step(rule: Any) -> Optional[str]:
    """
    A practical step that would meet a failed rule, or None when there is none to suggest.
    Direction matters: "income must reach X" is advice; "income must be below X" is not.
    """
    if not isinstance(rule, dict) or not rule.get("field"):
        return None  # OR groups etc.: no single clear step
    field, op, value = rule["field"], rule.get("operator"), rule.get("value")
    if field == "household.total_annual_income" and op in (">", ">=") and value:
        return f"If your family's yearly income reaches Rs {int(value):,}, you can qualify"
    if field in ("household.land_acres", "household.assets.land_acres") and op in (">", ">=") and not value:
        return "Get your land record (mutation / khatauni) in your own name at the Tehsil office"
    if field == "household.has_bank_account" and value is True:
        return "Open a bank account (PM Jan Dhan: zero balance, at any bank or Bank Mitra)"
    if field == "startup.dpiit_registered" and value is True:
        return "Register for free DPIIT Startup recognition on startupindia.gov.in"
    if field == "startup.udyam_registered" and value is True:
        return "Register for free Udyam MSME certificate on udyamregistration.gov.in"
    if field == "startup.entity_type":
        return "Incorporate your venture as a Private Limited / LLP entity"
    return None  # income limits, age, caste, family situation, location: nothing honest to suggest


class EligibilityAgent:
    """
    Evaluates candidate schemes against user profiles.

    Uses deterministic rule evaluation for eligibility checks,
    then LLM for human-readable reasoning on eligible schemes.
    """

    def __init__(self, max_retries: int = 1):
        """
        Initialize EligibilityAgent.

        Args:
            max_retries: Number of LLM retries on failure (default: 1)
        """
        self.max_retries = max_retries

    def process(
        self,
        profile: Dict[str, Any],
        candidate_schemes: List[Dict[str, Any]],
        language: str = "en",
        requested_category: Optional[str] = None
    ) -> AgentResponse:
        """
        Evaluate eligibility for all candidate schemes.

        Flow:
        1. Validate inputs
        2. Evaluate each scheme deterministically
        3. Aggregate missing fields across schemes
        4. If critical fields missing, return MISSING_INFO
        5. For eligible schemes, generate LLM reasoning
        6. Return results sorted by eligibility score

        Args:
            profile: Family profile with location, family_members, household
            candidate_schemes: List of scheme dicts from SchemeRetrievalAgent
            language: Language code for reasoning (currently only "en" supported)

        Returns:
            AgentResponse with eligible_schemes, ineligible_schemes, missing_fields
        """
        self._language = language
        try:
            # Step 1: Validate inputs
            if not profile:
                return AgentResponse.error("Profile is required")

            if not candidate_schemes:
                return AgentResponse.success(
                    data={
                        "eligible_schemes": [],
                        "ineligible_schemes": [],
                        "missing_fields": []
                    },
                    message="No candidate schemes to evaluate"
                )

            # Step 2: Evaluate all schemes
            evaluation_results: List[SchemeEvaluationResult] = []
            all_missing_fields: List[str] = []

            for scheme in candidate_schemes:
                result = evaluate_scheme_eligibility(scheme, profile)
                evaluation_results.append(result)
                all_missing_fields.extend(result.missing_fields)

            # Step 3: Aggregate and prioritize missing fields
            field_counts = Counter(all_missing_fields)
            prioritized_missing = [
                field for field, _ in field_counts.most_common()
            ]

            # Step 4: Check if missing fields would flip any schemes
            # For now, if any scheme has missing fields, we continue evaluation
            # but note the missing fields in the response

            # Step 5: Separate eligible and ineligible schemes
            eligible_results = [r for r in evaluation_results if r.is_eligible]
            ineligible_results = [r for r in evaluation_results if not r.is_eligible]

            # Sort eligible by score (highest first)
            eligible_results.sort(key=lambda r: r.eligibility_score, reverse=True)

            # Step 6: Build eligible schemes output with scheme details
            eligible_schemes = []
            for result in eligible_results:
                # Find the original scheme to get benefit/documents/application
                scheme = self._find_scheme(candidate_schemes, result.scheme_id)
                benefit = scheme.get("benefit", {}) if scheme else {}
                docs = scheme.get("documents_required", []) if scheme else []
                application = scheme.get("application", {}) if scheme else {}

                benefit_amount = self._resolve_benefit_amount(benefit, profile, result)

                eligible_schemes.append({
                    "scheme_id": result.scheme_id,
                    "scheme_name": result.scheme_name,
                    "full_name": scheme.get("full_name", "") if scheme else "",
                    "name_hi": scheme.get("name_hi", "") if scheme else "",
                    "ministry": scheme.get("ministry", "") if scheme else "",
                    "ministry_hi": scheme.get("ministry_hi", "") if scheme else "",
                    "category": scheme.get("category", "") if scheme else "",
                    "track": scheme.get("track", "family") if scheme else "family",
                    "provider_type": scheme.get("provider_type", "government") if scheme else "government",
                    "sectors": scheme.get("sectors", []) if scheme else [],
                    "official_pdf": scheme.get("official_pdf") if scheme else None,
                    "priority_rank": scheme.get("priority_rank", 50) if scheme else 50,
                    "exclusive_category": scheme.get("exclusive_category") if scheme else None,
                    "eligibility_score": round(result.eligibility_score, 2),
                    "qualifying_members": result.qualifying_members,
                    "qualifying_member_names": result.qualifying_member_names,
                    "reasoning": "",  # Will be filled by LLM
                    "benefit_amount": benefit_amount,
                    "benefit_frequency": benefit.get("frequency", ""),
                    "benefit_type": benefit.get("type", ""),
                    "benefit_description": benefit.get("description", ""),
                    "benefit_description_hi": benefit.get("description_hi", ""),
                    "source_url": scheme.get("source_url", "") if scheme else "",
                    "documents_required": docs,
                    "benefit": benefit,  # Full benefit info for LLM prompt
                    "application": application,  # Application details for next steps
                })

            # Step 7: Build ineligible schemes output
            ineligible_schemes = []
            for result in ineligible_results:
                reason = self._build_ineligibility_reason(result)
                ineligible_schemes.append({
                    "scheme_id": result.scheme_id,
                    "scheme_name": result.scheme_name,
                    "reason": reason,
                    "missing_fields": result.missing_fields,
                })

            # Step 8: Per-scheme reasoning. Rule-based by default (instant); the LLM
            # version is opt-in because it adds several seconds per family.
            if eligible_schemes:
                if os.getenv("LLM_SCHEME_REASONING", "").lower() == "true":
                    reasoning_map = self._generate_reasoning_batch(profile, eligible_schemes)
                else:
                    reasoning_map = {}
                    for s in eligible_schemes:
                        original = self._find_scheme(candidate_schemes, s["scheme_id"]) or {}
                        s["reasons"] = scheme_reasons(original, profile, s.get("qualifying_members"), language)
                        s["approval_conditions"] = approval_conditions(original, language)
                        reasoning_map[s["scheme_id"]] = "; ".join(s["reasons"])
                # Update eligible schemes with reasoning & approval conditions
                for scheme in eligible_schemes:
                    if "approval_conditions" not in scheme:
                        original = self._find_scheme(candidate_schemes, scheme["scheme_id"]) or {}
                        scheme["approval_conditions"] = approval_conditions(original, language)
                    scheme["reasoning"] = reasoning_map.get(
                        scheme["scheme_id"], ""
                    )

            # Step 9: Calculate near-miss schemes (requested category first, then overall)
            near_miss_schemes = []
            req_category = requested_category or profile.get("requested_category")
            if ineligible_results:
                for result in ineligible_results:
                    scheme = self._find_scheme(candidate_schemes, result.scheme_id)
                    if not scheme:
                        continue
                    near_miss = self._calculate_near_miss(scheme, result, req_category)
                    if near_miss:
                        near_miss_schemes.append(near_miss)

                # Sort by closeness first, then potential benefit.
                near_miss_schemes.sort(
                    key=lambda x: (x["near_miss_score"], x.get("benefit_amount", 0)),
                    reverse=True
                )
                near_miss_schemes = near_miss_schemes[:8]
                logger.info(
                    f"Calculated {len(near_miss_schemes)} near-miss schemes"
                    + (f" for requested category: {req_category}" if req_category else " across categories")
                )

            alternates = self._build_alternatives(
                requested_category=req_category,
                eligible_schemes=eligible_schemes,
                near_miss_schemes=near_miss_schemes,
            )

            # Clean up internal fields from output
            for scheme in eligible_schemes:
                scheme.pop("benefit", None)  # Remove full benefit used for prompt

            return AgentResponse.success(
                data={
                    "eligible_schemes": eligible_schemes,
                    "ineligible_schemes": ineligible_schemes,
                    "near_miss_schemes": near_miss_schemes,
                    "alternate_schemes": alternates,
                    "missing_fields": prioritized_missing,
                    "evaluation_summary": {
                        "total_evaluated": len(candidate_schemes),
                        "eligible_count": len(eligible_schemes),
                        "ineligible_count": len(ineligible_schemes),
                        "near_miss_count": len(near_miss_schemes),
                        "schemes_with_missing_fields": sum(
                            1 for r in evaluation_results if r.missing_fields
                        )
                    }
                },
                message=f"Evaluated {len(candidate_schemes)} schemes: "
                        f"{len(eligible_schemes)} eligible, {len(ineligible_schemes)} ineligible"
            )

        except Exception as e:
            logger.error(f"Eligibility evaluation failed: {e}", exc_info=True)
            return AgentResponse.error(f"Eligibility evaluation failed: {str(e)}")

    def _resolve_benefit_amount(
        self,
        benefit: Dict[str, Any],
        profile: Dict[str, Any],
        result: SchemeEvaluationResult
    ) -> float:
        """
        Pick one rupee amount for a scheme. Uses benefit.amount when present,
        otherwise the variant that fits the family (rural/urban, age band,
        plain area), falling back to the conservative minimum.
        """
        def num(value):
            try:
                return float(value) if value is not None else None
            except (TypeError, ValueError):
                return None

        if num(benefit.get("amount")) is not None:
            return num(benefit.get("amount"))

        location = profile.get("location", {}) or {}
        is_rural = location.get("is_rural")
        if is_rural is None:
            is_rural = location.get("rural_urban") != "urban"
        members = profile.get("family_members", []) or []
        ages = [members[i].get("age") or 0 for i in result.qualifying_members if i < len(members)]

        candidates = []
        if is_rural:
            candidates.append("amount_rural")
        else:
            candidates.append("amount_urban")
        if ages and max(ages) >= 80:
            candidates.append("amount_80_plus")
        candidates += ["amount_60_79", "amount_plain", "amount_first_child", "amount_class9", "amount_min", "amount_max"]
        for key in candidates:
            if num(benefit.get(key)) is not None:
                return num(benefit.get(key))
        return 0.0

    def _find_scheme(
        self,
        schemes: List[Dict[str, Any]],
        scheme_id: str
    ) -> Optional[Dict[str, Any]]:
        """Find scheme by ID in list."""
        for scheme in schemes:
            if scheme.get("scheme_id") == scheme_id:
                return scheme
        return None

    def _build_ineligibility_reason(self, result: SchemeEvaluationResult) -> str:
        """Build human-readable reason for ineligibility."""
        reasons = []

        if result.exclusion_triggered:
            exclusion_names = {
                "receiving_other_pension": "already receiving another pension",
                "remarried": "applicant has remarried",
                "income_tax_payer": "household pays income tax",
                "government_employee": "family member is government employee",
                "institutional_land_holder": "institutional land holder",
                "former_minister": "former minister in family",
                "pension_above_10000": "pension amount exceeds Rs 10,000",
            }
            reason = exclusion_names.get(
                result.exclusion_triggered,
                result.exclusion_triggered
            )
            reasons.append(f"Excluded: {reason}")

        if result.failed_hard_rules:
            for rule in result.failed_hard_rules[:3]:  # Limit to 3 reasons
                field = rule.get("field", "").split(".")[-1]
                operator = rule.get("operator", "")
                value = rule.get("value", rule.get("contains", ""))

                if operator == "in":
                    reasons.append(f"{field} not in {value}")
                elif operator == "==":
                    reasons.append(f"{field} is not {value}")
                elif operator == ">=":
                    reasons.append(f"{field} below {value}")
                elif operator == "<=":
                    reasons.append(f"{field} above {value}")
                elif operator == ">":
                    reasons.append(f"{field} not greater than {value}")
                elif operator == "<":
                    reasons.append(f"{field} not less than {value}")
                else:
                    reasons.append(f"{field} check failed")

        if result.missing_fields:
            reasons.append(f"Missing: {', '.join(result.missing_fields[:3])}")

        if not result.qualifying_members and not result.missing_fields:
            reasons.append("No family member meets all criteria")

        return "; ".join(reasons) if reasons else "Does not meet eligibility criteria"

    def _generate_reasoning_batch(
        self,
        profile: Dict[str, Any],
        eligible_schemes: List[Dict[str, Any]]
    ) -> Dict[str, str]:
        """
        Generate reasoning for all eligible schemes in a single LLM call.

        Args:
            profile: Family profile
            eligible_schemes: List of eligible scheme dicts

        Returns:
            Dict mapping scheme_id to reasoning string
        """
        if not eligible_schemes:
            return {}

        prompt = build_eligibility_reasoning_prompt(profile, eligible_schemes)

        # Try with retries
        for attempt in range(self.max_retries + 1):
            try:
                result = invoke_with_json_output(
                    prompt=prompt,
                    max_tokens=2048,
                    temperature=0.3,
                    system_prompt=ELIGIBILITY_SYSTEM_PROMPT
                )

                # Validate result is a dict with string values
                if isinstance(result, dict):
                    return {
                        k: str(v) for k, v in result.items()
                        if isinstance(k, str)
                    }

                logger.warning(f"LLM returned non-dict result: {type(result)}")

            except Exception as e:
                logger.warning(
                    f"LLM reasoning attempt {attempt + 1} failed: {e}"
                )
                if attempt < self.max_retries:
                    continue

        # All retries failed - return empty reasoning
        logger.warning("All LLM reasoning attempts failed, returning without reasoning")
        return {}

    def _calculate_near_miss(
        self,
        scheme: Dict,
        evaluation: SchemeEvaluationResult,
        requested_category: Optional[str]
    ) -> Optional[Dict]:
        """
        Calculate near-miss info for schemes user didn't qualify for.

        Args:
            scheme: The scheme dict
            evaluation: Evaluation result for the scheme
            requested_category: User's requested category (housing, education, etc.)

        Returns:
            Near-miss dict with guidance, or None if not applicable
        """
        # Get scheme category
        # Some gaps are not actionable advice (e.g. "close your bank account")
        if scheme.get("suggest_as_near_miss") is False:
            return None
        # Only practical, legitimate advice: every missing condition must be one the family can
        # actually meet (earn more, register land in their name, open a bank account).
        # Never "lower your income", change age/caste, or split land just to qualify.
        practical_steps = [_practical_step(r) for r in evaluation.failed_hard_rules]
        if not practical_steps or any(step is None for step in practical_steps):
            return None

        scheme_category = scheme.get("category", "").lower()

        category_match = (not requested_category) or (scheme_category == requested_category)

        # Calculate how close (passed hard rules / total hard rules)
        passed = len(evaluation.passed_hard_rules)
        total = passed + len(evaluation.failed_hard_rules)
        near_miss_score = passed / total if total > 0 else 0

        # Keep strict threshold for requested category, softer threshold for cross-category alternates.
        threshold = 0.5 if category_match else 0.7
        if near_miss_score < threshold:
            return None

        # How to qualify: the practical steps worked out above
        if getattr(self, "_language", "en") == "hi":
            practical_steps = [_practical_step_hi(r) or step for r, step in zip(evaluation.failed_hard_rules, practical_steps)]
        how_to_qualify = list(dict.fromkeys(practical_steps))
        meaningful_steps = how_to_qualify

        # Do not surface near-miss when we have no specific actionable guidance
        if not meaningful_steps:
            return None

        scheme_name = scheme.get("scheme_name") or scheme.get("name") or scheme.get("full_name") or scheme.get("scheme_id")
        raw_docs = scheme.get("documents_required", []) or []
        required_documents = []
        for doc in raw_docs:
            if isinstance(doc, str):
                required_documents.append(doc)
            elif isinstance(doc, dict):
                required_documents.append(doc.get("name") or doc.get("display_name") or doc.get("doc_type"))
        required_documents = [d for d in required_documents if d]
        application = scheme.get("application", {}) or {}

        raw_benefit_amount = scheme.get("benefit_amount")
        if raw_benefit_amount is None:
            raw_benefit_amount = (scheme.get("benefit", {}) or {}).get("amount", 0)
        try:
            benefit_amount = float(raw_benefit_amount) if raw_benefit_amount is not None else 0.0
        except (TypeError, ValueError):
            benefit_amount = 0.0

        lifecycle_note = self._build_lifecycle_note(evaluation)

        return {
            "scheme_id": scheme.get("scheme_id"),
            "scheme_name": scheme_name,
            "full_name": scheme.get("full_name"),
            "near_miss_score": round(near_miss_score, 2),
            "failed_rules": evaluation.failed_hard_rules,
            "how_to_qualify": meaningful_steps,
            "required_documents": required_documents,
            "visit_office": (application.get("offline_office_hi") if getattr(self, "_language", "en") == "hi" else None)
                            or application.get("offline_office", "Nearest CSC / Gram Panchayat office"),
            "name_hi": scheme.get("name_hi", ""),
            "apply_online": application.get("portal"),
            "category": scheme_category,
            "benefit_amount": benefit_amount,
            "category_match": category_match,
            "lifecycle_note": lifecycle_note,
        }

    def _build_lifecycle_note(self, evaluation: SchemeEvaluationResult) -> Optional[str]:
        """Infer future-eligibility timeline from failed hard rules."""
        for rule in evaluation.failed_hard_rules:
            field = (rule.get("field") or "").lower()
            operator = rule.get("operator")
            value = rule.get("value")
            if "age" in field and operator in {">=", ">"} and value is not None:
                return f"May become eligible after meeting age threshold ({value}+ years)."
            if "income" in field and operator in {"<=", "<"} and value is not None:
                try:
                    limit_text = f"Rs {int(float(value)):,}"
                except (TypeError, ValueError):
                    limit_text = str(value)
                return f"Eligible once household income falls within scheme limit (up to {limit_text})."
        return None

    def _build_alternatives(
        self,
        requested_category: Optional[str],
        eligible_schemes: List[Dict[str, Any]],
        near_miss_schemes: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Build concise alternate recommendations for additional coverage."""
        options: List[Dict[str, Any]] = []
        requested_category = (requested_category or "").lower().strip()

        # 1) Immediate alternates from already eligible schemes in requested category.
        for scheme in eligible_schemes:
            cat = (scheme.get("category") or "").lower()
            if requested_category and cat != requested_category:
                continue
            options.append({
                "type": "eligible_now",
                "scheme_id": scheme.get("scheme_id"),
                "scheme_name": scheme.get("scheme_name"),
                "category": cat,
                "message": "Already eligible and can be applied immediately.",
            })

        # 2) Near-miss alternates for expansion.
        for nm in near_miss_schemes:
            options.append({
                "type": "near_miss",
                "scheme_id": nm.get("scheme_id"),
                "scheme_name": nm.get("scheme_name"),
                "category": nm.get("category"),
                "message": (nm.get("how_to_qualify") or ["Complete pending criteria"])[0],
            })

        # Deduplicate by scheme_id and keep top 6.
        dedup: Dict[str, Dict[str, Any]] = {}
        for opt in options:
            sid = opt.get("scheme_id")
            if sid and sid not in dedup:
                dedup[sid] = opt

        result = list(dedup.values())[:6]
        return result

    def _rule_to_key(self, rule: Dict[str, Any]) -> str:
        """Convert a hard-rule dict to a stable key string for guidance mapping."""
        if not isinstance(rule, dict):
            return str(rule)

        field = rule.get("field", "")
        if field:
            return field

        if "contains" in rule:
            return f"contains:{rule.get('contains')}"

        return "unknown_rule"

    def _generate_qualification_steps(
        self,
        scheme: Dict,
        failed_rules: List[str]
    ) -> List[str]:
        """
        Generate actionable steps to become eligible.

        Args:
            scheme: The scheme dict
            failed_rules: List of rule names that failed

        Returns:
            List of actionable guidance strings
        """
        steps = []

        # Map common rule failures to guidance
        guidance_map = {
            "ration_card_type": "Get a BPL or Antyodaya ration card from your Tehsil office",
            "location.rural_urban": "This scheme is for specific areas only (rural/urban)",
            "location.is_rural": "This scheme is for rural areas only",
            "income": "Your income exceeds the limit. Consider schemes with higher income thresholds",
            "total_annual_income": "Your income exceeds the limit for this scheme",
            "housing_type": "You need to be homeless or living in kutcha/semi-pucca house",
            "land_owned": "Land ownership requirement not met",
            "land_acres": "Land requirement not met for this scheme",
            "age": "Age requirement not met for this scheme",
            "gender": "This scheme is for a specific gender",
            "occupation": "This scheme is for a specific occupation type",
            "caste_category": "This scheme is for specific caste categories (SC/ST/OBC)",
        }

        for rule in failed_rules:
            rule_lower = rule.lower()
            matched = False
            for key, guidance in guidance_map.items():
                if key in rule_lower:
                    if guidance not in steps:  # Avoid duplicates
                        steps.append(guidance)
                    matched = True
                    break

            if not matched:
                # Generic guidance for unmatched rules
                clean_rule = rule.replace("_", " ").replace(".", " ")
                generic_msg = f"Check {clean_rule} requirement"
                if generic_msg not in steps:
                    steps.append(generic_msg)

        return steps if steps else ["Contact your nearest CSC center for guidance"]

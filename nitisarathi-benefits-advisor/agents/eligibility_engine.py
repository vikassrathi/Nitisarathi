"""
Eligibility Engine - Deterministic rule evaluator for scheme eligibility.

Evaluates hard rules, soft rules, and exclusions without LLM.
Tracks qualifying family members for member-based schemes.
"""

import logging
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class RuleOperator(str, Enum):
    """Operators for eligibility rule evaluation."""
    EQ = "=="
    NE = "!="
    GT = ">"
    GE = ">="
    LT = "<"
    LE = "<="
    IN = "in"
    NOT_IN = "not_in"
    EXISTS = "exists"
    NOT_EXISTS = "not_exists"
    CONTAINS = "contains"


# Mapping from exclusion names to profile field paths and check logic
EXCLUSION_FIELD_MAP = {
    "receiving_other_pension": ("member.receiving_pension", "==", True),
    "remarried": ("member.is_remarried", "==", True),
    "income_tax_payer": ("household.is_income_tax_payer", "==", True),
    "government_employee": ("member.is_govt_employee", "==", True),
    "institutional_land_holder": ("household.is_institutional_land", "==", True),
    "former_minister": ("member.is_former_minister", "==", True),
    "pension_above_10000": ("household.pension_amount", ">", 10000),
}


@dataclass
class RuleResult:
    """Result of evaluating a single rule."""
    passed: bool
    rule: Dict[str, Any]
    actual_value: Any = None
    missing_field: Optional[str] = None


@dataclass
class MemberEvaluationResult:
    """Result of evaluating all member rules for a single family member."""
    member_index: int
    member_name: str
    all_rules_passed: bool
    rule_results: List[RuleResult] = field(default_factory=list)
    missing_fields: List[str] = field(default_factory=list)


@dataclass
class SchemeEvaluationResult:
    """Complete result of evaluating a scheme against a profile."""
    scheme_id: str
    scheme_name: str
    is_eligible: bool
    eligibility_score: float  # 0.0 to 1.0 based on soft rules
    qualifying_members: List[int]  # Indices of qualifying family members
    qualifying_member_names: List[str]
    failed_hard_rules: List[Dict[str, Any]]
    passed_hard_rules: List[Dict[str, Any]]
    soft_rules_results: List[Tuple[Dict[str, Any], bool]]  # (rule, passed)
    exclusion_triggered: Optional[str] = None
    missing_fields: List[str] = field(default_factory=list)


def normalize_profile_for_rules(profile: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize intake profile into canonical fields expected by scheme rules.

    Canonical mappings:
    - household.land_acres -> household.assets.land_acres
    - household.housing_type -> household.assets.housing_type
    - location.is_rural -> location.rural_urban
    """
    normalized = deepcopy(profile or {})
    household = normalized.setdefault("household", {})
    location = normalized.setdefault("location", {})

    assets = household.get("assets")
    if not isinstance(assets, dict):
        assets = {}
        household["assets"] = assets

    if assets.get("land_acres") is None and household.get("land_acres") is not None:
        assets["land_acres"] = household.get("land_acres")

    if assets.get("housing_type") is None and household.get("housing_type"):
        assets["housing_type"] = household.get("housing_type")

    if household.get("is_income_tax_payer") is None and (household.get("total_annual_income") or 0) > 1200000:
        # Pure agricultural income is tax-exempt under Section 10(1), unless a member has taxable non-farm earnings
        agri_occs = {"farmer", "agricultural_laborer", "tenant_farmer", "sharecropper"}
        taxable_occs = {"employed", "self_employed", "faculty", "teacher", "journalist"}
        members = normalized.get("family_members") or []
        has_agri = any((m.get("occupation") or "").lower() in agri_occs for m in members)
        has_taxable = any((m.get("occupation") or "").lower() in taxable_occs for m in members)
        if not has_agri or has_taxable:
            household["is_income_tax_payer"] = True

    for member in normalized.get("family_members") or []:
        if isinstance(member, dict):
            if member.get("is_disabled") and member.get("disability") is None:
                member["disability"] = True
            elif (member.get("disability_percentage") or 0) >= 40 and member.get("disability") is None:
                member["disability"] = True
                member["is_disabled"] = True

    if not location.get("rural_urban"):
        is_rural = location.get("is_rural")
        if is_rural is True:
            location["rural_urban"] = "rural"
        elif is_rural is False:
            location["rural_urban"] = "urban"

    startup = normalized.setdefault("startup", {})
    if isinstance(startup, dict) and startup:
        if startup.get("founder_category") and not household.get("caste_category"):
            household["caste_category"] = startup["founder_category"]
        if not normalized.get("family_members"):
            normalized["family_members"] = [{
                "relationship": "self",
                "name": startup.get("founder_name") or "Founder",
                "age": startup.get("founder_age") or 28,
                "gender": startup.get("founder_gender") or "male",
                "occupation": "self_employed",
                "documents_held": list(startup.get("documents_held") or []),
            }]

    return normalized


def get_nested_value(obj: Dict[str, Any], path: str) -> Tuple[Any, bool]:
    """
    Get a value from a nested dictionary using dot notation.

    Args:
        obj: Dictionary to search
        path: Dot-separated path (e.g., "household.assets.land_acres")

    Returns:
        Tuple of (value, exists) where exists is False if path not found
    """
    parts = path.split(".")
    current = obj

    for part in parts:
        if not isinstance(current, dict):
            return None, False
        if part not in current:
            return None, False
        current = current[part]

    return current, True


def evaluate_operator(
    actual: Any,
    operator: str,
    expected: Any
) -> bool:
    """
    Evaluate a single comparison operation.

    Args:
        actual: The actual value from profile
        operator: Comparison operator (==, !=, >, >=, <, <=, in, not_in, exists, not_exists, contains)
        expected: Expected value to compare against

    Returns:
        True if condition is met, False otherwise
    """
    try:
        if operator == RuleOperator.EQ or operator == "==":
            # Handle case-insensitive string comparison
            if isinstance(actual, str) and isinstance(expected, str):
                return actual.lower() == expected.lower()
            return actual == expected

        elif operator == RuleOperator.NE or operator == "!=":
            if isinstance(actual, str) and isinstance(expected, str):
                return actual.lower() != expected.lower()
            return actual != expected

        elif operator == RuleOperator.GT or operator == ">":
            return actual is not None and actual > expected

        elif operator == RuleOperator.GE or operator == ">=":
            return actual is not None and actual >= expected

        elif operator == RuleOperator.LT or operator == "<":
            return actual is not None and actual < expected

        elif operator == RuleOperator.LE or operator == "<=":
            return actual is not None and actual <= expected

        elif operator == RuleOperator.IN or operator == "in":
            if actual is None:
                return False
            # Handle case-insensitive for strings
            if isinstance(actual, str):
                actual_lower = actual.lower()
                expected_lower = [e.lower() if isinstance(e, str) else e for e in expected]
                return actual_lower in expected_lower
            return actual in expected

        elif operator == RuleOperator.NOT_IN or operator == "not_in":
            if actual is None:
                return True  # Not in if doesn't exist
            if isinstance(actual, str):
                actual_lower = actual.lower()
                expected_lower = [e.lower() if isinstance(e, str) else e for e in expected]
                return actual_lower not in expected_lower
            return actual not in expected

        elif operator == RuleOperator.EXISTS or operator == "exists":
            return actual is not None

        elif operator == RuleOperator.NOT_EXISTS or operator == "not_exists":
            return actual is None

        elif operator == RuleOperator.CONTAINS or operator == "contains":
            # For lists: check if expected is in actual list
            if isinstance(actual, list):
                if isinstance(expected, str):
                    actual_lower = [a.lower() if isinstance(a, str) else a for a in actual]
                    return expected.lower() in actual_lower
                return expected in actual
            # For strings: substring check
            if isinstance(actual, str) and isinstance(expected, str):
                return expected.lower() in actual.lower()
            return False

        else:
            logger.warning(f"Unknown operator: {operator}")
            return False

    except (TypeError, ValueError) as e:
        logger.debug(f"Comparison error: {e}")
        return False


def evaluate_rule(
    rule: Dict[str, Any],
    data: Dict[str, Any],
    field_prefix: str = ""
) -> RuleResult:
    """
    Evaluate a single eligibility rule against data.

    Args:
        rule: Rule dict with field, operator, value (or contains)
        data: Data to evaluate against
        field_prefix: Prefix to strip from field path (e.g., "member." or "household.")

    Returns:
        RuleResult with pass/fail status and details
    """
    field_path = rule.get("field", "")

    # Strip prefix if present
    if field_prefix and field_path.startswith(field_prefix):
        field_path = field_path[len(field_prefix):]

    # Get the actual value
    actual_value, exists = get_nested_value(data, field_path)

    # Determine operator and expected value
    if "contains" in rule:
        operator = "contains"
        expected = rule["contains"]
    else:
        operator = rule.get("operator", "==")
        expected = rule.get("value")

    # Check if this is a required field that's missing
    if not exists and operator not in ["not_exists", "not_in"]:
        return RuleResult(
            passed=False,
            rule=rule,
            actual_value=None,
            missing_field=rule.get("field", field_path)
        )

    # Evaluate the operator
    passed = evaluate_operator(actual_value, operator, expected)

    return RuleResult(
        passed=passed,
        rule=rule,
        actual_value=actual_value
    )


def is_composite_rule(rule: Dict[str, Any]) -> bool:
    """Check if rule is an OR group: {"condition": "OR", "rules": [...]}."""
    return str(rule.get("condition", "")).upper() == "OR" and isinstance(rule.get("rules"), list)


def evaluate_composite_rule(
    rule: Dict[str, Any],
    profile: Dict[str, Any]
) -> Tuple[bool, List[str]]:
    """
    Evaluate an OR group. Passes if any sub-rule passes; member sub-rules
    pass if any family member satisfies them.

    Returns:
        Tuple of (passed, missing_fields) where missing_fields is only
        populated when no sub-rule passed.
    """
    missing: List[str] = []
    for sub in rule.get("rules", []):
        if is_composite_rule(sub):
            passed, sub_missing = evaluate_composite_rule(sub, profile)
            if passed:
                return True, []
            missing.extend(sub_missing)
        elif is_member_rule(sub):
            for member in profile.get("family_members", []):
                result = evaluate_rule(sub, member, "member.")
                if result.passed:
                    return True, []
        elif is_household_rule(sub):
            result = evaluate_rule(sub, profile.get("household", {}), "household.")
            if result.passed:
                return True, []
            if result.missing_field:
                missing.append(result.missing_field)
        elif is_location_rule(sub):
            result = evaluate_rule(sub, profile.get("location", {}), "location.")
            if result.passed:
                return True, []
            if result.missing_field:
                missing.append(result.missing_field)
        elif is_startup_rule(sub):
            result = evaluate_rule(sub, profile.get("startup", {}), "startup.")
            if result.passed:
                return True, []
            if result.missing_field:
                missing.append(result.missing_field)
    return False, missing


def is_member_rule(rule: Dict[str, Any]) -> bool:
    """Check if rule applies to individual family members."""
    field = rule.get("field", "")
    return field.startswith("member.") or field.startswith("family_members[].")


def is_household_rule(rule: Dict[str, Any]) -> bool:
    """Check if rule applies to household."""
    field = rule.get("field", "")
    return field.startswith("household.")


def is_location_rule(rule: Dict[str, Any]) -> bool:
    """Check if rule applies to location."""
    field = rule.get("field", "")
    return field.startswith("location.")


def is_startup_rule(rule: Dict[str, Any]) -> bool:
    """Check if rule applies to startup/business entity."""
    field = rule.get("field", "")
    return field.startswith("startup.")


def evaluate_member_rules(
    rules: List[Dict[str, Any]],
    member: Dict[str, Any],
    member_index: int
) -> MemberEvaluationResult:
    """
    Evaluate all member-specific rules against a single family member.

    Args:
        rules: List of member rules (starting with member. or family_members[].)
        member: Single family member dict
        member_index: Index of this member in the family_members list

    Returns:
        MemberEvaluationResult with pass/fail status for this member
    """
    member_name = member.get("name", f"Member {member_index + 1}")
    rule_results = []
    missing_fields = []
    all_passed = True

    for rule in rules:
        # Strip "member." or "family_members[]." prefix
        field_path = rule.get("field", "")
        if field_path.startswith("member."):
            prefix = "member."
        elif field_path.startswith("family_members[]."):
            prefix = "family_members[]."
        else:
            prefix = ""

        result = evaluate_rule(rule, member, prefix)
        rule_results.append(result)

        if result.missing_field:
            missing_fields.append(result.missing_field)

        if not result.passed:
            all_passed = False

    return MemberEvaluationResult(
        member_index=member_index,
        member_name=member_name,
        all_rules_passed=all_passed,
        rule_results=rule_results,
        missing_fields=missing_fields
    )


def check_exclusion(
    exclusion: str,
    profile: Dict[str, Any]
) -> Tuple[bool, Optional[int]]:
    """
    Check if an exclusion condition is triggered.

    Args:
        exclusion: Exclusion name from scheme
        profile: Full profile with family_members, household, location

    Returns:
        Tuple of (is_excluded, member_index) where member_index is set for member-based exclusions
    """
    if isinstance(exclusion, dict):
        # Inline rule form: {"field": ..., "operator": ..., "value": ...}
        field_path = exclusion.get("field", "")
        operator = exclusion.get("operator", "==")
        expected = exclusion.get("value")
    elif exclusion not in EXCLUSION_FIELD_MAP:
        logger.debug(f"Unknown exclusion: {exclusion}")
        return False, None
    else:
        field_path, operator, expected = EXCLUSION_FIELD_MAP[exclusion]

    if field_path.startswith("member."):
        # Check against each family member
        member_field = field_path[7:]  # Strip "member."
        for idx, member in enumerate(profile.get("family_members", [])):
            actual, exists = get_nested_value(member, member_field)
            if exists and evaluate_operator(actual, operator, expected):
                return True, idx
        return False, None

    elif field_path.startswith("household."):
        # Check against household
        household_field = field_path[10:]  # Strip "household."
        actual, exists = get_nested_value(profile.get("household", {}), household_field)
        if exists and evaluate_operator(actual, operator, expected):
            return True, None

    elif field_path.startswith("location."):
        # Check against location
        location_field = field_path[9:]  # Strip "location."
        actual, exists = get_nested_value(profile.get("location", {}), location_field)
        if exists and evaluate_operator(actual, operator, expected):
            return True, None

    elif field_path.startswith("startup."):
        startup_field = field_path[8:]  # Strip "startup."
        actual, exists = get_nested_value(profile.get("startup", {}), startup_field)
        if exists and evaluate_operator(actual, operator, expected):
            return True, None

    return False, None


def calculate_soft_rules_score(
    soft_rules: List[Dict[str, Any]],
    profile: Dict[str, Any],
    qualifying_member_indices: List[int]
) -> Tuple[float, List[Tuple[Dict[str, Any], bool]]]:
    """
    Calculate eligibility score from soft rules.

    Args:
        soft_rules: List of soft rules with optional weights
        profile: Full profile
        qualifying_member_indices: Indices of members who passed hard rules

    Returns:
        Tuple of (score, rule_results) where score is 0.0 to 1.0
    """
    if not soft_rules:
        return 1.0, []  # No soft rules = perfect score

    total_weight = 0.0
    earned_weight = 0.0
    rule_results = []

    for rule in soft_rules:
        weight = rule.get("weight", 1.0)
        total_weight += weight

        rule_passed = False

        if is_member_rule(rule):
            # Check against qualifying members only
            for idx in qualifying_member_indices:
                if idx < len(profile.get("family_members", [])):
                    member = profile["family_members"][idx]
                    result = evaluate_rule(rule, member, "member.")
                    if result.passed:
                        rule_passed = True
                        break
        elif is_household_rule(rule):
            result = evaluate_rule(rule, profile.get("household", {}), "household.")
            rule_passed = result.passed
        elif is_location_rule(rule):
            result = evaluate_rule(rule, profile.get("location", {}), "location.")
            rule_passed = result.passed
        elif is_startup_rule(rule):
            result = evaluate_rule(rule, profile.get("startup", {}), "startup.")
            rule_passed = result.passed

        if rule_passed:
            earned_weight += weight

        rule_results.append((rule, rule_passed))

    score = earned_weight / total_weight if total_weight > 0 else 1.0
    return score, rule_results


def evaluate_scheme_eligibility(
    scheme: Dict[str, Any],
    profile: Dict[str, Any]
) -> SchemeEvaluationResult:
    """
    Evaluate a scheme's eligibility against a family profile.

    This is the main entry point for eligibility evaluation.

    Args:
        scheme: Scheme dict with eligibility rules
        profile: Family profile with location, family_members, household

    Returns:
        SchemeEvaluationResult with complete evaluation details
    """
    profile = normalize_profile_for_rules(profile)
    scheme_id = scheme.get("scheme_id", "UNKNOWN")
    scheme_name = scheme.get("name", "Unknown Scheme")
    eligibility = scheme.get("eligibility", {})

    hard_rules = eligibility.get("hard_rules", [])
    soft_rules = eligibility.get("soft_rules", [])
    exclusions = eligibility.get("exclusions", [])

    # Separate rules by type
    member_rules = [r for r in hard_rules if is_member_rule(r)]
    household_rules = [r for r in hard_rules if is_household_rule(r)]
    location_rules = [r for r in hard_rules if is_location_rule(r)]
    startup_rules = [r for r in hard_rules if is_startup_rule(r)]
    composite_rules = [r for r in hard_rules if is_composite_rule(r)]

    failed_hard_rules = []
    passed_hard_rules = []
    household_location_missing = []  # Missing fields from household/location rules

    # Step 1: Evaluate household rules
    household = profile.get("household", {})
    household_passed = True
    for rule in household_rules:
        result = evaluate_rule(rule, household, "household.")
        if result.missing_field:
            household_location_missing.append(result.missing_field)
            household_passed = False
        elif result.passed:
            passed_hard_rules.append(rule)
        else:
            failed_hard_rules.append(rule)
            household_passed = False

    # Step 1b: Evaluate OR groups (count with household rules)
    for rule in composite_rules:
        passed, missing = evaluate_composite_rule(rule, profile)
        if passed:
            passed_hard_rules.append(rule)
        else:
            failed_hard_rules.append(rule)
            household_location_missing.extend(missing)
            household_passed = False

    # Step 2: Evaluate location rules
    location = profile.get("location", {})
    location_passed = True
    for rule in location_rules:
        result = evaluate_rule(rule, location, "location.")
        if result.missing_field:
            household_location_missing.append(result.missing_field)
            location_passed = False
        elif result.passed:
            passed_hard_rules.append(rule)
        else:
            failed_hard_rules.append(rule)
            location_passed = False

    # Step 2b: Evaluate startup rules
    startup = profile.get("startup", {})
    startup_passed = True
    for rule in startup_rules:
        result = evaluate_rule(rule, startup, "startup.")
        if result.missing_field:
            household_location_missing.append(result.missing_field)
            startup_passed = False
        elif result.passed:
            passed_hard_rules.append(rule)
        else:
            failed_hard_rules.append(rule)
            startup_passed = False

    # Step 3: Evaluate member rules - find qualifying members
    family_members = profile.get("family_members", [])
    qualifying_members = []
    qualifying_member_names = []
    member_missing_fields = []  # Only track if no member qualifies

    if member_rules:
        for idx, member in enumerate(family_members):
            eval_result = evaluate_member_rules(member_rules, member, idx)

            if eval_result.all_rules_passed:
                qualifying_members.append(idx)
                qualifying_member_names.append(eval_result.member_name)
                # Add passed rules (only once)
                if len(qualifying_members) == 1:
                    for rr in eval_result.rule_results:
                        if rr.passed and rr.rule not in passed_hard_rules:
                            passed_hard_rules.append(rr.rule)
            else:
                # Track missing fields from non-qualifying members
                # (we'll only use these if NO member qualifies)
                member_missing_fields.extend(eval_result.missing_fields)

        # If member rules exist but no member qualified, scheme is not eligible
        if not qualifying_members:
            # Add failed member rules
            for rule in member_rules:
                if rule not in failed_hard_rules:
                    failed_hard_rules.append(rule)
    else:
        # No member rules - all members qualify by default (for household-level schemes)
        qualifying_members = list(range(len(family_members)))
        qualifying_member_names = [m.get("name", f"Member {i+1}") for i, m in enumerate(family_members)]

    # Step 4: Check exclusions
    exclusion_triggered = None
    for exclusion in exclusions:
        is_excluded, excluded_member_idx = check_exclusion(exclusion, profile)
        if is_excluded:
            exclusion_triggered = exclusion
            logger.debug(f"Scheme {scheme_id} excluded by: {exclusion}")
            break

    # Step 5: Determine overall eligibility
    household_location_passed = household_passed and location_passed and startup_passed
    has_qualifying_member = len(qualifying_members) > 0

    is_eligible = (
        household_location_passed and
        has_qualifying_member and
        not exclusion_triggered
    )

    # Step 6: Calculate soft rules score
    eligibility_score, soft_results = calculate_soft_rules_score(
        soft_rules, profile, qualifying_members
    )

    # If not eligible due to failed hard rules, score is 0
    if not is_eligible:
        eligibility_score = 0.0

    # Step 7: Aggregate missing fields
    # Include household/location missing fields always
    # Include member missing fields only if no member qualified
    all_missing_fields = list(set(household_location_missing))
    if not has_qualifying_member and member_missing_fields:
        all_missing_fields.extend(list(set(member_missing_fields)))
    all_missing_fields = list(set(all_missing_fields))

    return SchemeEvaluationResult(
        scheme_id=scheme_id,
        scheme_name=scheme_name,
        is_eligible=is_eligible,
        eligibility_score=eligibility_score,
        qualifying_members=qualifying_members,
        qualifying_member_names=qualifying_member_names,
        failed_hard_rules=failed_hard_rules,
        passed_hard_rules=passed_hard_rules,
        soft_rules_results=soft_results,
        exclusion_triggered=exclusion_triggered,
        missing_fields=all_missing_fields
    )

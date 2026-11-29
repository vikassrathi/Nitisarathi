"""
Eligibility Agent Prompts

LLM prompts for generating human-readable eligibility explanations.
"""

# System prompt for eligibility reasoning
ELIGIBILITY_SYSTEM_PROMPT = """You are an expert assistant helping explain government benefit scheme eligibility to families in India.

Your task is to generate clear, concise explanations of WHY a family qualifies for specific schemes. Focus on:
1. The key criteria that were met
2. Which family member(s) qualify and why
3. The benefit amount and frequency

Keep explanations brief (2-3 sentences per scheme). Use simple language that can be understood by people with basic literacy. Do not include technical jargon."""


# Batched reasoning prompt for multiple schemes
ELIGIBILITY_REASONING_PROMPT = """Given this family profile and the schemes they qualify for, generate a brief explanation for each scheme explaining WHY the family qualifies.

## Family Profile
Location: {state}, {district} ({area_type})
Annual Income: Rs {income:,}
Ration Card: {ration_card_type}

### Family Members:
{members_summary}

## Eligible Schemes:
{schemes_summary}

## Instructions
For each scheme, write 2-3 sentences explaining:
1. Which family member(s) qualify and why
2. The key eligibility criteria they meet
3. The benefit they will receive

Return your response as a JSON object with scheme IDs as keys and reasoning strings as values.

Example format:
{{
    "PENSION-002": "Savita (age 50, widow) qualifies as the family holds a BPL ration card and she meets the age requirement. She will receive Rs 300 per month as pension support.",
    "HEALTH-001": "The entire family qualifies for PMJAY health insurance coverage as their annual income is below Rs 5 lakh. This provides up to Rs 5 lakh per year for hospitalization."
}}

Return ONLY the JSON object, no other text."""


def format_member_summary(members: list) -> str:
    """Format family members for the prompt."""
    lines = []
    for i, member in enumerate(members, 1):
        name = member.get("name", f"Member {i}")
        age = member.get("age", "?")
        gender = member.get("gender", "unknown")
        occupation = member.get("occupation", "not specified")

        # Add special attributes
        attributes = []
        if member.get("is_widow"):
            attributes.append("widow")
        if member.get("is_disabled") or member.get("has_disability"):
            attributes.append("disabled")
        if member.get("is_student"):
            attributes.append("student")
        if member.get("is_pregnant"):
            attributes.append("pregnant")

        attr_str = f" ({', '.join(attributes)})" if attributes else ""
        lines.append(f"- {name}: {age} years, {gender}, {occupation}{attr_str}")

    return "\n".join(lines) if lines else "No family members listed"


def format_scheme_summary(eligible_schemes: list) -> str:
    """Format eligible schemes for the prompt."""
    lines = []
    for scheme in eligible_schemes:
        scheme_id = scheme.get("scheme_id", "")
        scheme_name = scheme.get("scheme_name", scheme.get("name", ""))
        full_name = scheme.get("full_name", "")
        benefit = scheme.get("benefit", {})
        raw_amount = benefit.get("amount", 0)
        if raw_amount is None:
            raw_amount = 0
        try:
            amount = float(raw_amount)
        except (TypeError, ValueError):
            amount = 0
        frequency = benefit.get("frequency", "")
        qualifying_names = scheme.get("qualifying_member_names", [])

        members_str = ", ".join(qualifying_names) if qualifying_names else "Entire family"

        lines.append(
            f"- {scheme_id} ({scheme_name}): {full_name}\n"
            f"  Benefit: Rs {int(amount):,} {frequency}\n"
            f"  Qualifying members: {members_str}"
        )

    return "\n".join(lines) if lines else "No eligible schemes"


def build_eligibility_reasoning_prompt(
    profile: dict,
    eligible_schemes: list
) -> str:
    """
    Build the complete prompt for eligibility reasoning.

    Args:
        profile: Family profile dict
        eligible_schemes: List of eligible scheme dicts with evaluation results

    Returns:
        Formatted prompt string
    """
    location = profile.get("location", {})
    household = profile.get("household", {})

    state = location.get("state", "Unknown")
    district = location.get("district", "Unknown")
    area_type = "Rural" if location.get("is_rural") else "Urban"
    income = household.get("total_annual_income", 0) or 0
    ration_card = household.get("ration_card_type", "Not specified")

    members_summary = format_member_summary(profile.get("family_members", []))
    schemes_summary = format_scheme_summary(eligible_schemes)

    return ELIGIBILITY_REASONING_PROMPT.format(
        state=state,
        district=district,
        area_type=area_type,
        income=income,
        ration_card_type=ration_card,
        members_summary=members_summary,
        schemes_summary=schemes_summary
    )

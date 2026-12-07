"""
Scheme Retrieval Agent - Deterministic filtering of government schemes.

This is a NO-LLM agent that filters schemes based on:
1. State (ALL/CENTRAL schemes + state-specific)
2. Categories relevant to family profile
3. Basic eligibility pre-filter (widow, disability, age)

Part of the NitiSarathi multi-agent pipeline.
"""

import logging
from typing import Any, Dict, List, Set

from agents.contracts import AgentResponse, AgentStatus
from utils.scheme_store import SchemeStore

logger = logging.getLogger(__name__)


# State name mappings (abbreviation -> full name)
STATE_MAPPINGS = {
    # Maharashtra
    "mh": "Maharashtra",
    "maharashtra": "Maharashtra",
    # Uttar Pradesh
    "up": "Uttar Pradesh",
    "uttar pradesh": "Uttar Pradesh",
    # Karnataka
    "ka": "Karnataka",
    "karnataka": "Karnataka",
    # Tamil Nadu
    "tn": "Tamil Nadu",
    "tamil nadu": "Tamil Nadu",
    "tamilnadu": "Tamil Nadu",
    # Gujarat
    "gj": "Gujarat",
    "gujarat": "Gujarat",
    # Rajasthan
    "rj": "Rajasthan",
    "rajasthan": "Rajasthan",
    # Madhya Pradesh
    "mp": "Madhya Pradesh",
    "madhya pradesh": "Madhya Pradesh",
    # West Bengal
    "wb": "West Bengal",
    "west bengal": "West Bengal",
    # Andhra Pradesh
    "ap": "Andhra Pradesh",
    "andhra pradesh": "Andhra Pradesh",
    # Telangana
    "ts": "Telangana",
    "telangana": "Telangana",
    # Bihar
    "br": "Bihar",
    "bihar": "Bihar",
    # Odisha
    "or": "Odisha",
    "odisha": "Odisha",
    # Kerala
    "kl": "Kerala",
    "kerala": "Kerala",
    # Punjab
    "pb": "Punjab",
    "punjab": "Punjab",
    # Haryana
    "hr": "Haryana",
    "haryana": "Haryana",
    # Jharkhand
    "jh": "Jharkhand",
    "jharkhand": "Jharkhand",
    # Chhattisgarh
    "cg": "Chhattisgarh",
    "chhattisgarh": "Chhattisgarh",
    # Assam
    "as": "Assam",
    "assam": "Assam",
    # Uttarakhand
    "uk": "Uttarakhand",
    "uttarakhand": "Uttarakhand",
    # Himachal Pradesh
    "hp": "Himachal Pradesh",
    "himachal pradesh": "Himachal Pradesh",
    # Goa
    "ga": "Goa",
    "goa": "Goa",
    # Delhi
    "dl": "Delhi",
    "delhi": "Delhi",
}


def normalize_state(state: str) -> str:
    """
    Normalize state name to standard format.

    Args:
        state: State name or abbreviation (e.g., "mh", "Maharashtra")

    Returns:
        Normalized state name (e.g., "Maharashtra")
    """
    if not state:
        return ""
    state_lower = state.lower().strip()
    return STATE_MAPPINGS.get(state_lower, state.title())


def get_relevant_categories(profile: Dict[str, Any]) -> Set[str]:
    """
    Determine relevant scheme categories based on family profile.

    Analyzes family members and household data to identify which
    categories of schemes might be relevant.

    Args:
        profile: Family profile with location, family_members, household

    Returns:
        Set of category strings (e.g., {"agriculture", "education", "health"})
    """
    categories = set()
    family_members = profile.get("family_members", [])
    household = profile.get("household", {})
    location = profile.get("location", {})

    income = household.get("total_annual_income", 0) or 0
    land_acres = household.get("land_acres", 0) or 0

    for member in family_members:
        occupation = (member.get("occupation") or "").lower()
        age = member.get("age", 0) or 0
        gender = (member.get("gender") or "").lower()

        # Agriculture & Fisheries
        if occupation in [
            "farmer",
            "agricultural_laborer",
            "agriculture",
            "kisan",
            "fisherman",
            "sharecropper",
            "tenant_farmer",
        ]:
            categories.add("agriculture")
        if land_acres > 0:
            categories.add("agriculture")

        # Specialized occupational social security / welfare
        if occupation in [
            "safai_karamchari",
            "journalist",
            "ex_serviceman",
            "tea_garden_worker",
            "fisherman",
        ]:
            categories.add("social_security")
        if occupation in ["artist", "sportsperson"]:
            categories.add("pension")
        if occupation == "health_worker":
            categories.add("health")

        # Education (students or school-age children)
        if member.get("is_student") or occupation == "student":
            categories.add("education")
        if 5 <= age <= 25:
            categories.add("education")

        # Women
        if gender == "female":
            categories.add("women")

        # Senior citizen (60+)
        if age >= 60:
            categories.add("pension")
            categories.add("senior_citizen")

        # Child (under 18)
        if age < 18:
            categories.add("child")

        # Employment (working age 18-35)
        if 18 <= age <= 35:
            categories.add("employment")

        # Special conditions
        if member.get("is_widow"):
            categories.add("women")
            categories.add("pension")
        if member.get("is_disabled") or member.get("has_disability"):
            categories.add("disability")
            categories.add("pension")
        if member.get("is_pregnant"):
            categories.add("women")
            categories.add("health")

    # Income-based categories
    if income < 200000:  # Below 2 lakh annual
        categories.add("pension")
        categories.add("housing")

    # BPL/APL card
    ration_card = (household.get("ration_card_type") or "").lower()
    if ration_card in ["bpl", "aay", "antyodaya"]:
        categories.add("pension")
        categories.add("housing")

    # Rural/Urban
    if location.get("is_rural"):
        categories.add("rural")
    else:
        categories.add("urban")

    # Health is always relevant
    categories.add("health")

    return categories


def filter_schemes_by_state(schemes: List[Dict], state: str) -> List[Dict]:
    """
    Filter schemes applicable to user's state.

    Includes:
    - Schemes with state="ALL" (all-India schemes)
    - Schemes with level="central"
    - Schemes matching user's specific state

    Args:
        schemes: List of scheme dictionaries
        state: User's state (e.g., "Maharashtra")

    Returns:
        Filtered list of schemes
    """
    normalized_state = normalize_state(state)
    filtered = []

    for scheme in schemes:
        scheme_state = (scheme.get("state") or "").upper()
        scheme_level = (scheme.get("level") or "").lower()

        # Include if: ALL, central, or matches user's state
        if scheme_state == "ALL" or scheme_level == "central":
            filtered.append(scheme)
        elif normalize_state(scheme.get("state", "")) == normalized_state:
            filtered.append(scheme)

    return filtered


def filter_schemes_by_track(schemes: List[Dict], profile: Dict[str, Any]) -> List[Dict]:
    """
    Strictly isolate Startup/Sector schemes from Family/Citizen schemes.

    - track == "startup": only schemes with track in ("startup", "both"),
      and filtered to matching sector or cross-sector ("general") schemes.
    - track == "family": only schemes with track in ("family", "both").
    """
    track = profile.get("track") or ("startup" if profile.get("startup") else "family")
    startup = profile.get("startup") or {}
    sector = (startup.get("sector") or "").lower().strip()

    filtered = []
    for scheme in schemes:
        scheme_track = (scheme.get("track") or "family").lower()
        if track == "startup":
            if scheme_track not in ("startup", "both"):
                continue
            scheme_sectors = [str(s).lower() for s in (scheme.get("sectors") or [])]
            if sector and sector not in ("all", "general") and scheme_sectors:
                if sector not in scheme_sectors and "general" not in scheme_sectors:
                    continue
            filtered.append(scheme)
        else:
            if scheme_track not in ("family", "both"):
                continue
            filtered.append(scheme)
    return filtered


def filter_schemes_by_category(schemes: List[Dict], categories: Set[str]) -> List[Dict]:
    """
    Filter schemes by relevant categories.

    Args:
        schemes: List of scheme dictionaries
        categories: Set of relevant category strings

    Returns:
        Filtered list of schemes matching any category
    """
    if not categories:
        return schemes

    filtered = []
    for scheme in schemes:
        scheme_category = (scheme.get("category") or "").lower()
        if scheme_category in categories:
            filtered.append(scheme)

    return filtered


def basic_eligibility_prefilter(schemes: List[Dict], profile: Dict[str, Any]) -> List[Dict]:
    """
    Pre-filter schemes based on hard eligibility rules.

    Excludes schemes that clearly don't apply based on:
    - Widow schemes if no widow in family
    - Disability schemes if no disabled member
    - Old age schemes if no 60+ member
    - Farmer schemes if no farmer or land

    This is a quick filter to reduce the candidate set before
    detailed eligibility evaluation.

    Args:
        schemes: List of scheme dictionaries
        profile: Family profile

    Returns:
        Filtered list of schemes
    """
    family_members = profile.get("family_members", [])
    household = profile.get("household", {})

    # Detect family characteristics
    has_widow = any(m.get("is_widow") for m in family_members)
    has_disability = any(
        m.get("is_disabled") or m.get("has_disability")
        for m in family_members
    )
    has_senior = any((m.get("age") or 0) >= 60 for m in family_members)
    has_farmer = any(
        (m.get("occupation") or "").lower() in ["farmer", "agricultural_laborer", "agriculture", "kisan"]
        for m in family_members
    ) or (household.get("land_acres") or 0) > 0

    filtered = []
    for scheme in schemes:
        scheme_id = (scheme.get("scheme_id") or "").lower()
        scheme_name = (scheme.get("name") or "").lower()
        full_name = (scheme.get("full_name") or "").lower()
        combined = f"{scheme_id} {scheme_name} {full_name}"

        # Skip widow schemes if no widow
        if "widow" in combined:
            if not has_widow:
                logger.debug(f"Skipping {scheme_id}: no widow in family")
                continue

        # Skip disability schemes if no disability
        if "disability" in combined or "disabled" in combined or "divyang" in combined:
            if not has_disability:
                logger.debug(f"Skipping {scheme_id}: no disability in family")
                continue

        # Skip old age pension if no senior
        if ("old_age" in combined or "vridha" in combined) and "pension" in combined:
            if not has_senior:
                logger.debug(f"Skipping {scheme_id}: no senior in family")
                continue

        filtered.append(scheme)

    return filtered


class SchemeRetrievalAgent:
    """
    Retrieves and filters schemes from the catalogue.

    This is a deterministic agent (NO LLM).
    Applies state, category, and basic eligibility filters.
    """

    def __init__(self, scheme_store: SchemeStore = None, schemes: List[Dict] = None):
        """
        Initialize agent.

        Args:
            scheme_store: SchemeStore with the scheme catalogue
            schemes: Optional list of schemes (for tests)
        """
        self.scheme_store = scheme_store
        self._schemes = schemes  # For testing/mocking

    def process(self, profile: Dict[str, Any]) -> AgentResponse:
        """
        Retrieve and filter schemes based on profile.

        Pipeline: Load all -> Filter by state -> Pre-filter eligibility

        Note: Category filtering is done for logging/metrics but all
        schemes from state filter are passed to eligibility agent.

        Args:
            profile: Family profile from intake agent

        Returns:
            AgentResponse with candidate_schemes in data
        """
        try:
            # Validate profile has required fields
            location = profile.get("location", {})
            state = location.get("state")

            if not state:
                return AgentResponse(
                    status=AgentStatus.MISSING_INFO,
                    required_fields=["location.state"],
                    message="State is required for scheme filtering"
                )

            # Get all schemes
            if self._schemes is not None:
                all_schemes = self._schemes
            elif self.scheme_store:
                all_schemes = self.scheme_store.get_all_schemes()
            else:
                return AgentResponse.error("No scheme source configured")

            if not all_schemes:
                return AgentResponse.error("No schemes found in database")

            total_schemes = len(all_schemes)
            logger.info(f"Loaded {total_schemes} schemes from source")

            # Apply filters
            # Step 0: Strict track isolation (startup vs family)
            schemes = filter_schemes_by_track(all_schemes, profile)
            after_track = len(schemes)
            logger.info(f"After track filter: {after_track} schemes")

            # Step 1: Filter by state
            schemes = filter_schemes_by_state(schemes, state)
            after_state = len(schemes)
            logger.info(f"After state filter: {after_state} schemes")

            # Step 2: Basic eligibility pre-filter
            track = profile.get("track") or ("startup" if profile.get("startup") else "family")
            if track != "startup":
                schemes = basic_eligibility_prefilter(schemes, profile)
            after_prefilter = len(schemes)
            logger.info(f"After pre-filter: {after_prefilter} schemes")

            # Get relevant categories for logging
            categories = get_relevant_categories(profile)
            logger.info(f"Detected categories: {categories}")

            return AgentResponse.success(
                data={
                    "candidate_schemes": schemes,
                    "total_schemes": total_schemes,
                    "filtered_count": len(schemes),
                    "categories_matched": list(categories),
                    "filter_stats": {
                        "total": total_schemes,
                        "after_state_filter": after_state,
                        "after_prefilter": after_prefilter,
                    }
                },
                message=f"Retrieved {len(schemes)} candidate schemes from {total_schemes} total"
            )

        except Exception as e:
            logger.error(f"Scheme retrieval failed: {e}", exc_info=True)
            return AgentResponse.error(f"Failed to retrieve schemes: {str(e)}")

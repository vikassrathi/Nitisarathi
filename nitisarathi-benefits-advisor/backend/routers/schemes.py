"""
Schemes API endpoints
CRUD operations for government schemes
"""
from typing import Optional, List
from pydantic import BaseModel, Field

from fastapi import APIRouter, HTTPException, Query
from agents.reasons import exclusion_text, scheme_conditions
from utils.scheme_store import get_scheme_store

router = APIRouter()

# Response Models
class BenefitInfo(BaseModel):
    """Scheme benefit information"""
    type: str
    amount: Optional[float] = None
    amount_max: Optional[float] = None
    frequency: Optional[str] = None
    description: str
    description_hi: Optional[str] = None

class SchemeListItem(BaseModel):
    """Scheme summary for list view"""
    scheme_id: str
    name: str
    name_hi: Optional[str] = None
    full_name: Optional[str] = None
    category: str
    level: str
    track: str = "family"
    provider_type: str = "government"
    sectors: List[str] = Field(default_factory=list)
    official_pdf: Optional[str] = None
    benefit: BenefitInfo
    ministry: Optional[str] = None
    ministry_hi: Optional[str] = None

class SchemeDetail(BaseModel):
    """Full scheme details"""
    scheme_id: str
    name: str
    name_hi: Optional[str] = None
    full_name: Optional[str] = None
    category: str
    level: str
    track: str = "family"
    provider_type: str = "government"
    sectors: List[str] = Field(default_factory=list)
    official_pdf: Optional[str] = None
    ministry: Optional[str] = None
    ministry_hi: Optional[str] = None
    benefit: BenefitInfo
    eligibility: dict
    documents_required: List[dict] = Field(default_factory=list)
    application: dict = Field(default_factory=dict)
    conditions: List[str] = Field(default_factory=list)
    conditions_hi: List[str] = Field(default_factory=list)
    exclusions: List[str] = Field(default_factory=list)
    exclusions_hi: List[str] = Field(default_factory=list)
    stacks_with: List[str] = Field(default_factory=list)
    conflicts_with: List[str] = Field(default_factory=list)
    source_url: Optional[str] = None

class SchemesListResponse(BaseModel):
    """Paginated schemes list response"""
    schemes: List[SchemeListItem]
    total: int
    page: int
    page_size: int

def get_all_schemes():
    """All schemes, from the shared catalogue (data/schemes)."""
    return get_scheme_store().get_all_schemes()

@router.get("", response_model=SchemesListResponse)
async def list_schemes(
    category: Optional[str] = Query(None, description="Filter by category"),
    level: Optional[str] = Query(None, description="Filter by level (central/state)"),
    track: Optional[str] = Query(None, description="Filter by track (family/startup)"),
    sector: Optional[str] = Query(None, description="Filter by startup sector"),
    provider_type: Optional[str] = Query(None, description="Filter by provider (government/ngo_csr)"),
    search: Optional[str] = Query(None, description="Search in name"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200)
):
    """List all available schemes with optional filters"""
    try:
        schemes = get_all_schemes()

        # Apply filters
        filtered = schemes

        if category:
            filtered = [s for s in filtered if s.get("category", "").lower() == category.lower()]

        if level:
            filtered = [s for s in filtered if s.get("level", "").lower() == level.lower()]

        if track:
            t_low = track.lower()
            filtered = [s for s in filtered if (s.get("track") or "family").lower() in (t_low, "both")]

        if sector:
            sec_low = sector.lower()
            filtered = [
                s for s in filtered
                if sec_low in [str(x).lower() for x in (s.get("sectors") or [])]
                or "general" in [str(x).lower() for x in (s.get("sectors") or [])]
            ]

        if provider_type:
            filtered = [s for s in filtered if (s.get("provider_type") or "government").lower() == provider_type.lower()]

        if search:
            search_lower = search.lower()
            filtered = [
                s for s in filtered
                if search_lower in s.get("name", "").lower()
                or search_lower in s.get("name_hi", "").lower()
                or search_lower in s.get("full_name", "").lower()
            ]

        # Pagination
        total = len(filtered)
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated = filtered[start_idx:end_idx]

        # Convert to response model
        scheme_items = []
        for s in paginated:
            benefit_data = s.get("benefit", {})
            scheme_items.append(SchemeListItem(
                scheme_id=s.get("scheme_id", ""),
                name=s.get("name", ""),
                name_hi=s.get("name_hi"),
                category=s.get("category", ""),
                level=s.get("level", ""),
                track=s.get("track", "family"),
                provider_type=s.get("provider_type", "government"),
                sectors=s.get("sectors", []),
                official_pdf=s.get("official_pdf"),
                ministry=s.get("ministry"),
                ministry_hi=s.get("ministry_hi"),
                full_name=s.get("full_name"),
                benefit=BenefitInfo(
                    type=benefit_data.get("type", ""),
                    amount=benefit_data.get("amount"),
                    amount_max=benefit_data.get("amount_max"),
                    frequency=benefit_data.get("frequency"),
                    description=benefit_data.get("description", ""),
                description_hi=benefit_data.get("description_hi")
                )
            ))

        return SchemesListResponse(
            schemes=scheme_items,
            total=total,
            page=page,
            page_size=page_size
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list schemes: {str(e)}")

@router.get("/categories")
async def get_categories():
    """Get list of all scheme categories"""
    try:
        schemes = get_all_schemes()
        categories = list(set(s.get("category", "") for s in schemes if s.get("category")))
        return {"categories": sorted(categories)}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get categories: {str(e)}")

@router.get("/{scheme_id}", response_model=SchemeDetail)
async def get_scheme(scheme_id: str):
    """Get full details of a specific scheme"""
    try:
        schemes = get_all_schemes()

        scheme = next((s for s in schemes if s.get("scheme_id") == scheme_id), None)

        if not scheme:
            raise HTTPException(status_code=404, detail="Scheme not found")

        benefit_data = scheme.get("benefit", {})

        return SchemeDetail(
            scheme_id=scheme.get("scheme_id", ""),
            name=scheme.get("name", ""),
            name_hi=scheme.get("name_hi"),
            category=scheme.get("category", ""),
            level=scheme.get("level", ""),
            track=scheme.get("track", "family"),
            provider_type=scheme.get("provider_type", "government"),
            sectors=scheme.get("sectors", []),
            official_pdf=scheme.get("official_pdf"),
            ministry=scheme.get("ministry"),
            ministry_hi=scheme.get("ministry_hi"),
            full_name=scheme.get("full_name"),
            benefit=BenefitInfo(
                type=benefit_data.get("type", ""),
                amount=benefit_data.get("amount"),
                amount_max=benefit_data.get("amount_max"),
                frequency=benefit_data.get("frequency"),
                description=benefit_data.get("description", ""),
                description_hi=benefit_data.get("description_hi")
            ),
            eligibility=scheme.get("eligibility", {}),
            documents_required=scheme.get("documents_required", []),
            application=scheme.get("application", {}),
            conditions=scheme_conditions(scheme, "en"),
            conditions_hi=scheme_conditions(scheme, "hi"),
            exclusions=[t for t in (exclusion_text(e, "en") for e in scheme.get("eligibility", {}).get("exclusions", [])) if t],
            exclusions_hi=[t for t in (exclusion_text(e, "hi") for e in scheme.get("eligibility", {}).get("exclusions", [])) if t],
            stacks_with=scheme.get("stacks_with", []),
            conflicts_with=scheme.get("conflicts_with", []),
            source_url=scheme.get("source_url")
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get scheme: {str(e)}")


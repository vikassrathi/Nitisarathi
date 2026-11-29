"""
Schemes API endpoints
CRUD operations for government schemes
"""
import os
import json
from typing import Optional, List
from pydantic import BaseModel, Field

from fastapi import APIRouter, HTTPException, Query
from agents.reasons import exclusion_text, scheme_conditions
from backend.dependencies import get_s3, DATA_BUCKET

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

# Local data fallback
def load_bundled_schemes():
    """Load schemes from bundled data directory"""
    schemes = []
    schemes_dir = os.path.join(os.path.dirname(__file__), "../../data/schemes")

    if not os.path.exists(schemes_dir):
        return schemes

    for filename in os.listdir(schemes_dir):
        if filename.endswith(".json"):
            filepath = os.path.join(schemes_dir, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    scheme = json.load(f)
                    schemes.append(scheme)
            except Exception as e:
                print(f"Error loading {filename}: {e}")

    return schemes

# Cache for schemes
_schemes_cache = None

def get_all_schemes():
    """Get all schemes (cached)"""
    global _schemes_cache

    if _schemes_cache is not None:
        return _schemes_cache

    # Try loading from S3 first
    try:
        s3 = get_s3()
        response = s3.list_objects_v2(Bucket=DATA_BUCKET, Prefix="schemes/")

        schemes = []
        for obj in response.get("Contents", []):
            if obj["Key"].endswith(".json"):
                file_response = s3.get_object(Bucket=DATA_BUCKET, Key=obj["Key"])
                scheme_data = json.loads(file_response["Body"].read().decode("utf-8"))
                schemes.append(scheme_data)

        if schemes:
            _schemes_cache = schemes
            return schemes

    except Exception as e:
        print(f"S3 load failed, using bundled data: {e}")

    # Fallback to bundled data
    _schemes_cache = load_bundled_schemes()
    return _schemes_cache

@router.get("", response_model=SchemesListResponse)
async def list_schemes(
    category: Optional[str] = Query(None, description="Filter by category"),
    level: Optional[str] = Query(None, description="Filter by level (central/state)"),
    search: Optional[str] = Query(None, description="Search in name"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100)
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

        if search:
            search_lower = search.lower()
            filtered = [
                s for s in filtered
                if search_lower in s.get("name", "").lower()
                or search_lower in s.get("name_hi", "").lower()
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


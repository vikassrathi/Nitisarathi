"""
Document Agent - Consolidates and prioritizes required documents.

Merges and deduplicates documents across schemes, identifies missing documents,
and generates LLM-based guidance for obtaining them.

Uses LLM for personalized guidance generation.
"""

import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from agents.contracts import AgentResponse, AgentStatus

logger = logging.getLogger(__name__)


# Common document types and their aliases for normalization
DOCUMENT_ALIASES = {
    "aadhaar": ["aadhaar", "aadhar", "aadhaar card", "aadhaar_card", "uid"],
    "ration_card": ["ration card", "ration", "ration_card", "bpl card", "bpl_card", "apl card", "antyodaya card"],
    "income_certificate": ["income certificate", "income_certificate", "income proof", "aay praman patra"],
    "caste_certificate": ["caste certificate", "caste_certificate", "jati praman patra", "sc certificate", "st certificate", "obc certificate"],
    "domicile": ["domicile", "domicile certificate", "domicile_certificate", "residence proof", "nivas praman patra"],
    "bank_account": ["bank account", "bank_account", "bank passbook", "bank details"],
    "land_records": ["land records", "land_records", "land ownership", "khata", "khasra", "jamabandi", "7/12 extract"],
    "death_certificate": ["death certificate", "death_certificate", "death proof"],
    "disability_certificate": ["disability certificate", "disability_certificate", "divyang certificate", "pwid certificate", "udid"],
    "voter_id": ["voter id", "voter_id", "voter card", "election card", "epic"],
    "pan_card": ["pan card", "pan_card", "pan"],
    "passport_photo": ["passport photo", "passport_photo", "photo", "photograph"],
    "birth_certificate": ["birth certificate", "birth_certificate"],
    "marriage_certificate": ["marriage certificate", "marriage_certificate"],
    "education_certificate": ["education certificate", "education_certificate", "marksheet", "degree"],
    "age_proof": ["age proof", "age_proof", "birth certificate", "school certificate"],
    "anc_card": ["anc card", "anc_card", "pregnancy card", "maternity card"],
    "shg_membership": ["shg membership", "shg_membership", "self help group certificate"],
    "tribe_certificate": ["tribe certificate", "tribe_certificate", "st certificate"],
}

# Document priority (lower = more important, should be collected first)
DOCUMENT_PRIORITY = {
    "aadhaar": 1,
    "bank_account": 2,
    "ration_card": 3,
    "income_certificate": 4,
    "caste_certificate": 5,
    "tribe_certificate": 5,
    "age_proof": 6,
    "domicile": 7,
    "land_records": 8,
    "passport_photo": 9,
    "birth_certificate": 10,
    "voter_id": 11,
    "pan_card": 12,
}

# Document issuing offices by type
DOCUMENT_OFFICES = {
    "aadhaar": "UIDAI Enrollment Center / Aadhaar Seva Kendra",
    "income_certificate": "Tehsildar / SDM Office / e-District Portal",
    "caste_certificate": "Tehsildar / SDM Office / e-District Portal",
    "tribe_certificate": "Tehsildar / SDM Office / Tribal Welfare Department",
    "domicile": "Tehsildar / SDM Office / e-District Portal",
    "ration_card": "Food & Civil Supplies Department / PDS Office",
    "bank_account": "Any Nationalized Bank Branch / Post Office",
    "land_records": "Patwari / Revenue Office / Bhulekh Portal",
    "death_certificate": "Municipal Corporation / Gram Panchayat",
    "disability_certificate": "District Hospital / CMO Office / UDID Portal",
    "birth_certificate": "Municipal Corporation / Gram Panchayat",
    "voter_id": "Election Commission Office / NVSP Portal",
    "pan_card": "NSDL / UTIITSL / Income Tax Portal",
    "age_proof": "School / Municipal Corporation / Gram Panchayat",
    "anc_card": "Primary Health Center / Government Hospital",
    "shg_membership": "Block Development Office / NRLM/SRLM Office",
    "passport_photo": "Any Photo Studio",
    "marriage_certificate": "Registrar Office / Municipal Corporation",
}

# Online portal links for documents (state-agnostic national portals)
DOCUMENT_PORTALS = {
    "aadhaar": "https://uidai.gov.in",
    "income_certificate": "https://edistrict.gov.in",
    "caste_certificate": "https://edistrict.gov.in",
    "tribe_certificate": "https://edistrict.gov.in",
    "domicile": "https://edistrict.gov.in",
    "ration_card": "https://nfsa.gov.in",
    "bank_account": "https://www.jansuraksha.gov.in",
    "land_records": "https://dilrmp.gov.in",
    "disability_certificate": "https://www.swavlambancard.gov.in",
    "voter_id": "https://voters.eci.gov.in",
    "pan_card": "https://www.incometax.gov.in",
    "birth_certificate": "https://crsorgi.gov.in",
    "death_certificate": "https://crsorgi.gov.in",
    "marriage_certificate": "https://crsorgi.gov.in",
}

# State-specific e-District portals
STATE_EDISTRICT_PORTALS = {
    "Maharashtra": "https://aaplesarkar.mahaonline.gov.in",
    "Uttar Pradesh": "https://edistrict.up.gov.in",
    "Bihar": "https://serviceonline.bihar.gov.in",
    "Madhya Pradesh": "https://mpedistrict.gov.in",
    "Rajasthan": "https://emitra.rajasthan.gov.in",
    "Gujarat": "https://digitalgujarat.gov.in",
    "Karnataka": "https://sevasindhu.karnataka.gov.in",
    "Tamil Nadu": "https://tnedistrict.tn.gov.in",
    "Andhra Pradesh": "https://meeseva.ap.gov.in",
    "Telangana": "https://meeseva.telangana.gov.in",
    "West Bengal": "https://edistrict.wb.gov.in",
    "Odisha": "https://edistrict.odisha.gov.in",
    "Kerala": "https://edistrict.kerala.gov.in",
    "Jharkhand": "https://jharsewa.jharkhand.gov.in",
    "Chhattisgarh": "https://edistrict.cgstate.gov.in",
    "Assam": "https://edistrict.assam.gov.in",
    "Punjab": "https://connect.punjab.gov.in",
    "Haryana": "https://saralharyana.gov.in",
    "Uttarakhand": "https://edistrict.uk.gov.in",
    "Himachal Pradesh": "https://edistrict.hp.gov.in",
}

# Hindi translations for document names
DOCUMENT_NAMES_HI = {
    "aadhaar": "आधार कार्ड",
    "ration_card": "राशन कार्ड",
    "income_certificate": "आय प्रमाण पत्र",
    "caste_certificate": "जाति प्रमाण पत्र",
    "tribe_certificate": "जनजाति प्रमाण पत्र",
    "domicile": "निवास प्रमाण पत्र",
    "bank_account": "बैंक खाता",
    "land_records": "भूमि रिकॉर्ड",
    "death_certificate": "मृत्यु प्रमाण पत्र",
    "disability_certificate": "दिव्यांग प्रमाण पत्र",
    "voter_id": "मतदाता पहचान पत्र",
    "pan_card": "पैन कार्ड",
    "birth_certificate": "जन्म प्रमाण पत्र",
    "age_proof": "आयु प्रमाण",
    "passport_photo": "पासपोर्ट फोटो",
    "anc_card": "एएनसी कार्ड",
    "shg_membership": "स्वयं सहायता समूह सदस्यता",
    "marriage_certificate": "विवाह प्रमाण पत्र",
    "address_proof": "पते का प्रमाण",
    "admission_letter": "प्रवेश पत्र (दाख़िले की रसीद)",
    "education_certificate": "शैक्षिक प्रमाण पत्र",
    "job_card": "जॉब कार्ड",
    "land_documents": "ज़मीन के कागज़ात",
    "marksheet": "अंक पत्र (मार्कशीट)",
    "mcp_card": "मातृ एवं शिशु सुरक्षा (MCP) कार्ड",
    "no_property_affidavit": "पक्का मकान न होने का शपथ पत्र",
    "obc_certificate": "अन्य पिछड़ा वर्ग प्रमाण पत्र",
    "project_report": "व्यवसाय योजना / परियोजना रिपोर्ट",
    "sowing_certificate": "बुआई प्रमाण पत्र",
    "vending_certificate": "वेंडिंग प्रमाण पत्र / पहचान पत्र",
}

# Where to get each document, in Hindi
DOCUMENT_OFFICES_HI = {
    "aadhaar": "आधार सेवा केंद्र / डाकघर / बैंक",
    "income_certificate": "तहसील / एसडीएम कार्यालय / ई-मित्र या CSC",
    "caste_certificate": "तहसील / एसडीएम कार्यालय / ई-मित्र या CSC",
    "obc_certificate": "तहसील / एसडीएम कार्यालय / ई-मित्र या CSC",
    "tribe_certificate": "तहसील / एसडीएम कार्यालय / जनजाति कल्याण विभाग",
    "domicile": "तहसील / एसडीएम कार्यालय / ई-मित्र या CSC",
    "ration_card": "खाद्य एवं नागरिक आपूर्ति विभाग / राशन (PDS) कार्यालय",
    "bank_account": "किसी भी सरकारी बैंक की शाखा / डाकघर / बैंक मित्र",
    "land_records": "पटवारी / तहसील (राजस्व) कार्यालय / भूलेख पोर्टल",
    "land_documents": "पटवारी / तहसील (राजस्व) कार्यालय / भूलेख पोर्टल",
    "death_certificate": "नगर निगम / ग्राम पंचायत",
    "disability_certificate": "ज़िला अस्पताल / सीएमओ कार्यालय / UDID पोर्टल",
    "birth_certificate": "नगर निगम / ग्राम पंचायत",
    "voter_id": "निर्वाचन कार्यालय / BLO",
    "pan_card": "पैन केंद्र / CSC",
    "age_proof": "स्कूल / नगर निगम / ग्राम पंचायत",
    "anc_card": "प्राथमिक स्वास्थ्य केंद्र / सरकारी अस्पताल / आशा कार्यकर्ता",
    "mcp_card": "आंगनवाड़ी केंद्र / आशा कार्यकर्ता / स्वास्थ्य केंद्र",
    "job_card": "ग्राम पंचायत",
    "shg_membership": "ब्लॉक विकास कार्यालय / आजीविका मिशन (NRLM) कार्यालय",
    "passport_photo": "कोई भी फोटो स्टूडियो",
    "marriage_certificate": "रजिस्ट्रार कार्यालय / नगर निगम / ग्राम पंचायत",
    "sowing_certificate": "पटवारी / कृषि पर्यवेक्षक",
    "marksheet": "स्कूल / कॉलेज",
    "admission_letter": "स्कूल / कॉलेज",
    "education_certificate": "स्कूल / कॉलेज",
}


def _normalize_document_name(doc_name: str) -> str:
    """
    Normalize document name to standard format.

    Args:
        doc_name: Raw document name

    Returns:
        Normalized document type key
    """
    doc_lower = doc_name.lower().strip()

    for standard, aliases in DOCUMENT_ALIASES.items():
        if doc_lower in aliases or any(alias in doc_lower for alias in aliases):
            return standard

    # Return cleaned version if no match
    return doc_lower.replace(" ", "_").replace("-", "_")


class DocumentAgent:
    """
    Agent for document consolidation, deduplication, and guidance.

    Responsibilities:
    1. Collect all required documents from final schemes
    2. Deduplicate and normalize document names
    3. Identify which documents the user already has
    4. Prioritize missing documents by importance
    5. Generate guidance for obtaining missing documents
    """

    def __init__(self):
        """Initialize DocumentAgent."""
        pass

    def _collect_documents(
        self,
        final_schemes: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Collect all documents from schemes.

        Args:
            final_schemes: List of final scheme dicts

        Returns:
            List of document dicts with scheme references
        """
        all_documents = []

        for scheme in final_schemes:
            scheme_id = scheme.get("scheme_id", "unknown")
            scheme_name = scheme.get("scheme_name", scheme_id)
            docs = scheme.get("documents_required", [])

            for doc in docs:
                if isinstance(doc, str):
                    all_documents.append({
                        "name": doc,
                        "doc_type": _normalize_document_name(doc),
                        "scheme_id": scheme_id,
                        "scheme_name": scheme_name,
                        "mandatory": True,
                        "description": doc
                    })
                elif isinstance(doc, dict):
                    doc_type = doc.get("doc_type", "")
                    name = doc.get("description", doc_type)
                    all_documents.append({
                        "name": name,
                        "doc_type": _normalize_document_name(doc_type or name),
                        "scheme_id": scheme_id,
                        "scheme_name": scheme_name,
                        "mandatory": doc.get("mandatory", True),
                        "description": doc.get("description", name)
                    })

        return all_documents

    def _deduplicate_documents(
        self,
        all_documents: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Deduplicate documents and merge scheme references.

        Args:
            all_documents: List of document dicts with scheme info

        Returns:
            Deduplicated list of documents sorted by priority
        """
        doc_map: Dict[str, Dict[str, Any]] = {}

        for doc in all_documents:
            doc_type = doc["doc_type"]

            if doc_type not in doc_map:
                doc_map[doc_type] = {
                    "doc_type": doc_type,
                    "display_name": doc["description"].title(),
                    "display_name_hi": DOCUMENT_NAMES_HI.get(doc_type) or doc.get("description_hi") or doc["description"],
                    "schemes": [],
                    "scheme_names": [],
                    "mandatory": False,
                    "priority": DOCUMENT_PRIORITY.get(doc_type, 50),
                    "issuing_office": DOCUMENT_OFFICES.get(doc_type, "Local Government Office"),
                    "issuing_office_hi": DOCUMENT_OFFICES_HI.get(doc_type, "तहसील / ग्राम पंचायत / CSC"),
                    "portal_link": DOCUMENT_PORTALS.get(doc_type, ""),
                }

            # Add scheme reference
            if doc["scheme_id"] not in doc_map[doc_type]["schemes"]:
                doc_map[doc_type]["schemes"].append(doc["scheme_id"])
                doc_map[doc_type]["scheme_names"].append(doc["scheme_name"])

            # If mandatory for any scheme, mark as mandatory
            if doc.get("mandatory", True):
                doc_map[doc_type]["mandatory"] = True

        # Convert to list and sort by priority
        result = list(doc_map.values())
        result.sort(key=lambda d: d["priority"])

        return result

    def _categorize_by_availability(
        self,
        documents: List[Dict[str, Any]],
        profile: Dict[str, Any]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Categorize documents by availability status.

        Args:
            documents: List of deduplicated document dicts
            profile: User profile with documents_held info

        Returns:
            Tuple of (available_documents, missing_documents)
        """
        # Collect all held documents from family members
        held_documents: Set[str] = set()

        for member in profile.get("family_members", []):
            for doc in member.get("documents_held", []):
                held_documents.add(_normalize_document_name(doc))

        # Check household level indicators
        household = profile.get("household", {})
        if household.get("has_bank_account") or household.get("bank_account"):
            held_documents.add("bank_account")
        if household.get("ration_card_type"):
            held_documents.add("ration_card")

        available = []
        missing = []

        for doc in documents:
            doc_copy = doc.copy()
            doc_type = doc["doc_type"]

            if doc_type in held_documents:
                doc_copy["status"] = "available"
                available.append(doc_copy)
            else:
                doc_copy["status"] = "missing"
                missing.append(doc_copy)

        return available, missing

    def _calculate_unlock_potential(
        self,
        missing_documents: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Calculate how many schemes each missing document unlocks.

        Args:
            missing_documents: List of missing document dicts

        Returns:
            Missing documents with unlock_count added
        """
        for doc in missing_documents:
            doc["unlock_count"] = len(doc.get("schemes", []))

        # Sort by unlock count (descending) then priority (ascending)
        missing_documents.sort(key=lambda d: (-d["unlock_count"], d["priority"]))

        return missing_documents

    def _generate_checklist(
        self,
        available: List[Dict[str, Any]],
        missing: List[Dict[str, Any]],
        language: str = "en"
    ) -> List[Dict[str, Any]]:
        """
        Generate document checklist with status.

        Args:
            available: List of available document dicts
            missing: List of missing document dicts
            language: Output language

        Returns:
            Combined checklist sorted by priority
        """
        checklist = []

        for doc in available:
            checklist.append({
                "doc_type": doc["doc_type"],
                "name": doc["display_name_hi"] if language == "hi" else doc["display_name"],
                "status": "available",
                "required_for": doc["scheme_names"],
                "mandatory": doc["mandatory"],
            })

        for doc in missing:
            checklist.append({
                "doc_type": doc["doc_type"],
                "name": doc["display_name_hi"] if language == "hi" else doc["display_name"],
                "status": "missing",
                "required_for": doc["scheme_names"],
                "mandatory": doc["mandatory"],
                "where_to_get": doc["issuing_office_hi"] if language == "hi" else doc["issuing_office"],
                "portal_link": doc.get("portal_link", ""),
                "unlock_count": doc.get("unlock_count", 0),
            })

        # Sort: missing mandatory first, then available
        checklist.sort(
            key=lambda d: (
                0 if d["status"] == "missing" and d["mandatory"] else
                1 if d["status"] == "missing" else 2,
                DOCUMENT_PRIORITY.get(d["doc_type"], 50)
            )
        )

        return checklist

    def _get_state_portal(self, state: str, doc_type: str) -> str:
        """
        Get state-specific e-District portal for a document.

        Args:
            state: State name
            doc_type: Document type

        Returns:
            State-specific portal URL or generic portal
        """
        # Documents that use e-District portals
        edistrict_docs = {"income_certificate", "caste_certificate", "tribe_certificate", "domicile"}

        if doc_type in edistrict_docs and state in STATE_EDISTRICT_PORTALS:
            return STATE_EDISTRICT_PORTALS[state]

        return DOCUMENT_PORTALS.get(doc_type, "")

    def _generate_guidance(
        self,
        missing_documents: List[Dict[str, Any]],
        profile: Dict[str, Any],
        language: str = "en"
    ) -> str:
        """Short guidance on where to get missing documents (templated: instant, no LLM)."""
        if language == "hi":
            guidance = "लापता दस्तावेज़ प्राप्त करने के लिए:\n"
            for doc in missing_documents[:3]:
                office = doc.get("issuing_office", "स्थानीय कार्यालय")
                guidance += f"• {doc.get('display_name_hi', doc['doc_type'])}: {office} जाएं\n"
            return guidance
        guidance = "To obtain missing documents:\n"
        for doc in missing_documents[:3]:
            office = doc.get("issuing_office", "Local Office")
            guidance += f"• {doc.get('display_name', doc['doc_type'])}: Visit {office}\n"
        return guidance

    def process(
        self,
        final_schemes: List[Dict[str, Any]],
        profile: Dict[str, Any]
    ) -> AgentResponse:
        """
        Process document requirements for final schemes.

        Args:
            final_schemes: List of final scheme dicts from StackingAgent
            profile: User profile with family_members and documents_held

        Returns:
            AgentResponse with documents_required, documents_available,
            documents_missing, document_checklist
        """
        try:
            if not final_schemes:
                return AgentResponse.success(
                    data={
                        "documents_required": [],
                        "documents_available": [],
                        "documents_missing": [],
                        "document_checklist": [],
                        "guidance": "",
                        "total_documents": 0,
                        "available_count": 0,
                        "missing_count": 0,
                        "readiness_score": 1.0,
                    },
                    message="No schemes to process, no documents needed"
                )

            language = profile.get("preferred_language", "en")

            # Step 1: Collect all documents from schemes
            all_documents = self._collect_documents(final_schemes)
            logger.debug(f"Collected {len(all_documents)} document references")

            # Step 2: Deduplicate and normalize
            deduped = self._deduplicate_documents(all_documents)
            logger.info(f"Consolidated to {len(deduped)} unique documents")

            # Step 3: Categorize by availability
            available, missing = self._categorize_by_availability(deduped, profile)

            # Step 4: Calculate unlock potential for missing docs
            missing = self._calculate_unlock_potential(missing)

            # Step 5: Generate checklist
            checklist = self._generate_checklist(available, missing, language)

            # Step 6: Generate LLM guidance for missing documents
            guidance = self._generate_guidance(missing, profile, language)

            # Calculate readiness score
            total = len(deduped)
            available_count = len(available)
            missing_count = len(missing)
            readiness_score = available_count / total if total > 0 else 1.0

            logger.info(
                f"Document analysis: {available_count} available, "
                f"{missing_count} missing, readiness {readiness_score:.0%}"
            )

            return AgentResponse.success(
                data={
                    "documents_required": deduped,
                    "documents_available": available,
                    "documents_missing": missing,
                    "document_checklist": checklist,
                    "guidance": guidance,
                    "total_documents": total,
                    "available_count": available_count,
                    "missing_count": missing_count,
                    "readiness_score": round(readiness_score, 2),
                },
                message=f"Processed {total} unique documents: "
                        f"{available_count} available, {missing_count} missing"
            )

        except Exception as e:
            logger.error(f"Document processing error: {e}", exc_info=True)
            return AgentResponse.error(f"Document processing failed: {str(e)}")

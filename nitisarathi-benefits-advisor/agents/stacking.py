"""
Stacking Agent - Deterministic conflict resolution and stack detection.

Resolves scheme conflicts at per-member level and detects beneficial scheme stacks.
NO LLM - pure deterministic logic.
"""

import json
import logging
import os
from collections import defaultdict
from itertools import combinations
from typing import Any, Dict, List, Optional, Set, Tuple

from agents.contracts import AgentResponse

logger = logging.getLogger(__name__)

# Frequency multipliers for annual benefit calculation
FREQUENCY_MULTIPLIERS = {
    "monthly": 12,
    "quarterly": 4,
    "yearly": 1,
    "annual": 1,
    "one-time": 1,
    "one_time": 1,
    "lump_sum": 1,
}


# Benefit types that are not cash in hand: shown separately as cover / loan access
INSURANCE_TYPES = {"insurance", "cover"}
LOAN_TYPES = {"loan", "credit"}
NON_CASH_TYPES = INSURANCE_TYPES | LOAN_TYPES | {
    "in_kind", "service", "savings", "employment", "future_pension", "registration", "account", "food",
}


class StackingAgent:
    """
    Deterministic agent for scheme conflict resolution and stack detection.

    Responsibilities:
    1. Build conflict graph from stacking_map.json + scheme conflicts_with fields
    2. Resolve per-member conflicts (highest eligibility_score wins)
    3. Calculate total annual benefit
    4. Detect matching stacks with progress tracking
    """

    def __init__(self, stacking_map_path: str = None, document_registry_path: str = None):
        """
        Initialize StackingAgent.

        Args:
            stacking_map_path: Path to stacking_map.json. If None, uses default.
            document_registry_path: Path to document_registry.json. If None, uses default.
        """
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        if stacking_map_path is None:
            stacking_map_path = os.path.join(base_dir, "data", "stacking_map.json")
        if document_registry_path is None:
            document_registry_path = os.path.join(base_dir, "data", "document_registry.json")

        self.stacking_map_path = stacking_map_path
        self.stacking_map = self._load_stacking_map()
        self.document_registry = self._load_document_registry(document_registry_path)

        # Will be set during process() for use by helper methods
        self.eligible_schemes: List[Dict[str, Any]] = []

    def _load_stacking_map(self) -> Dict[str, Any]:
        """Load stacking_map.json with fallback to empty defaults."""
        try:
            if os.path.exists(self.stacking_map_path):
                with open(self.stacking_map_path, "r") as f:
                    return json.load(f)
            else:
                logger.warning(f"Stacking map not found at {self.stacking_map_path}")
                return {"stacks": [], "conflicts": [], "document_unlocks": []}
        except Exception as e:
            logger.error(f"Failed to load stacking map: {e}")
            return {"stacks": [], "conflicts": [], "document_unlocks": []}

    def _load_document_registry(self, path: str) -> Dict[str, Any]:
        """Load document_registry.json with fallback to empty defaults."""
        try:
            if os.path.exists(path):
                with open(path, "r") as f:
                    return json.load(f)
            else:
                logger.warning(f"Document registry not found at {path}")
                return {"documents": []}
        except Exception as e:
            logger.error(f"Failed to load document registry: {e}")
            return {"documents": []}

    def _resolve_scheme_names(self, scheme_ids: List[str]) -> List[str]:
        """Resolve scheme IDs to display names."""
        names = []
        for sid in scheme_ids:
            # Look up in eligible_schemes if available
            scheme = next((s for s in self.eligible_schemes if s.get("scheme_id") == sid), None)
            if scheme:
                names.append(scheme.get("scheme_name", scheme.get("name", sid)))
            else:
                names.append(sid)  # Fallback to ID
        return names

    def _resolve_doc_names(self, doc_types: List[str]) -> List[str]:
        """Resolve doc_types to display names."""
        names = []
        for doc in doc_types:
            doc_info = next(
                (d for d in self.document_registry.get("documents", []) if d.get("doc_type") == doc),
                None
            )
            if doc_info:
                names.append(doc_info.get("name", doc))
            else:
                # Fallback: convert snake_case to Title Case
                names.append(doc.replace("_", " ").title())
        return names

    def _build_conflict_graph(self) -> Dict[str, Set[str]]:
        """
        Build bidirectional conflict graph from stacking_map conflicts.

        Returns:
            Dict mapping scheme_id to set of conflicting scheme_ids
        """
        conflict_graph: Dict[str, Set[str]] = defaultdict(set)

        for conflict in self.stacking_map.get("conflicts", []):
            scheme_a = conflict.get("scheme_a", "")
            scheme_b = conflict.get("scheme_b", "")
            reason = conflict.get("reason", "")

            if scheme_a and scheme_b:
                conflict_graph[scheme_a].add(scheme_b)
                conflict_graph[scheme_b].add(scheme_a)
                logger.debug(f"Conflict: {scheme_a} <-> {scheme_b}: {reason}")

        return conflict_graph

    def _merge_scheme_conflicts(
        self,
        eligible_schemes: List[Dict[str, Any]],
        conflict_graph: Dict[str, Set[str]]
    ) -> Dict[str, Set[str]]:
        """
        Merge scheme.conflicts_with fields into the conflict graph.

        Args:
            eligible_schemes: List of eligible scheme dicts
            conflict_graph: Existing conflict graph from stacking_map

        Returns:
            Updated conflict graph
        """
        for scheme in eligible_schemes:
            scheme_id = scheme.get("scheme_id", "")
            conflicts_with = scheme.get("conflicts_with", [])

            for conflicting_id in conflicts_with:
                if conflicting_id:
                    conflict_graph[scheme_id].add(conflicting_id)
                    conflict_graph[conflicting_id].add(scheme_id)

        return conflict_graph

    def _get_qualifying_members(self, scheme: Dict[str, Any]) -> Set[str]:
        """
        Get set of qualifying member IDs for a scheme.

        Falls back to household-level if no qualifying_members specified.
        """
        members = scheme.get("qualifying_members", [])
        if not members:
            # Treat as household-level
            return {"__household__"}
        return set(members)

    def _annualize_scheme_benefit(self, scheme: Dict[str, Any]) -> Dict[str, float]:
        """
        Normalize scheme benefit into cash-equivalent dimensions.

        Returns:
            Dict with annual_cash, one_time, in_kind_estimate, annualized_total
        """
        raw_amount = scheme.get("benefit_amount", 0)
        try:
            amount = float(raw_amount) if raw_amount is not None else 0.0
        except (TypeError, ValueError):
            amount = 0.0

        frequency = (scheme.get("benefit_frequency") or "").lower().strip()
        benefit_type = (scheme.get("benefit_type") or "").lower().strip()

        multiplier = FREQUENCY_MULTIPLIERS.get(frequency, 1)
        annual_cash = amount * multiplier
        one_time = 0.0
        in_kind_estimate = 0.0

        if frequency in {"one-time", "one_time", "lump_sum"}:
            one_time = amount
            # Keep recurring annual cash strictly separate from one-time grants/subsidies.
            annual_cash = 0.0

        future_pension_annual = 0.0
        if benefit_type in NON_CASH_TYPES:
            # Cover, loans, future pensions and in-kind support are not cash in hand
            annual_cash = 0.0
            one_time = 0.0
            if benefit_type == "future_pension":
                future_pension_annual = amount * multiplier
                in_kind_estimate = max(future_pension_annual * 0.25, 1000.0 if amount <= 0 else 0.0)
            elif benefit_type in LOAN_TYPES:
                # Value of cheap credit ~ interest saved; keeps loans from dominating ranking
                in_kind_estimate = max(amount * 0.04, 1000.0)
            else:
                # Conservative proxy so non-cash schemes contribute to ranking.
                in_kind_estimate = max(amount * 0.25, 1000.0 if amount <= 0 else 0.0)

        annualized_total = annual_cash + (0.25 * one_time) + in_kind_estimate

        return {
            "annual_cash": annual_cash,
            "one_time": one_time,
            "future_pension_annual": future_pension_annual,
            "in_kind_estimate": in_kind_estimate,
            "annualized_total": annualized_total,
        }

    def _scheme_weight(self, scheme: Dict[str, Any]) -> float:
        """Weighted objective score used by optimizer."""
        normalized = self._annualize_scheme_benefit(scheme)
        eligibility_score = float(scheme.get("eligibility_score", 0) or 0)
        priority_rank = int(scheme.get("priority_rank", 50) or 50)
        priority_bonus = max(0, 100 - priority_rank) * 10
        return normalized["annualized_total"] + (eligibility_score * 1000) + priority_bonus

    def _effective_conflict_edges(
        self,
        scheme_map: Dict[str, Dict[str, Any]],
        conflict_graph: Dict[str, Set[str]],
    ) -> Set[Tuple[str, str]]:
        """
        Build effective conflict edges after member-overlap filtering.

        A conflict is enforced only when the same member/household competes.
        """
        edges: Set[Tuple[str, str]] = set()
        scheme_ids = set(scheme_map.keys())
        for scheme_id_a in scheme_ids:
            for scheme_id_b in conflict_graph.get(scheme_id_a, set()):
                if scheme_id_b not in scheme_ids or scheme_id_a == scheme_id_b:
                    continue
                pair = tuple(sorted((scheme_id_a, scheme_id_b)))
                if pair in edges:
                    continue

                members_a = self._get_qualifying_members(scheme_map[scheme_id_a])
                members_b = self._get_qualifying_members(scheme_map[scheme_id_b])
                if members_a & members_b:
                    edges.add(pair)
        return edges

    def _connected_components(
        self,
        nodes: Set[str],
        edges: Set[Tuple[str, str]]
    ) -> List[Set[str]]:
        """Get connected components for an undirected graph."""
        adjacency: Dict[str, Set[str]] = {n: set() for n in nodes}
        for a, b in edges:
            adjacency[a].add(b)
            adjacency[b].add(a)

        seen: Set[str] = set()
        components: List[Set[str]] = []
        for node in nodes:
            if node in seen:
                continue
            stack = [node]
            component = set()
            while stack:
                cur = stack.pop()
                if cur in seen:
                    continue
                seen.add(cur)
                component.add(cur)
                stack.extend(adjacency.get(cur, []))
            components.append(component)
        return components

    def _is_independent_subset(
        self,
        subset: Set[str],
        component_edges: Set[Tuple[str, str]]
    ) -> bool:
        for a, b in component_edges:
            if a in subset and b in subset:
                return False
        return True

    def _resolve_conflicts(
        self,
        eligible_schemes: List[Dict[str, Any]],
        conflict_graph: Dict[str, Set[str]]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Resolve conflicts at per-member level.

        For each conflict pair:
        - If SAME member qualifies for both: keep higher eligibility_score
        - If DIFFERENT members: keep both schemes

        Args:
            eligible_schemes: List of eligible scheme dicts
            conflict_graph: Bidirectional conflict graph

        Returns:
            Tuple of (final_schemes, conflicts_resolved)
        """
        # Build scheme lookup
        scheme_map = {s.get("scheme_id"): s for s in eligible_schemes}
        scheme_ids = {sid for sid in scheme_map.keys() if sid}
        effective_edges = self._effective_conflict_edges(scheme_map, conflict_graph)
        removed_schemes: Dict[str, Dict[str, Any]] = {}
        selected_ids: Set[str] = set()

        # Optimize each connected component independently.
        components = self._connected_components(scheme_ids, effective_edges)
        for component in components:
            component_edges = {
                edge for edge in effective_edges
                if edge[0] in component and edge[1] in component
            }

            if not component_edges:
                selected_ids.update(component)
                continue

            nodes = sorted(component)
            best_subset: Set[str] = set()
            best_score = -1.0

            # Components are small in current catalog; brute force is safe.
            for r in range(len(nodes) + 1):
                for combo in combinations(nodes, r):
                    subset = set(combo)
                    if not self._is_independent_subset(subset, component_edges):
                        continue
                    score = sum(self._scheme_weight(scheme_map[sid]) for sid in subset)
                    if score > best_score:
                        best_score = score
                        best_subset = subset

            selected_ids.update(best_subset)

            # Record dropped alternatives for visibility.
            for sid in component:
                if sid in best_subset:
                    continue
                conflicting_kept = [
                    other for other in best_subset
                    if tuple(sorted((sid, other))) in component_edges
                ]
                kept_id = conflicting_kept[0] if conflicting_kept else None
                kept_scheme = scheme_map.get(kept_id) if kept_id else {}
                removed_schemes[sid] = {
                    "removed_scheme_id": sid,
                    "removed_scheme_name": scheme_map[sid].get("scheme_name", sid),
                    "kept_scheme_id": kept_id,
                    "kept_scheme_name": (kept_scheme or {}).get("scheme_name", kept_id),
                    "reason": self._get_conflict_reason(sid, kept_id) if kept_id else "Optimization selected better bundle",
                    "member_id": "household",
                    "alternative_available": True,
                }

        final_schemes = [scheme_map[sid] for sid in selected_ids if sid in scheme_map]
        final_schemes.sort(key=self._scheme_weight, reverse=True)
        conflicts_resolved = list(removed_schemes.values())
        return final_schemes, conflicts_resolved

    def _apply_policy_caps(
        self,
        schemes: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Enforce optional stacking policies like per-category caps.
        """
        policies = self.stacking_map.get("policies", [])
        if not policies:
            return schemes, []

        kept = list(schemes)
        removed: List[Dict[str, Any]] = []

        # 1) exclusive_category from scheme metadata.
        by_exclusive: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for scheme in kept:
            category = (scheme.get("exclusive_category") or "").strip()
            if category:
                by_exclusive[category].append(scheme)
        for ex_cat, items in by_exclusive.items():
            if len(items) <= 1:
                continue
            items_sorted = sorted(items, key=self._scheme_weight, reverse=True)
            winner = items_sorted[0]
            for loser in items_sorted[1:]:
                if loser in kept:
                    kept.remove(loser)
                    removed.append({
                        "removed_scheme_id": loser.get("scheme_id"),
                        "removed_scheme_name": loser.get("scheme_name", loser.get("scheme_id")),
                        "kept_scheme_id": winner.get("scheme_id"),
                        "kept_scheme_name": winner.get("scheme_name", winner.get("scheme_id")),
                        "reason": f"Only one scheme allowed in exclusive category '{ex_cat}'",
                        "member_id": "household",
                        "alternative_available": True
                    })

        # 2) policy-driven caps from stacking_map.
        for policy in policies:
            ptype = (policy.get("type") or "").lower()
            category = (policy.get("category") or "").lower()
            provider_filter = (policy.get("provider_type") or "").lower()
            if not ptype or not category:
                continue

            category_items = [
                s for s in kept
                if (s.get("category") or "").lower() == category
                and (not provider_filter or (s.get("provider_type") or "").lower() == provider_filter)
            ]
            if len(category_items) <= 1:
                continue
            category_items = sorted(category_items, key=self._scheme_weight, reverse=True)

            if ptype == "category_max_count":
                max_count = int(policy.get("max_count", 1))
                keep_set = set(s.get("scheme_id") for s in category_items[:max_count])
                leader = category_items[0]
                for item in category_items:
                    if item.get("scheme_id") in keep_set:
                        continue
                    kept.remove(item)
                    removed.append({
                        "removed_scheme_id": item.get("scheme_id"),
                        "removed_scheme_name": item.get("scheme_name", item.get("scheme_id")),
                        "kept_scheme_id": leader.get("scheme_id"),
                        "kept_scheme_name": leader.get("scheme_name", leader.get("scheme_id")),
                        "reason": f"Policy cap: max {max_count} scheme(s) in category '{category}'",
                        "member_id": "household",
                        "alternative_available": True
                    })

            if ptype == "category_max_annual_benefit":
                max_annual = float(policy.get("max_annual_benefit", 0) or 0)
                running = 0.0
                leader = category_items[0]
                for item in category_items:
                    annual = self._annualize_scheme_benefit(item)["annual_cash"]
                    if running + annual <= max_annual or running == 0:
                        running += annual
                        continue
                    kept.remove(item)
                    removed.append({
                        "removed_scheme_id": item.get("scheme_id"),
                        "removed_scheme_name": item.get("scheme_name", item.get("scheme_id")),
                        "kept_scheme_id": leader.get("scheme_id"),
                        "kept_scheme_name": leader.get("scheme_name", leader.get("scheme_id")),
                        "reason": f"Policy cap: category '{category}' annual limit Rs {int(max_annual):,}",
                        "member_id": "household",
                        "alternative_available": True
                    })

        kept.sort(key=self._scheme_weight, reverse=True)
        return kept, removed

    def _estimate_lifetime_amount(
        self,
        scheme: Dict[str, Any],
        normalized: Dict[str, float],
        head_age: Optional[int],
    ) -> float:
        """Conservative, factual lifetime direct cash/pension estimate (excludes loans & insurance cover)."""
        benefit_type = (scheme.get("benefit_type") or "").lower()
        sid = scheme.get("scheme_id") or ""
        one_time = float(normalized.get("one_time") or 0.0)
        annual_cash = float(normalized.get("annual_cash") or 0.0)
        future_pension = float(normalized.get("future_pension_annual") or 0.0)

        total = one_time
        if future_pension > 0:
            # 20-year standard post-retirement horizon (age 60 to 80)
            total += future_pension * 20
        if annual_cash > 0:
            if sid == "TECH-002":
                years = 1  # DST NIDHI-EIR fellowship is capped at 12 months
            elif benefit_type == "scholarship":
                years = 4
            elif benefit_type == "subsidy" or sid.startswith(("STARTUP-", "EXPORT-", "ENERGY-", "TECH-", "MFG-")):
                years = 3
            elif benefit_type == "pension":
                years = min(max(80 - (head_age or 65), 10), 20)
            else:
                years = min(max(80 - (head_age or 40), 10), 20)
            total += annual_cash * years
        return total

    def _build_benefit_breakdown(
        self,
        schemes: List[Dict[str, Any]],
        profile: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Build normalized benefit breakdown with monthly, annual, one-time, lifetime, loan & cover."""
        members = (profile or {}).get("family_members") or []
        head = next((m for m in members if m.get("relationship") == "self"), members[0] if members else {})
        head_age = head.get("age") if isinstance(head.get("age"), int) else None

        annual_cash = 0.0
        one_time = 0.0
        in_kind = 0.0
        future_pension_annual = 0.0
        estimated_lifetime = 0.0
        insurance_cover = 0.0
        loan_access = 0.0
        per_scheme = []
        contributors: Dict[str, List[Dict[str, Any]]] = {
            "monthly": [],
            "one_time": [],
            "future_pension": [],
            "lifetime": [],
            "loans": [],
            "insurance": [],
        }
        for scheme in schemes:
            normalized = self._annualize_scheme_benefit(scheme)
            annual_cash += normalized["annual_cash"]
            one_time += normalized["one_time"]
            in_kind += normalized["in_kind_estimate"]
            future_pension_annual += normalized.get("future_pension_annual", 0.0)
            lifetime_amt = self._estimate_lifetime_amount(scheme, normalized, head_age)
            estimated_lifetime += lifetime_amt
            benefit_type = (scheme.get("benefit_type") or "").lower()
            amount = float(scheme.get("benefit_amount") or 0)
            sname = scheme.get("scheme_name", scheme.get("scheme_id"))
            sname_hi = scheme.get("name_hi") or ""
            sid = scheme.get("scheme_id")
            if benefit_type in INSURANCE_TYPES:
                insurance_cover += amount
                if amount > 0:
                    contributors["insurance"].append({
                        "scheme_id": sid, "scheme_name": sname, "name_hi": sname_hi, "amount": int(round(amount))
                    })
            elif benefit_type in LOAN_TYPES:
                loan_access += amount
                if amount > 0:
                    contributors["loans"].append({
                        "scheme_id": sid, "scheme_name": sname, "name_hi": sname_hi, "amount": int(round(amount))
                    })
            if normalized["annual_cash"] > 0:
                contributors["monthly"].append({
                    "scheme_id": sid,
                    "scheme_name": sname,
                    "name_hi": sname_hi,
                    "amount_yearly": int(round(normalized["annual_cash"])),
                    "amount_monthly": int(round(normalized["annual_cash"] / 12)),
                })
            if normalized["one_time"] > 0:
                contributors["one_time"].append({
                    "scheme_id": sid, "scheme_name": sname, "name_hi": sname_hi,
                    "amount": int(round(normalized["one_time"])),
                })
            if normalized.get("future_pension_annual", 0.0) > 0:
                pen_yr = float(normalized["future_pension_annual"])
                contributors["future_pension"].append({
                    "scheme_id": sid,
                    "scheme_name": sname,
                    "name_hi": sname_hi,
                    "amount_yearly": int(round(pen_yr)),
                    "amount_monthly": int(round(pen_yr / 12)),
                })
            if lifetime_amt > 0:
                contributors["lifetime"].append({
                    "scheme_id": sid, "scheme_name": sname, "name_hi": sname_hi,
                    "amount": int(round(lifetime_amt)),
                })
            per_scheme.append({
                "scheme_id": sid,
                "scheme_name": sname,
                "name_hi": sname_hi,
                **normalized,
                "estimated_lifetime": lifetime_amt,
            })

        contributors["monthly"].sort(key=lambda x: x["amount_yearly"], reverse=True)
        contributors["one_time"].sort(key=lambda x: x["amount"], reverse=True)
        contributors["future_pension"].sort(key=lambda x: x["amount_yearly"], reverse=True)
        contributors["lifetime"].sort(key=lambda x: x["amount"], reverse=True)
        contributors["loans"].sort(key=lambda x: x["amount"], reverse=True)
        contributors["insurance"].sort(key=lambda x: x["amount"], reverse=True)

        direct_total = int(annual_cash + one_time)
        total_package = int(direct_total + loan_access + insurance_cover)
        return {
            "monthly_cash": int(round(annual_cash / 12)),
            "annual_cash": int(annual_cash),
            "one_time": int(one_time),
            "direct_total": direct_total,
            "future_pension_monthly": int(round(future_pension_annual / 12)),
            "future_pension_annual": int(future_pension_annual),
            "estimated_lifetime_benefit": int(estimated_lifetime),
            "in_kind_estimate": int(in_kind),
            "normalized_total": int(annual_cash + (0.25 * one_time) + in_kind),
            "insurance_cover": int(insurance_cover),
            "loan_access": int(loan_access),
            "total_package": total_package,
            "contributors": contributors,
            "per_scheme": per_scheme,
        }

    def _build_application_plan(self, schemes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Return prioritized apply order with destination and docs."""
        category_priority = {
            "health": 1,
            "housing": 2,
            "pension": 3,
            "agriculture": 4,
            "women": 5,
            "education": 6,
            "employment": 7,
            "social_security": 8,
        }
        ordered = sorted(
            schemes,
            key=lambda s: (
                category_priority.get((s.get("category") or "").lower(), 99),
                -self._scheme_weight(s),
            ),
        )
        plan = []
        for index, scheme in enumerate(ordered, start=1):
            app = scheme.get("application", {}) or {}
            raw_docs = scheme.get("documents_required", []) or []
            docs = []
            for doc in raw_docs:
                if isinstance(doc, str):
                    docs.append(doc)
                elif isinstance(doc, dict):
                    docs.append(doc.get("name") or doc.get("doc_type"))
            plan.append({
                "priority": index,
                "scheme_id": scheme.get("scheme_id"),
                "scheme_name": scheme.get("scheme_name", scheme.get("scheme_id")),
                "category": scheme.get("category"),
                "visit_office": app.get("offline_office", "Nearest CSC / Panchayat office"),
                "apply_online": app.get("portal"),
                "required_documents": [d for d in docs if d],
            })
        return plan

    def _get_conflict_reason(self, scheme_a: str, scheme_b: str) -> Optional[str]:
        """Get conflict reason from stacking_map."""
        for conflict in self.stacking_map.get("conflicts", []):
            if (conflict.get("scheme_a") == scheme_a and conflict.get("scheme_b") == scheme_b) or \
               (conflict.get("scheme_a") == scheme_b and conflict.get("scheme_b") == scheme_a):
                return conflict.get("reason")
        return None

    def _calculate_total_annual_benefit(self, final_schemes: List[Dict[str, Any]]) -> int:
        """
        Calculate total annual benefit from all schemes.

        Frequency conversion:
        - monthly * 12
        - quarterly * 4
        - yearly/annual * 1
        - one-time/lump_sum * 1

        Returns:
            Total annual benefit in rupees
        """
        total = 0

        for scheme in final_schemes:
            if (scheme.get("benefit_type") or "").lower() in NON_CASH_TYPES:
                continue  # cover / loans are reported separately, not as cash
            raw_amount = scheme.get("benefit_amount", 0)
            try:
                amount = float(raw_amount) if raw_amount is not None else 0.0
            except (TypeError, ValueError):
                amount = 0.0
            frequency = scheme.get("benefit_frequency", "").lower().strip()

            # Get multiplier (default to 1 for unknown frequencies)
            multiplier = FREQUENCY_MULTIPLIERS.get(frequency, 1)

            annual_amount = amount * multiplier
            total += annual_amount

            logger.debug(
                f"Scheme {scheme.get('scheme_id')}: "
                f"{amount} x {multiplier} ({frequency}) = {annual_amount}"
            )

        return int(total)

    def _detect_stacks(
        self,
        final_schemes: List[Dict[str, Any]],
        profile: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Detect matching stacks and show progress toward completing them.

        Args:
            final_schemes: List of final scheme dicts after conflict resolution
            profile: User profile for generating unlock hints

        Returns:
            List of stack detection results
        """
        stacks_detected = []
        final_scheme_ids = {s.get("scheme_id") for s in final_schemes}
        track = (profile or {}).get("track") or ("startup" if (profile or {}).get("startup") else "family")

        for stack in self.stacking_map.get("stacks", []):
            if (stack.get("track") or "family") != track:
                continue
            stack_id = stack.get("stack_id", "")
            stack_name = stack.get("name", stack_id)
            stack_schemes = set(stack.get("schemes", []))
            prereq_docs = stack.get("prerequisite_docs", [])

            if not stack_schemes:
                continue

            # Find matched and missing schemes
            matched_schemes = final_scheme_ids & stack_schemes
            missing_schemes = stack_schemes - final_scheme_ids

            # Only include stacks with at least 1 match
            if not matched_schemes:
                continue

            is_complete = len(missing_schemes) == 0

            # Generate unlock hint for incomplete stacks
            unlock_hint = ""
            if not is_complete:
                unlock_hint = self._generate_unlock_hint(
                    missing_schemes=list(missing_schemes),
                    prereq_docs=prereq_docs,
                    profile=profile
                )

            stack_result = {
                "stack_id": stack_id,
                "stack_name": stack_name,
                "stack_name_hi": stack.get("name_hi", ""),
                "description": stack.get("description", ""),
                "matched_schemes": list(matched_schemes),
                "total_in_stack": len(stack_schemes),
                "is_complete": is_complete,
                "missing_schemes": list(missing_schemes),
                "unlock_hint": unlock_hint,
                "combined_benefit": stack.get("combined_benefit", ""),
                "target_profile": stack.get("target_profile", ""),
            }

            stacks_detected.append(stack_result)

            logger.info(
                f"Stack {stack_id}: {len(matched_schemes)}/{len(stack_schemes)} "
                f"{'COMPLETE' if is_complete else 'partial'}"
            )

        # Sort by completeness (complete first) then by match count
        stacks_detected.sort(
            key=lambda s: (-int(s["is_complete"]), -len(s["matched_schemes"]))
        )

        return stacks_detected

    def _generate_unlock_hint(
        self,
        missing_schemes: List[str],
        prereq_docs: List[str],
        profile: Dict[str, Any]
    ) -> str:
        """
        Generate document suggestions to unlock missing schemes.

        Args:
            missing_schemes: List of missing scheme IDs
            prereq_docs: List of prerequisite documents for the stack
            profile: User profile

        Returns:
            Human-readable unlock hint
        """
        # Get user's available documents
        user_docs = set()
        for member in profile.get("family_members", []):
            user_docs.update(member.get("documents_held", []))

        # Find missing prerequisite documents
        missing_docs = [doc for doc in prereq_docs if doc not in user_docs]

        # Check document_unlocks for high-value documents
        high_value_docs = []
        for unlock in self.stacking_map.get("document_unlocks", []):
            doc = unlock.get("document", "")
            if doc in missing_docs and unlock.get("priority") == "high":
                high_value_docs.append(doc)

        # Build hint
        hints = []

        if high_value_docs:
            doc_display = self._resolve_doc_names(high_value_docs[:3])  # Limit to 3
            hints.append(f"Get {', '.join(doc_display)} to unlock more schemes")

        if missing_schemes:
            scheme_display = self._resolve_scheme_names(missing_schemes[:2])  # Limit to 2
            hints.append(f"Missing: {', '.join(scheme_display)}")

        return ". ".join(hints) if hints else ""

    def process(
        self,
        eligible_schemes: List[Dict[str, Any]],
        profile: Dict[str, Any]
    ) -> AgentResponse:
        """
        Process eligible schemes: resolve conflicts, detect stacks, calculate benefits.

        Args:
            eligible_schemes: List of eligible scheme dicts from EligibilityAgent
            profile: User profile dict

        Returns:
            AgentResponse with final_schemes, total_annual_benefit,
            conflicts_resolved, stacks_detected
        """
        try:
            # Store eligible_schemes for use by resolver methods
            self.eligible_schemes = eligible_schemes

            # Handle empty input
            if not eligible_schemes:
                return AgentResponse.success(
                    data={
                        "final_schemes": [],
                        "total_annual_benefit": 0,
                        "conflicts_resolved": [],
                        "stacks_detected": []
                    },
                    message="No eligible schemes to process"
                )

            logger.info(f"Processing {len(eligible_schemes)} eligible schemes")

            # Step 1: Build conflict graph from stacking_map
            conflict_graph = self._build_conflict_graph()

            # Step 2: Merge scheme.conflicts_with fields
            conflict_graph = self._merge_scheme_conflicts(eligible_schemes, conflict_graph)

            logger.debug(
                f"Conflict graph has {len(conflict_graph)} entries "
                f"with {sum(len(v) for v in conflict_graph.values())//2} unique conflicts"
            )

            # Step 3: Resolve per-member conflicts
            final_schemes, conflicts_resolved = self._resolve_conflicts(
                eligible_schemes, conflict_graph
            )

            logger.info(
                f"Conflict resolution: {len(eligible_schemes)} -> {len(final_schemes)} schemes, "
                f"{len(conflicts_resolved)} conflicts resolved"
            )

            # Step 4: Apply category/policy caps
            capped_final_schemes, policy_removed = self._apply_policy_caps(final_schemes)
            conflicts_resolved.extend(policy_removed)

            # Step 5: Calculate total annual benefit
            total_annual_benefit = self._calculate_total_annual_benefit(capped_final_schemes)
            benefit_breakdown = self._build_benefit_breakdown(capped_final_schemes, profile=profile)

            # Step 6: Detect matching stacks
            stacks_detected = self._detect_stacks(capped_final_schemes, profile)
            application_plan = self._build_application_plan(capped_final_schemes)

            logger.info(
                f"Stacking complete: {len(capped_final_schemes)} schemes, "
                f"Rs {total_annual_benefit:,} annual benefit, "
                f"{len(stacks_detected)} stacks detected"
            )

            return AgentResponse.success(
                data={
                    "final_schemes": capped_final_schemes,
                    "total_annual_benefit": total_annual_benefit,
                    "conflicts_resolved": conflicts_resolved,
                    "stacks_detected": stacks_detected,
                    "benefit_breakdown": benefit_breakdown,
                    "application_plan": application_plan,
                    "optimization_summary": {
                        "optimized_for": "max_benefit_with_conflict_and_policy_constraints",
                        "selected_count": len(capped_final_schemes),
                        "dropped_count": len(conflicts_resolved),
                    },
                },
                message=f"Processed {len(eligible_schemes)} schemes: "
                        f"{len(capped_final_schemes)} final, {len(conflicts_resolved)} conflicts resolved"
            )

        except Exception as e:
            logger.error(f"Stacking agent error: {e}", exc_info=True)
            return AgentResponse.error(f"Stacking processing failed: {str(e)}")

# Eligibility Engine

`agents/eligibility_engine.py` decides eligibility deterministically, with no LLM involved. The input is a scheme dictionary and a profile; the output is a `SchemeEvaluationResult`.

## Rule format (scheme JSON v1 — `data/schemes/*.json`)

```json
"eligibility": {
  "hard_rules": [
    {"field": "household.ration_card_type", "operator": "in", "value": ["BPL", "Antyodaya"]},
    {"field": "member.gender",  "operator": "==", "value": "female"},
    {"field": "member.is_widow","operator": "==", "value": true},
    {"field": "member.age",     "operator": ">=", "value": 40}
  ],
  "soft_rules": [ {"field": "...", "operator": "...", "value": ..., "weight": 1.0} ],
  "exclusions": ["receiving_other_pension", "remarried"]
}
```

- **Field prefix decides scope:** `member.*` is evaluated per family member, `household.*` against `profile.household`, and `location.*` against `profile.location`.
- **Operators (`RuleOperator`):** `== != > >= < <= in not_in exists not_exists contains`.
- **OR groups:** `{"condition": "OR", "rules": [...]}` passes if any sub-rule passes. A member sub-rule passes if any family member meets it. Example: PM-JAY is BPL/Antyodaya **or** someone aged 70+.
- **Exclusions** are either inline rules (`{"field", "operator", "value"}`) or names. `EXCLUSION_FIELD_MAP` translates each name into a field check, for example:
  - `receiving_other_pension` → `member.receiving_pension == True`
  - `remarried` → `member.is_remarried == True`
  - `income_tax_payer` → `household.is_income_tax_payer == True`
  - `government_employee` → `member.is_govt_employee == True`
  - `pension_above_10000` → `household.pension_amount > 10000`
- `eligibility_code` in the scheme JSON is a human-readable Python snippet that documents the rule. **It is never executed.**

## Algorithm — `evaluate_scheme_eligibility(scheme, profile)`

1. `normalize_profile_for_rules(profile)` aligns field names and types.
2. Splits the hard rules into member, household and location rules.
3. **Household rules:** all must pass. A missing field is recorded in `missing_fields` and counts as not passed.
4. **Location rules:** same as household rules.
5. **Member rules:** each member is evaluated against *all* member rules, and members who pass every rule become `qualifying_members`. If no member qualifies, the member rules are marked as failed. If the scheme has no member rules, every member qualifies (household-level scheme).
6. **Exclusions:** the first exclusion that triggers makes the scheme ineligible.
7. **Eligible** = household pass AND location pass AND at least one qualifying member AND no exclusion.
8. **Score** = weighted fraction of soft rules passed, where member soft rules are checked only against qualifying members. A scheme with no soft rules scores 1.0, and an ineligible scheme scores 0.0.
9. **Missing fields:** household and location gaps are always reported. Member gaps are reported only if nobody qualified.

The result fields are `scheme_id, scheme_name, is_eligible, eligibility_score, qualifying_members (indices), qualifying_member_names, passed_hard_rules, failed_hard_rules, soft_rules_results, exclusion_triggered, missing_fields`.

## Near-miss and alternates (`agents/eligibility.py`)

```
near_miss_score = |passed_hard_rules| / (|passed| + |failed|)
threshold = 0.5 if scheme.category == requested_category (or none requested) else 0.7
```

A scheme that clears the threshold is returned only if every failed rule has an honest, practical step (`_practical_step`, Hindi `_practical_step_hi`): income reaching a minimum, land recorded in your name, or opening a bank account. Rules about income limits, age, caste, family situation or location have no step, so those schemes are not suggested ("lower your income" is never advice).

## Plain-language reasons and conditions (`agents/reasons.py`)

No LLM; the output is exact and instant, in English or Hindi.

| Function | Used for | Example (hi) |
|----------|----------|--------------|
| `scheme_reasons(scheme, profile, qualifying, lang)` | "Why you qualify" on each eligible scheme | "आपकी ज़मीन (1 एकड़) 5 एकड़ या उससे कम है" |
| `condition_text(rule, lang)` / `scheme_conditions(scheme, lang)` | Browse page "conditions", and "not yet, it needs: …" | "परिवार की सालाना आय ₹2,50,000 से कम होनी चाहिए", "उम्र 18 से 40 साल" |
| `exclusion_text(exclusion, lang)` | Browse page "not for" | "आयकर देते हैं" |

How rules become text:
- Member rules are grouped per qualifying person (up to two are shown), and age bounds are merged into one range.
- For an OR group, the reason is the part that holds.

For a focused check that fails (`assistant._focus_result`), only the person-level conditions that the **closest** family member misses are listed, together with any household conditions that fail.

## Conflict optimisation (`agents/stacking.py`)

Conflicts are treated as a graph problem:

- Nodes are eligible schemes. Edges come from `stacking_map.conflicts` plus each scheme's `conflicts_with`, reduced to "effective" edges between schemes that are both eligible.
- For each connected component, the agent enumerates every subset, keeps the subsets with no conflicting pair (independent sets), and picks the one with the highest total weight. This is exponential in component size, but the catalogue is small and components hold 2–3 nodes.
- Category caps are then applied: `category_max_count`, `category_max_annual_benefit` and `exclusive_category`.

Example conflicts in the data: an old-age pension (PENSION-001) and a widow pension (PENSION-002) can't go to the same person; PENSION-001 also conflicts with PM-Kisan Maandhan (AGRI-005).

## Adding a new scheme

1. Create `data/schemes/<category>_<nnn>_<slug>.json` in the v1 format above, with `scheme_id` such as `HEALTH-004`. Fill in `benefit{type, amount, frequency, description}`, `documents_required[{doc_type, mandatory, description}]`, `application{portal, offline_office, process}`, `stacks_with` and `conflicts_with`. Add the Hindi twins too: `name_hi`, `ministry_hi`, `benefit.description_hi`, `application.offline_office_hi` / `process_hi`, `documents_required[].description_hi` (see [data-model.md](data-model.md)). If the rules use a new field, teach `agents/reasons.py` to describe it.
2. Use `doc_type` keys that exist in `data/document_registry.json`, or add new ones there.
3. If the scheme belongs in a bundle or conflicts with an existing scheme, update `data/stacking_map.json`.
4. Upload the data (see [deployment.md](deployment.md)) and make sure the scheme reaches the DynamoDB `nitisarathi-schemes` table, which is what the chat pipeline reads.
5. Add a scenario to `example.md` and test it through the chat.

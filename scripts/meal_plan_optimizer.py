"""Deterministic pantry-aware OR-Tools CP-SAT prototype for P0.22."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Iterable

from ortools.sat.python import cp_model

MONEY = Decimal("0.01")
VALID_MODES = {"CHEAPEST", "LOWEST_UNCERTAINTY", "BALANCED"}
VALID_STATUSES = {"OPTIMAL", "FEASIBLE", "INFEASIBLE", "INVALID", "ERROR"}
UNSELECTED_REASONS = {
    "HIGHER_OPTIMIZATION_COST", "HIGHER_NORMAL_PURCHASE_UNCERTAINTY", "BUDGET_LIMIT",
    "BLOCKER_LIMIT", "CATEGORY_CONCENTRATION", "EXCLUDED", "STABLE_TIE_BREAKER",
    "NOT_SELECTED_BY_OBJECTIVE",
}


def _decimal(value: object) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("boolean is not a decimal")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid decimal: {value!r}") from exc
    if not result.is_finite():
        raise ValueError(f"non-finite decimal: {value!r}")
    return result


def _cents(value: object) -> int:
    return int((_decimal(value) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _money(cents: int) -> str:
    return format((Decimal(cents) / 100).quantize(MONEY), ".2f")


def solver_status_name(status_code: int) -> str:
    return {cp_model.OPTIMAL: "OPTIMAL", cp_model.FEASIBLE: "FEASIBLE",
            cp_model.INFEASIBLE: "INFEASIBLE", cp_model.MODEL_INVALID: "INVALID",
            cp_model.UNKNOWN: "ERROR"}.get(status_code, "ERROR")


@dataclass(frozen=True)
class RecipeCandidate:
    recipe_id: str
    recipe_name: str
    retailer_id: str
    store_id: str
    known_purchase_cost_cents: int
    normal_purchase_blocker_count: int
    costed_normal_purchase_count: int
    automatic_pantry_check_items: tuple[dict[str, Any], ...] = ()
    conditional_pantry_check_items: tuple[dict[str, Any], ...] = ()
    age_restricted_items: tuple[dict[str, Any], ...] = ()
    recipe_category: str | None = None

    @property
    def automatic_pantry_check_count(self) -> int:
        return len(self.automatic_pantry_check_items)

    @property
    def conditional_pantry_check_count(self) -> int:
        return len(self.conditional_pantry_check_items)

    @property
    def age_restricted_ingredient_count(self) -> int:
        return len(self.age_restricted_items)

    @property
    def has_known_cost_contribution(self) -> bool:
        return self.costed_normal_purchase_count > 0


@dataclass(frozen=True)
class ObjectiveWeights:
    normalized_optimization_cost: int = 50
    normal_purchase_blocker_count: int = 30
    category_concentration: int = 20

    @classmethod
    def from_dict(cls, value: dict[str, Any] | None) -> "ObjectiveWeights":
        return cls(**(value or {}))


@dataclass(frozen=True)
class PlanRequest:
    plan_id: str
    objective_mode: str
    retailer_id: str
    store_id: str
    recipe_count: int
    maximum_optimization_budget: str
    maximum_normal_purchase_blocker_count: int
    minimum_costed_recipe_count: int
    excluded_recipe_ids: tuple[str, ...] = ()
    normal_purchase_blocker_penalty_cad: str = "10.00"
    objective_weights: ObjectiveWeights = field(default_factory=ObjectiveWeights)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "PlanRequest":
        data = dict(value)
        data["excluded_recipe_ids"] = tuple(data.get("excluded_recipe_ids", ()))
        data["objective_weights"] = ObjectiveWeights.from_dict(data.get("objective_weights"))
        return cls(**data)


@dataclass(frozen=True)
class SolverSettings:
    random_seed: int = 220
    num_search_workers: int = 1
    normalized_cost_scale: int = 1000


def validate_request(request: PlanRequest, candidates: Iterable[RecipeCandidate]) -> list[str]:
    rows = list(candidates)
    ids = [row.recipe_id for row in rows]
    errors: list[str] = []
    if len(ids) != len(set(ids)):
        errors.append("candidate recipe IDs must be unique")
    if request.objective_mode not in VALID_MODES:
        errors.append("unsupported objective_mode")
    if request.recipe_count <= 0 or request.recipe_count > len(rows):
        errors.append("recipe_count is outside the candidate range")
    unknown = sorted(set(request.excluded_recipe_ids) - set(ids))
    if unknown:
        errors.append(f"unknown excluded recipe IDs: {', '.join(unknown)}")
    if len(request.excluded_recipe_ids) != len(set(request.excluded_recipe_ids)):
        errors.append("excluded_recipe_ids contains duplicates")
    try:
        if _cents(request.maximum_optimization_budget) < 0:
            errors.append("maximum_optimization_budget must be non-negative")
        if _cents(request.normal_purchase_blocker_penalty_cad) <= 0:
            errors.append("normal_purchase_blocker_penalty_cad must be positive")
    except ValueError as exc:
        errors.append(str(exc))
    if request.maximum_normal_purchase_blocker_count < 0:
        errors.append("maximum_normal_purchase_blocker_count must be non-negative")
    if not 0 <= request.minimum_costed_recipe_count <= request.recipe_count:
        errors.append("minimum_costed_recipe_count is outside 0..recipe_count")
    if any(value < 0 for value in vars(request.objective_weights).values()):
        errors.append("objective weights must be non-negative")
    scoped = [r for r in rows if r.retailer_id == request.retailer_id and r.store_id == request.store_id]
    if len(scoped) < request.recipe_count:
        errors.append("retailer/store scope has too few candidates")
    return errors


def _empty_result(request: PlanRequest, status: str, warnings: list[str],
                  constraints: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "plan_id": request.plan_id, "objective_mode": request.objective_mode, "status": status,
        "retailer_id": request.retailer_id, "store_id": request.store_id,
        "selected_recipe_ids": [], "known_purchase_cost": None,
        "normal_purchase_blocker_count": None, "uncertainty_penalty": None,
        "optimization_cost": None, "costed_recipe_count": None,
        "automatic_pantry_check_count": 0, "conditional_pantry_check_count": 0,
        "age_restricted_ingredient_count": 0, "automatic_pantry_checks": [],
        "conditional_pantry_checks": [], "age_restricted_items": [],
        "objective_value": None, "constraint_results": constraints or {},
        "selection_explanations": [], "unselected_recipe_reasons": [], "warnings": warnings,
    }


def merge_pantry_checks(candidates: Iterable[RecipeCandidate], attribute: str) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for candidate in sorted(candidates, key=lambda row: row.recipe_id):
        for item in getattr(candidate, attribute):
            key = (str(item.get("canonical_id")), str(item.get("required_unit")))
            groups.setdefault(key, []).append({**item, "source_recipe_id": candidate.recipe_id})
    merged = []
    for _, items in sorted(groups.items()):
        quantities = [item.get("required_quantity") for item in items]
        known = all(value is not None for value in quantities)
        total = sum((_decimal(value) for value in quantities), Decimal(0)) if known else None
        first = items[0]
        sources = [{"recipe_id": item["source_recipe_id"], "line_index": item.get("line_index"),
                    "original_text": item.get("original_text"), "quantity": item.get("required_quantity"),
                    "unit": item.get("required_unit")} for item in items]
        merged.append({
            "canonical_id": first.get("canonical_id"), "canonical_name_en": first.get("canonical_name_en"),
            "canonical_name_fr": first.get("canonical_name_fr"),
            "required_quantity": format(total, "f") if total is not None else None,
            "required_unit": first.get("required_unit"), "source_requirements": sources,
            "source_recipe_ids": sorted({source["recipe_id"] for source in sources}),
            "source_line_indexes": [source["line_index"] for source in sources],
            "purchasing_policy": first.get("purchasing_policy"),
            "pantry_state": first.get("pantry_state"), "pantry_check_required": True,
            "included_in_base_cost": False, "consumed_cost": None, "purchase_cost": None,
            "package_count": None, "leftover_quantity": None, "message": first.get("message"),
            "warnings": [] if known else ["pantry_quantity_unknown"],
        })
    return merged


def _regulated_items(candidates: Iterable[RecipeCandidate]) -> list[dict[str, Any]]:
    result = []
    for candidate in sorted(candidates, key=lambda row: row.recipe_id):
        for item in candidate.age_restricted_items:
            result.append({
                "recipe_id": candidate.recipe_id, "line_index": item.get("line_index"),
                "canonical_id": item.get("canonical_id"), "canonical_name_en": item.get("canonical_name_en"),
                "canonical_name_fr": item.get("canonical_name_fr"), "original_text": item.get("original_text"),
                "required_quantity": item.get("required_quantity"), "required_unit": item.get("required_unit"),
                "purchasing_policy": item.get("purchasing_policy"), "age_restricted": True,
                "ingredient_cost_status": item.get("ingredient_cost_status"),
                "purchase_cost": item.get("purchase_cost"),
            })
    return result


def solve_meal_plan(request: PlanRequest, candidates: Iterable[RecipeCandidate],
                    settings: SolverSettings = SolverSettings()) -> dict[str, Any]:
    rows = sorted(candidates, key=lambda row: row.recipe_id)
    errors = validate_request(request, rows)
    if errors:
        return _empty_result(request, "INVALID", errors, {"request_valid": False})
    scoped = [row for row in rows if row.retailer_id == request.retailer_id and row.store_id == request.store_id]
    excluded = set(request.excluded_recipe_ids)
    penalty_cents = _cents(request.normal_purchase_blocker_penalty_cad)
    budget_cents = _cents(request.maximum_optimization_budget)
    optimization_costs = [row.known_purchase_cost_cents + row.normal_purchase_blocker_count * penalty_cents for row in scoped]
    model = cp_model.CpModel()
    selected = [model.new_bool_var(f"recipe_selected[{row.recipe_id}]") for row in scoped]
    model.add(sum(selected) == request.recipe_count)
    for variable, row in zip(selected, scoped):
        if row.recipe_id in excluded:
            model.add(variable == 0)
    total_known = sum(v * row.known_purchase_cost_cents for v, row in zip(selected, scoped))
    total_blockers = sum(v * row.normal_purchase_blocker_count for v, row in zip(selected, scoped))
    total_costed = sum(v * int(row.has_known_cost_contribution) for v, row in zip(selected, scoped))
    total_optimization = sum(v * cost for v, cost in zip(selected, optimization_costs))
    model.add(total_optimization <= budget_cents)
    model.add(total_blockers <= request.maximum_normal_purchase_blocker_count)
    model.add(total_costed >= request.minimum_costed_recipe_count)

    category_excess = []
    for category in sorted({row.recipe_category for row in scoped if row.recipe_category}):
        count = sum(v for v, row in zip(selected, scoped) if row.recipe_category == category)
        excess = model.new_int_var(0, request.recipe_count - 1, f"category_excess[{category}]")
        model.add(excess >= count - 1)
        category_excess.append(excess)
    concentration = sum(category_excess) if category_excess else 0
    tie_value = sum(v * (1 << index) for index, v in enumerate(selected))
    tie_scale = 1 << len(scoped)
    if request.objective_mode == "CHEAPEST":
        primary = total_optimization
        formula = "TOTAL_OPTIMIZATION_COST"
    elif request.objective_mode == "LOWEST_UNCERTAINTY":
        max_known = sum(sorted((row.known_purchase_cost_cents for row in scoped), reverse=True)[:request.recipe_count])
        known_scale = max_known + 1
        penalty_bound = penalty_cents * sum(row.normal_purchase_blocker_count for row in scoped) + 1
        primary = total_blockers * penalty_bound * known_scale + total_blockers * penalty_cents * known_scale + total_known
        formula = "LEXICOGRAPHIC_NORMAL_PURCHASE_UNCERTAINTY"
    else:
        maximum = max(optimization_costs) or 1
        normalized = sum(v * ((cost * settings.normalized_cost_scale + maximum // 2) // maximum)
                         for v, cost in zip(selected, optimization_costs))
        weights = request.objective_weights
        primary = (weights.normalized_optimization_cost * normalized
                   + weights.normal_purchase_blocker_count * total_blockers
                   + weights.category_concentration * concentration)
        formula = "BALANCED_WEIGHTED_COST_BLOCKERS_CATEGORY_CONCENTRATION"
    model.minimize(primary * tie_scale + tie_value)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = settings.num_search_workers
    solver.parameters.random_seed = settings.random_seed
    status = solver_status_name(solver.solve(model))
    constraint_results = {
        "request_valid": True, "exact_recipe_count": False, "unique_recipe_ids": False,
        "candidate_membership": False, "retailer_store_scope": False,
        "excluded_recipes_absent": False, "budget_satisfied": False,
        "normal_purchase_blocker_cap_satisfied": False, "minimum_costed_recipes_satisfied": False,
        "hard_constraints_relaxed": False,
    }
    if status not in {"OPTIMAL", "FEASIBLE"}:
        available = [row for row in scoped if row.recipe_id not in excluded]
        conflicts = []
        if len(available) < request.recipe_count:
            conflicts.append("EXACT_RECIPE_COUNT_CONFLICTS_WITH_EXCLUSIONS_OR_SCOPE")
        if sum(sorted(row.known_purchase_cost_cents + row.normal_purchase_blocker_count * penalty_cents for row in available)[:request.recipe_count]) > budget_cents:
            conflicts.append("MAXIMUM_OPTIMIZATION_BUDGET_BELOW_MINIMUM_SELECTION")
        if sum(sorted(row.normal_purchase_blocker_count for row in available)[:request.recipe_count]) > request.maximum_normal_purchase_blocker_count:
            conflicts.append("NORMAL_PURCHASE_BLOCKER_CAP_BELOW_MINIMUM_SELECTION")
        if sum(row.has_known_cost_contribution for row in available) < request.minimum_costed_recipe_count:
            conflicts.append("MINIMUM_COSTED_RECIPE_COUNT_EXCEEDS_AVAILABILITY")
        return _empty_result(request, status, conflicts or ["CP_SAT_FOUND_NO_SOLUTION"], constraint_results)

    chosen_indexes = [index for index, variable in enumerate(selected) if solver.value(variable)]
    chosen = [scoped[index] for index in chosen_indexes]
    known_cents = sum(row.known_purchase_cost_cents for row in chosen)
    blocker_count = sum(row.normal_purchase_blocker_count for row in chosen)
    uncertainty_cents = blocker_count * penalty_cents
    optimization_cents = known_cents + uncertainty_cents
    costed_count = sum(row.has_known_cost_contribution for row in chosen)
    automatic = merge_pantry_checks(chosen, "automatic_pantry_check_items")
    conditional = merge_pantry_checks(chosen, "conditional_pantry_check_items")
    restricted = _regulated_items(chosen)
    constraint_results.update(
        exact_recipe_count=len(chosen) == request.recipe_count,
        unique_recipe_ids=len({row.recipe_id for row in chosen}) == len(chosen),
        candidate_membership=all(row.recipe_id in {candidate.recipe_id for candidate in rows} for row in chosen),
        retailer_store_scope=all(row.retailer_id == request.retailer_id and row.store_id == request.store_id for row in chosen),
        excluded_recipes_absent=not ({row.recipe_id for row in chosen} & excluded),
        budget_satisfied=optimization_cents <= budget_cents,
        normal_purchase_blocker_cap_satisfied=blocker_count <= request.maximum_normal_purchase_blocker_count,
        minimum_costed_recipes_satisfied=costed_count >= request.minimum_costed_recipe_count,
    )
    explanations = []
    for row in chosen:
        recipe_penalty = row.normal_purchase_blocker_count * penalty_cents
        explanations.append({
            "recipe_id": row.recipe_id, "known_purchase_cost_contribution": _money(row.known_purchase_cost_cents),
            "normal_purchase_blocker_count": row.normal_purchase_blocker_count,
            "uncertainty_penalty_contribution": _money(recipe_penalty),
            "automatic_pantry_checks": [item.get("canonical_id") for item in row.automatic_pantry_check_items],
            "conditional_pantry_checks": [item.get("canonical_id") for item in row.conditional_pantry_check_items],
            "age_restricted_requirements": [item.get("canonical_id") for item in row.age_restricted_items],
            "recipe_category": row.recipe_category, "objective_contribution": formula,
            "selection_reason": ("MINIMIZES_OPTIMIZATION_COST" if request.objective_mode == "CHEAPEST" else
                                 "MINIMIZES_NORMAL_PURCHASE_UNCERTAINTY" if request.objective_mode == "LOWEST_UNCERTAINTY" else
                                 "MINIMIZES_DOCUMENTED_BALANCED_SCORE"),
        })
    worst_cost = max(optimization_costs[index] for index in chosen_indexes)
    worst_blockers = max(row.normal_purchase_blocker_count for row in chosen)
    chosen_categories = {row.recipe_category for row in chosen}
    unselected = []
    for index, row in enumerate(scoped):
        if index in chosen_indexes:
            continue
        if row.recipe_id in excluded:
            reason = "EXCLUDED"
        elif optimization_costs[index] > budget_cents:
            reason = "BUDGET_LIMIT"
        elif row.normal_purchase_blocker_count > request.maximum_normal_purchase_blocker_count:
            reason = "BLOCKER_LIMIT"
        elif request.objective_mode == "BALANCED" and row.recipe_category in chosen_categories and optimization_costs[index] <= worst_cost:
            reason = "CATEGORY_CONCENTRATION"
        elif optimization_costs[index] > worst_cost:
            reason = "HIGHER_OPTIMIZATION_COST"
        elif row.normal_purchase_blocker_count > worst_blockers:
            reason = "HIGHER_NORMAL_PURCHASE_UNCERTAINTY"
        else:
            reason = "NOT_SELECTED_BY_OBJECTIVE"
        unselected.append({"recipe_id": row.recipe_id, "reason": reason})
    return {
        "plan_id": request.plan_id, "objective_mode": request.objective_mode, "status": status,
        "retailer_id": request.retailer_id, "store_id": request.store_id,
        "selected_recipe_ids": [row.recipe_id for row in chosen],
        "known_purchase_cost": _money(known_cents), "normal_purchase_blocker_count": blocker_count,
        "uncertainty_penalty": _money(uncertainty_cents), "optimization_cost": _money(optimization_cents),
        "costed_recipe_count": costed_count,
        "automatic_pantry_check_count": sum(row.automatic_pantry_check_count for row in chosen),
        "conditional_pantry_check_count": sum(row.conditional_pantry_check_count for row in chosen),
        "age_restricted_ingredient_count": sum(row.age_restricted_ingredient_count for row in chosen),
        "automatic_pantry_checks": automatic, "conditional_pantry_checks": conditional,
        "age_restricted_items": restricted, "objective_value": str(solver.value(primary)),
        "objective_formula": formula, "constraint_results": constraint_results,
        "selection_explanations": explanations, "unselected_recipe_reasons": unselected,
        "warnings": ["Optimization cost includes uncertainty penalties and is not a checkout total.",
                     "Pantry state is unknown; pantry checks are not described as available or free."],
        "solver_configuration": {"random_seed": settings.random_seed,
                                 "num_search_workers": settings.num_search_workers},
    }

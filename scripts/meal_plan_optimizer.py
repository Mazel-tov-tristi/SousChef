"""Deterministic OR-Tools CP-SAT meal-plan prototype for P0.22."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Iterable

from ortools.sat.python import cp_model

MONEY = Decimal("0.01")
VALID_MODES = {"CHEAPEST", "LOWEST_UNCERTAINTY", "BALANCED"}
VALID_STATUSES = {"OPTIMAL", "FEASIBLE", "INFEASIBLE", "INVALID", "ERROR"}
UNSELECTED_REASONS = {
    "higher optimization cost", "higher uncertainty", "category concentration",
    "budget constraint", "tie-breaker", "excluded",
}


def solver_status_name(status_code: int) -> str:
    return {cp_model.OPTIMAL: "OPTIMAL", cp_model.FEASIBLE: "FEASIBLE",
            cp_model.INFEASIBLE: "INFEASIBLE", cp_model.MODEL_INVALID: "INVALID",
            cp_model.UNKNOWN: "ERROR"}.get(status_code, "ERROR")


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


@dataclass(frozen=True)
class RecipeCandidate:
    recipe_id: str
    recipe_name: str
    retailer_id: str
    store_id: str
    known_purchase_cost_cents: int
    blocked_ingredient_count: int
    required_ingredient_count: int
    costed_ingredient_count: int
    category: str | None = None

    @property
    def has_usable_cost(self) -> bool:
        return self.costed_ingredient_count > 0

    @property
    def cost_completeness_ratio(self) -> Decimal:
        if self.required_ingredient_count <= 0:
            return Decimal(0)
        return Decimal(self.costed_ingredient_count) / Decimal(self.required_ingredient_count)


@dataclass(frozen=True)
class PlanRequest:
    plan_id: str
    objective_mode: str
    retailer_id: str
    store_id: str
    recipe_count: int
    maximum_optimization_budget: str
    maximum_blocked_ingredient_count: int
    minimum_costed_recipe_count: int
    excluded_recipe_ids: tuple[str, ...] = ()
    uncertainty_penalty_per_blocker: str = "10.00"

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "PlanRequest":
        data = dict(value)
        data["excluded_recipe_ids"] = tuple(data.get("excluded_recipe_ids", ()))
        return cls(**data)


@dataclass(frozen=True)
class SolverSettings:
    random_seed: int = 220
    num_search_workers: int = 1
    balanced_optimization_cost_weight: int = 50
    balanced_blocked_ingredient_weight: int = 30
    balanced_category_concentration_weight: int = 20
    normalized_cost_scale: int = 1000


def validate_request(request: PlanRequest, candidates: Iterable[RecipeCandidate]) -> list[str]:
    rows = list(candidates)
    ids = {row.recipe_id for row in rows}
    errors: list[str] = []
    if request.objective_mode not in VALID_MODES:
        errors.append("unsupported objective_mode")
    if request.recipe_count <= 0:
        errors.append("recipe_count must be positive")
    if request.recipe_count > len(rows):
        errors.append("recipe_count exceeds candidate count")
    unknown = sorted(set(request.excluded_recipe_ids) - ids)
    if unknown:
        errors.append(f"unknown excluded recipe IDs: {', '.join(unknown)}")
    if len(request.excluded_recipe_ids) != len(set(request.excluded_recipe_ids)):
        errors.append("excluded_recipe_ids contains duplicates")
    try:
        if _cents(request.maximum_optimization_budget) < 0:
            errors.append("maximum_optimization_budget must be non-negative")
        if _cents(request.uncertainty_penalty_per_blocker) <= 0:
            errors.append("uncertainty_penalty_per_blocker must be positive")
    except ValueError as exc:
        errors.append(str(exc))
    if request.maximum_blocked_ingredient_count < 0:
        errors.append("maximum_blocked_ingredient_count must be non-negative")
    if not 0 <= request.minimum_costed_recipe_count <= request.recipe_count:
        errors.append("minimum_costed_recipe_count is outside 0..recipe_count")
    scoped = [r for r in rows if r.retailer_id == request.retailer_id and r.store_id == request.store_id]
    if len(scoped) < request.recipe_count:
        errors.append("retailer/store scope has too few candidates")
    return errors


def _base_result(request: PlanRequest, status: str, warnings: list[str],
                 constraint_results: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "plan_id": request.plan_id, "objective_mode": request.objective_mode,
        "status": status, "retailer_id": request.retailer_id, "store_id": request.store_id,
        "selected_recipe_ids": [], "known_purchase_cost": None,
        "uncertainty_penalty": None, "optimization_cost": None,
        "blocked_ingredient_count": None, "costed_recipe_count": None,
        "cost_completeness_ratio": None, "objective_value": None,
        "constraint_results": constraint_results or {}, "selection_explanations": [],
        "unselected_recipe_reasons": [], "warnings": warnings,
    }


def solve_meal_plan(request: PlanRequest, candidates: Iterable[RecipeCandidate],
                    settings: SolverSettings = SolverSettings()) -> dict[str, Any]:
    """Solve one request without relaxing any hard constraint."""
    rows = sorted(candidates, key=lambda row: row.recipe_id)
    errors = validate_request(request, rows)
    if errors:
        return _base_result(request, "INVALID", errors, {"request_valid": False})
    scoped = [r for r in rows if r.retailer_id == request.retailer_id and r.store_id == request.store_id]
    excluded = set(request.excluded_recipe_ids)
    penalty_cents = _cents(request.uncertainty_penalty_per_blocker)
    budget_cents = _cents(request.maximum_optimization_budget)
    optimization_costs = [r.known_purchase_cost_cents + r.blocked_ingredient_count * penalty_cents for r in scoped]

    model = cp_model.CpModel()
    selected = [model.new_bool_var(f"recipe_selected[{r.recipe_id}]") for r in scoped]
    model.add(sum(selected) == request.recipe_count)
    for var, row in zip(selected, scoped):
        if row.recipe_id in excluded:
            model.add(var == 0)
    total_known = sum(v * r.known_purchase_cost_cents for v, r in zip(selected, scoped))
    total_blocked = sum(v * r.blocked_ingredient_count for v, r in zip(selected, scoped))
    total_costed = sum(v * int(r.has_usable_cost) for v, r in zip(selected, scoped))
    total_optimization = sum(v * cost for v, cost in zip(selected, optimization_costs))
    model.add(total_optimization <= budget_cents)
    model.add(total_blocked <= request.maximum_blocked_ingredient_count)
    model.add(total_costed >= request.minimum_costed_recipe_count)

    category_vars: list[cp_model.IntVar] = []
    for category in sorted({r.category for r in scoped if r.category}):
        count = sum(v for v, r in zip(selected, scoped) if r.category == category)
        excess = model.new_int_var(0, request.recipe_count - 1, f"category_excess[{category}]")
        model.add(excess >= count - 1)
        category_vars.append(excess)
    concentration = sum(category_vars) if category_vars else 0
    tie_value = sum(v * (1 << index) for index, v in enumerate(selected))
    tie_scale = 1 << len(scoped)

    if request.objective_mode == "CHEAPEST":
        primary = total_optimization
        objective_label = "total_optimization_cost"
    elif request.objective_mode == "LOWEST_UNCERTAINTY":
        max_known = sum(sorted((r.known_purchase_cost_cents for r in scoped), reverse=True)[:request.recipe_count])
        known_scale = max_known + 1
        penalty_scale = penalty_cents * sum(r.blocked_ingredient_count for r in scoped) + 1
        primary = total_blocked * penalty_scale * known_scale + total_blocked * penalty_cents * known_scale + total_known
        objective_label = "lexicographic_uncertainty_score"
    else:
        max_recipe_cost = max(optimization_costs) or 1
        normalized_cost = sum(v * ((cost * settings.normalized_cost_scale + max_recipe_cost // 2) // max_recipe_cost)
                              for v, cost in zip(selected, optimization_costs))
        primary = (settings.balanced_optimization_cost_weight * normalized_cost
                   + settings.balanced_blocked_ingredient_weight * total_blocked
                   + settings.balanced_category_concentration_weight * concentration)
        objective_label = "balanced_weighted_score"
    model.minimize(primary * tie_scale + tie_value)

    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = settings.num_search_workers
    solver.parameters.random_seed = settings.random_seed
    status_code = solver.solve(model)
    status = solver_status_name(status_code)
    constraints = {
        "request_valid": True, "exact_recipe_count": False, "unique_recipe_ids": False,
        "retailer_scope": False, "excluded_recipes_absent": False, "budget_satisfied": False,
        "blocker_cap_satisfied": False, "minimum_costed_recipes_satisfied": False,
    }
    if status not in {"OPTIMAL", "FEASIBLE"}:
        conflicts = []
        available = [r for r in scoped if r.recipe_id not in excluded]
        if len(available) < request.recipe_count:
            conflicts.append("exact recipe count conflicts with exclusions or retailer scope")
        if sum(sorted(r.known_purchase_cost_cents + r.blocked_ingredient_count * penalty_cents for r in available)[:request.recipe_count]) > budget_cents:
            conflicts.append("maximum optimization budget is below the minimum possible selection cost")
        if sum(sorted(r.blocked_ingredient_count for r in available)[:request.recipe_count]) > request.maximum_blocked_ingredient_count:
            conflicts.append("maximum blocked ingredient count is below the minimum possible selection")
        if sum(r.has_usable_cost for r in available) < request.minimum_costed_recipe_count:
            conflicts.append("minimum costed recipe count exceeds available costed recipes")
        return _base_result(request, status, conflicts or ["CP-SAT found no solution"], constraints)

    chosen_indexes = [i for i, var in enumerate(selected) if solver.value(var)]
    chosen = [scoped[i] for i in chosen_indexes]
    known_cents = sum(r.known_purchase_cost_cents for r in chosen)
    blockers = sum(r.blocked_ingredient_count for r in chosen)
    uncertainty_cents = blockers * penalty_cents
    optimization_cents = known_cents + uncertainty_cents
    costed_count = sum(r.has_usable_cost for r in chosen)
    total_required = sum(r.required_ingredient_count for r in chosen)
    total_costed_lines = sum(r.costed_ingredient_count for r in chosen)
    constraints.update(
        exact_recipe_count=len(chosen) == request.recipe_count,
        unique_recipe_ids=len({r.recipe_id for r in chosen}) == len(chosen),
        retailer_scope=all(r.retailer_id == request.retailer_id and r.store_id == request.store_id for r in chosen),
        excluded_recipes_absent=not ({r.recipe_id for r in chosen} & excluded),
        budget_satisfied=optimization_cents <= budget_cents,
        blocker_cap_satisfied=blockers <= request.maximum_blocked_ingredient_count,
        minimum_costed_recipes_satisfied=costed_count >= request.minimum_costed_recipe_count,
    )
    explanations = []
    for row in chosen:
        recipe_penalty = row.blocked_ingredient_count * penalty_cents
        explanations.append({
            "recipe_id": row.recipe_id, "known_purchase_cost": _money(row.known_purchase_cost_cents),
            "blocked_ingredient_count": row.blocked_ingredient_count,
            "uncertainty_penalty": _money(recipe_penalty),
            "optimization_cost": _money(row.known_purchase_cost_cents + recipe_penalty),
            "cost_completeness_ratio": format(row.cost_completeness_ratio.quantize(Decimal("0.0001")), ".4f"),
            "category": row.category,
            "objective_contribution": ("lower optimization cost" if request.objective_mode == "CHEAPEST" else
                                       "lower blocked ingredient count, then penalty and known cost" if request.objective_mode == "LOWEST_UNCERTAINTY" else
                                       "weighted cost, blockers, and category concentration"),
        })
    worst_selected_cost = max(optimization_costs[i] for i in chosen_indexes)
    worst_selected_blockers = max(r.blocked_ingredient_count for r in chosen)
    selected_categories = {r.category for r in chosen}
    unselected = []
    for index, row in enumerate(scoped):
        if index in chosen_indexes:
            continue
        if row.recipe_id in excluded:
            reason = "excluded"
        elif optimization_costs[index] > worst_selected_cost:
            reason = "higher optimization cost"
        elif row.blocked_ingredient_count > worst_selected_blockers:
            reason = "higher uncertainty"
        elif request.objective_mode == "BALANCED" and row.category in selected_categories:
            reason = "category concentration"
        else:
            reason = "tie-breaker"
        unselected.append({"recipe_id": row.recipe_id, "reason": reason})
    return {
        "plan_id": request.plan_id, "objective_mode": request.objective_mode, "status": status,
        "retailer_id": request.retailer_id, "store_id": request.store_id,
        "selected_recipe_ids": [r.recipe_id for r in chosen],
        "known_purchase_cost": _money(known_cents), "uncertainty_penalty": _money(uncertainty_cents),
        "optimization_cost": _money(optimization_cents), "blocked_ingredient_count": blockers,
        "costed_recipe_count": costed_count,
        "cost_completeness_ratio": format((Decimal(total_costed_lines) / Decimal(total_required)).quantize(Decimal("0.0001")), ".4f"),
        "objective_value": str(solver.value(primary)), "objective_formula": objective_label,
        "constraint_results": constraints, "selection_explanations": explanations,
        "unselected_recipe_reasons": unselected,
        "warnings": ["Optimization cost includes an uncertainty penalty and is not a checkout total."],
        "solver_configuration": {"random_seed": settings.random_seed, "num_search_workers": settings.num_search_workers},
    }


def request_as_dict(request: PlanRequest) -> dict[str, Any]:
    result = asdict(request)
    result["excluded_recipe_ids"] = list(request.excluded_recipe_ids)
    return result

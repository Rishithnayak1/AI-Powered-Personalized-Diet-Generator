import type {
  NutrientEstimate,
  PlanNutritionAudit,
} from "../services/personalizedPlan";

import "./NutritionAuditPanel.css";

const nutrients = [
  ["total_sugars_g", "Total sugars", "g"],
  ["added_sugars_g", "Added sugars", "g"],
  ["free_sugars_g", "Free sugars", "g"],
  ["sodium_mg", "Sodium", "mg"],
  ["saturated_fat_g", "Saturated fat", "g"],
] as const;

const fmt = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 1,
});

function finite(
  value: number | null | undefined
): value is number {
  return typeof value === "number" &&
    Number.isFinite(value);
}

function displayEstimate(
  estimate: NutrientEstimate | undefined,
  unit: string
) {
  if (
    estimate?.complete &&
    finite(estimate.estimated_total)
  ) {
    return {
      value: `${fmt.format(estimate.estimated_total)} ${unit}`,
      detail: "Estimated total",
    };
  }

  const subtotal = estimate?.known_subtotal;

  if (finite(subtotal)) {
    return {
      value: `≥ ${fmt.format(subtotal)} ${unit}`,
      detail: "Partial estimate",
    };
  }

  return {
    value: "Unavailable",
    detail: "Insufficient nutrient data",
  };
}

export default function NutritionAuditPanel({
  audit,
  day,
}: {
  audit?: PlanNutritionAudit;
  day: string;
}) {
  const selected = audit?.days.find(
    (entry) => entry.day === day
  );

  if (!selected) return null;

  const warnings =
    selected.population_reference_review?.advisory_only
      ? selected.population_reference_review.checks.filter(
          (check) =>
            check.status === "at_or_above_reference" ||
            check.status === "review_possible_exceedance"
        )
      : [];

  return (
    <section
      className="nutrition-audit-panel"
      aria-label={`${day} nutrition summary`}
    >
      <header className="nutrition-audit-heading">
        <h3>Nutrition Summary</h3>
        <p>{day} · Estimated nutrient totals</p>
      </header>

      <dl className="nutrition-audit-grid">
        {nutrients.map(([key, label, unit]) => {
          const entry = displayEstimate(
            selected.estimated_nutrients[key],
            unit
          );

          return (
            <div key={key}>
              <dt>{label}</dt>
              <dd>
                {entry.value}
                <span>{entry.detail}</span>
              </dd>
            </div>
          );
        })}
      </dl>

      {warnings.length > 0 && (
        <div className="nutrition-audit-references">
          {warnings.map((check) => (
            <div
              className="nutrition-audit-reference is-warning"
              key={check.rule_id}
            >
              <p>
                {check.status === "at_or_above_reference"
                  ? "Estimated sodium is high compared with general dietary guidance."
                  : "Known added sugars reach or exceed the general free-sugar guideline."}
              </p>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
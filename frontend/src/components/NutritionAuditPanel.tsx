import type {
  NutrientEstimate,
  PlanNutritionAudit,
  PopulationReferenceCheck,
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

function finite(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function displayEstimate(estimate: NutrientEstimate | undefined, unit: string) {
  if (estimate?.complete && finite(estimate.estimated_total)) {
    return { value: `${fmt.format(estimate.estimated_total)} ${unit}`, detail: "Estimated total" };
  }
  const subtotal = estimate?.known_subtotal;
  if (finite(subtotal)) {
    const count = estimate?.missing_food_ids.length ?? 0;
    return {
      value: `≥ ${fmt.format(subtotal)} ${unit}`,
      detail: count ? `Known subtotal · ${count} unverified foods` : "Incomplete estimate",
    };
  }
  return { value: "Unavailable", detail: "Insufficient nutrient data" };
}

function reviewText(check: PopulationReferenceCheck) {
  switch (check.status) {
    case "at_or_above_reference":
      return "Estimated sodium is at or above the general reference.";
    case "below_reference_estimate":
      return "Estimated sodium is below the general reference.";
    case "review_possible_exceedance":
      return "Known added sugars alone reach or exceed the free-sugar energy reference.";
    case "free_sugars_not_evaluable":
      return "Free-sugar comparison is unavailable. Added sugars are not the same as free sugars.";
    default:
      return "This comparison is not evaluable with the available data.";
  }
}

function referenceName(check: PopulationReferenceCheck) {
  return check.metric === "sodium_mg" ? "WHO · Sodium guidance" : "WHO · Sugar guidance";
}

function isWarning(check: PopulationReferenceCheck) {
  return check.status === "at_or_above_reference" || check.status === "review_possible_exceedance";
}

export default function NutritionAuditPanel({
  audit,
  day,
}: {
  audit?: PlanNutritionAudit;
  day: string;
}) {
  const selected = audit?.days.find((entry) => entry.day === day);
  if (!selected) {
    return (
      <section className="nutrition-audit-panel" aria-label="Nutrition audit">
        <h3>Nutrition audit</h3>
        <p>No detailed nutrient audit was recorded for this plan.</p>
      </section>
    );
  }

  const checks = selected.population_reference_review?.advisory_only
    ? selected.population_reference_review.checks : [];

  return (
    <section className="nutrition-audit-panel" aria-label={`${day} nutrition audit`}>
      <header className="nutrition-audit-heading">
        <h3>Nutrition audit</h3>
        <p>{day} · Estimates from standardized recipes and selected portions</p>
      </header>

      <dl className="nutrition-audit-grid">
        {nutrients.map(([key, label, unit]) => {
          const entry = displayEstimate(selected.estimated_nutrients[key], unit);
          return (
            <div key={key}>
              <dt>{label}</dt>
              <dd>{entry.value}<span>{entry.detail}</span></dd>
            </div>
          );
        })}
      </dl>

      {checks.length > 0 && (
        <div className="nutrition-audit-references">
          <h4>General dietary reference review</h4>
          {checks.map((check) => (
            <div className={`nutrition-audit-reference${isWarning(check) ? " is-warning" : ""}`}
                 key={check.rule_id}>
              <p>{reviewText(check)}</p>
              {check.source_url.startsWith("https://") && (
                <a href={check.source_url} target="_blank" rel="noopener noreferrer">
                  {referenceName(check)}
                </a>
              )}
            </div>
          ))}
        </div>
      )}
      <p className="nutrition-audit-note">
        Population reference comparisons are advisory. Individual nutritional adequacy and clinical compliance have not been assessed.
      </p>
    </section>
  );
}

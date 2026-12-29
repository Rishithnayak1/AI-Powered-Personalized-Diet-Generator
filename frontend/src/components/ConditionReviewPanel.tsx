import { useEffect, useRef, useState, type FormEvent } from "react";
import type { HealthCondition } from "../types/profile";
import "./ConditionReviewPanel.css";

type Condition = Exclude<HealthCondition, "healthy">;
type Answer = "yes" | "no" | "unknown";
type Option = readonly [string, string];
type Food = { food_id: string; food_item: string; food_category: string };
type Check = {
  nutrient: string;
  status: string;
  estimated_observation: number | null;
  unit: string;
};
type Review = {
  status: string;
  missing_context: string[];
  review_flags: string[];
  automated_therapeutic_plan_enabled: boolean;
  clinical_targets_verified: boolean;
  target_comparison: { checks: Check[]; comparison_status: string } | null;
};

const API = import.meta.env.DEV ? "" :
  (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const names: Record<Condition, string> = {
  diabetes: "Diabetes", thyroid: "Thyroid condition", pcos: "PCOS",
};
const subtypes: Record<Condition, Option[]> = {
  diabetes: [["unknown", "Not sure"], ["type_1", "Type 1"], ["type_2", "Type 2"],
    ["prediabetes", "Prediabetes"], ["gestational", "Gestational diabetes"], ["other", "Other"]],
  thyroid: [["unknown", "Not sure"], ["hypothyroidism", "Hypothyroidism"],
    ["hyperthyroidism", "Hyperthyroidism"], ["other", "Other"]],
  pcos: [["unknown", "Not specified"]],
};
const medications: Record<Condition, Option[]> = {
  diabetes: [["unknown", "Not sure"], ["insulin", "Insulin"], ["insulin_and_other", "Insulin and other medication"],
    ["other", "Other medication"], ["none", "None"]],
  thyroid: [["unknown", "Not sure"], ["levothyroxine", "Levothyroxine"],
    ["other", "Other medication"], ["none", "None"]],
  pcos: [["unknown", "Not sure"], ["prescribed", "Prescribed medication"], ["none", "None"]],
};
const answers: Option[] = [["unknown", "Not sure / prefer not to answer"], ["yes", "Yes"], ["no", "No"]];
const nutrients: Record<Condition, Option[]> = {
  diabetes: [["carbs", "Carbohydrates (g/day)"], ["added_sugars_g", "Added sugar (g/day)"],
    ["total_sugars_g", "Total sugar (g/day)"], ["fibre", "Fibre (g/day)"],
    ["protein", "Protein (g/day)"], ["sodium_mg", "Sodium (mg/day)"]],
  thyroid: [["protein", "Protein (g/day)"], ["fibre", "Fibre (g/day)"],
    ["calcium_mg", "Calcium (mg/day)"], ["iron_mg", "Iron (mg/day)"]],
  pcos: [["carbs", "Carbohydrates (g/day)"], ["protein", "Protein (g/day)"],
    ["fats", "Fat (g/day)"], ["fibre", "Fibre (g/day)"],
    ["added_sugars_g", "Added sugar (g/day)"], ["saturated_fat_g", "Saturated fat (g/day)"]],
};
const slots = [["breakfast", "Breakfast"], ["lunch", "Lunch"],
  ["snacks", "Snack"], ["dinner", "Dinner"]] as const;
const contextNames: Record<string, string> = {
  diagnosis_confirmation: "Diagnosis confirmation",
  diagnosis_subtype: "Condition subtype",
  medication_context: "Medication details",
  clinician_nutrition_targets: "Individual nutrition targets",
  pregnancy_or_lactation_context: "Pregnancy / breastfeeding status",
  coexisting_conditions_context: "Other medical conditions",
};
const flagMessages: Record<string, string> = {
  special_life_stage_review_required: "Pregnancy or breastfeeding requires individual review.",
  coexisting_conditions_review_required: "Review all coexisting conditions together.",
  insulin_related_carbohydrate_review_required: "Discuss carbohydrate targets and insulin treatment with your clinician.",
  specialist_diabetes_review_required: "Specialist diabetes review is needed.",
  food_medication_interaction_review_required: "Discuss food and medication interactions with your clinician.",
};
const messages: Record<string, string> = {
  within_supplied_bounds: "Within the entered range (estimate)",
  below_supplied_minimum: "Below the entered minimum (estimate)",
  above_supplied_maximum: "Above the entered maximum (estimate)",
  known_subtotal_above_supplied_maximum: "Known subtotal exceeds the entered maximum",
  not_evaluable: "Not enough nutrient data to compare",
};

function SelectField({ label, value, options, onChange }: {
  label: string; value: string; options: Option[]; onChange: (value: string) => void;
}) {
  return <label className="cr-field">
    <span>{label}</span>
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
    </select>
  </label>;
}

async function request(path: string, signal: AbortSignal, body?: unknown) {
  const response = await fetch(API + path, {
    signal, credentials: "include", cache: "no-store",
    ...(body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  if (response.status === 401) throw new Error("SESSION_EXPIRED");
  if (!response.ok) throw new Error(
    response.status === 422 ? "Check your entries and try again." :
      "The review is unavailable right now. Please try again."
  );
  return response.json();
}

export default function ConditionReviewPanel({ condition, onSignInRequired }: {
  condition: Condition; onSignInRequired: (message: string) => void;
}) {
  const [diagnosis, setDiagnosis] = useState<Answer>("unknown");
  const [subtype, setSubtype] = useState("unknown");
  const [medication, setMedication] = useState("unknown");
  const [clinician, setClinician] = useState<Answer>("unknown");
  const [pregnancy, setPregnancy] = useState<Answer>("unknown");
  const [other, setOther] = useState<Answer>("unknown");
  const [compare, setCompare] = useState(false);
  const [completeDay, setCompleteDay] = useState(false);
  const [foods, setFoods] = useState<Food[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogError, setCatalogError] = useState("");
  const [catalogRetry, setCatalogRetry] = useState(0);
  const [meals, setMeals] = useState(() => slots.map(() => ({ id: "", grams: "" })));
  const [nutrient, setNutrient] = useState(nutrients[condition][0][0]);
  const [minimum, setMinimum] = useState("");
  const [maximum, setMaximum] = useState("");
  const [result, setResult] = useState<Review | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | null>(null);

  useEffect(() => () => pending.current?.abort(), []);

  useEffect(() => {
    if (!compare) return;
    const controller = new AbortController();
    setCatalogLoading(true);
    setCatalogError("");
    request("/api/foods", controller.signal)
      .then((data: { foods?: Food[] }) => {
        if (!controller.signal.aborted) {
          if (!Array.isArray(data.foods)) throw new Error("Food catalogue unavailable.");
          setFoods(data.foods);
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setCatalogError(err instanceof Error &&
          err.message !== "SESSION_EXPIRED" ? err.message : "Food catalogue unavailable. Please sign in again.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setCatalogLoading(false);
      });
    return () => controller.abort();
  }, [compare, catalogRetry]);

  function clearReview() {
    setResult(null);
    setError("");
  }

  function updateMeal(index: number, field: "id" | "grams", value: string) {
    setMeals((previous) => previous.map((m, i) => i === index ? { ...m, [field]: value } : m));
    setCompleteDay(false);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    clearReview();
    const payload: Record<string, unknown> = {
      condition, diagnosis_confirmed: diagnosis, subtype, medication,
      clinician_targets_available: clinician, pregnant_or_lactating: pregnancy,
      other_medical_conditions: other,
    };
    if (compare) {
      if (clinician !== "yes" || !completeDay || meals.some((m) => !m.id || !m.grams ||
          !Number.isFinite(Number(m.grams)) || Number(m.grams) <= 0 || Number(m.grams) > 1000)) {
        setError("Select all four meals, enter their quantities, and confirm the complete day.");
        return;
      }
      const min = minimum.trim() === "" ? null : Number(minimum);
      const max = maximum.trim() === "" ? null : Number(maximum);
      if ((min === null && max === null) ||
          [min, max].some((n) => n !== null && (!Number.isFinite(n) || n < 0 || n > 100000)) ||
          (min !== null && max !== null && min > max)) {
        setError("Enter a valid minimum or maximum supplied by your clinician.");
        return;
      }
      payload.selection_scope = "declared_complete_day";
      payload.target_origin = "reported_clinician";
      payload.foods = meals.map((m, i) => ({
        food_id: m.id, meal: slots[i][0], portion_g: Number(m.grams),
      }));
      payload.targets = [{ nutrient, minimum: min, maximum: max }];
    }

    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    try {
      const data = await request("/api/nutrition/condition-review", controller.signal, payload) as Review;
      if (!controller.signal.aborted) {
        if (data.status !== "clinical_review_required" || data.automated_therapeutic_plan_enabled !== false ||
            data.clinical_targets_verified !== false || !Array.isArray(data.missing_context) || !Array.isArray(data.review_flags)) {
          throw new Error("The review response was unexpected. Please try again.");
        }
        setResult(data);
      }
    } catch (err: unknown) {
      if (!controller.signal.aborted) {
        if (err instanceof Error && err.message === "SESSION_EXPIRED") {
          onSignInRequired("Your session has expired. Please sign in again.");
        } else {
          setError(err instanceof Error ? err.message : "Unable to complete the review.");
        }
      }
    } finally {
      if (!controller.signal.aborted) {
        pending.current = null;
        setBusy(false);
      }
    }
  }

  return <section className="cr-panel" aria-label="Condition-specific nutrition review">
    <header className="cr-header">
      <div><p className="cr-kicker">{names[condition]}</p><h2>Personal nutrition review</h2></div>
      <span className="cr-status">Nutrition review required</span>
    </header>
    
    <form onSubmit={submit} onChange={clearReview}>
      <fieldset disabled={busy} className="cr-fields">
        <legend className="cr-section-label">Health details</legend>
        <div className="cr-grid">
          <SelectField label="Has a clinician confirmed your diagnosis?" value={diagnosis}
            options={answers} onChange={(v) => setDiagnosis(v as Answer)} />
          {condition !== "pcos" && <SelectField label="Condition subtype" value={subtype}
            options={subtypes[condition]} onChange={setSubtype} />}
          <SelectField label="Current medication" value={medication}
            options={medications[condition]} onChange={setMedication} />
          <SelectField label="Do you have clinician-provided nutrition targets?" value={clinician}
            options={answers} onChange={(v) => { setClinician(v as Answer); if (v !== "yes") { setCompare(false); setCompleteDay(false); } }} />
          <SelectField label="Pregnant or breastfeeding?" value={pregnancy}
            options={answers} onChange={(v) => setPregnancy(v as Answer)} />
          <SelectField label="Other medical conditions?" value={other}
            options={answers} onChange={(v) => setOther(v as Answer)} />
        </div>

        {clinician === "yes" && <label className="cr-checkbox">
          <input type="checkbox" checked={compare} onChange={(e) => { setCompare(e.target.checked); setCompleteDay(false); }} />
          Compare a day I recorded against a clinician-provided target
        </label>}

        {compare && <div className="cr-compare">
          <h3>Recorded foods and quantities</h3>
          <p>Choose one recorded food per meal from the catalogue. Continue only if these four entries describe your complete day.
            No foods or quantities are suggested by this form.</p>
          {catalogLoading && <p role="status">Loading foods…</p>}
          {catalogError && <p role="alert">{catalogError}{" "}
            <button type="button" className="cr-link" onClick={() => setCatalogRetry((n) => n + 1)}>Retry</button></p>}
          {slots.map(([slot, label], index) => <div className="cr-meal" key={slot}>
            <label className="cr-field"><span>{label}</span>
              <select required value={meals[index].id} onChange={(e) => updateMeal(index, "id", e.target.value)}>
                <option value="">Select recorded food</option>
                {foods.filter((f) => f.food_category === slot).map((f) =>
                  <option key={f.food_id} value={f.food_id}>{f.food_item}</option>)}
              </select>
            </label>
            <label className="cr-field"><span>Quantity (g)</span>
              <input required type="number" min="0.01" max="1000" step="any"
                value={meals[index].grams} onChange={(e) => updateMeal(index, "grams", e.target.value)} />
            </label>
          </div>)}
          <label className="cr-checkbox">
            <input required type="checkbox" checked={completeDay}
              onChange={(e) => setCompleteDay(e.target.checked)} />
            I confirm these entries describe my complete recorded day.
          </label>
          <h3>Target provided by your clinician</h3>
          <SelectField label="Nutrient and unit" value={nutrient}
            options={nutrients[condition]} onChange={(v) => { setNutrient(v); setMinimum(""); setMaximum(""); }} />
          <div className="cr-grid">
            <label className="cr-field"><span>Minimum (if provided)</span>
              <input type="number" min="0" max="100000" step="any" value={minimum}
                onChange={(e) => setMinimum(e.target.value)} /></label>
            <label className="cr-field"><span>Maximum (if provided)</span>
              <input type="number" min="0" max="100000" step="any" value={maximum}
                onChange={(e) => setMaximum(e.target.value)} /></label>
          </div>
          <p>Enter your clinician-provided target.
            {condition === "thyroid" ? " Iodine data is unavailable." : " Added sugar is not the same as free sugar."}</p>
        </div>}
      </fieldset>
      <button type="submit" disabled={busy || (compare && (catalogLoading || !!catalogError))}
        className="cr-submit">{busy ? "Reviewing…" : "Review nutrition needs"}</button>
    </form>

    {error && <p className="cr-error" role="alert">{error}</p>}
    {result && <div className="cr-result" role="status" aria-live="polite">
      <h3>Your review</h3>
      {result.missing_context.length > 0 ? <>
        <p>Discuss or confirm these details with your clinician:</p>
        <ul>{result.missing_context.map((key) => <li key={key}>{contextNames[key] || "Additional medical context"}</li>)}</ul>
      </> : <p>Your self-reported context is complete. It still needs individual clinical review.</p>}
      {result.review_flags.filter((flag) => flag in flagMessages).map((flag) =>
        <p key={flag}>{flagMessages[flag]}</p>)}
      {result.target_comparison?.checks.map((check) =>
        <div className="cr-comparison" key={check.nutrient}>
          <strong>{nutrients[condition].find(([id]) => id === check.nutrient)?.[1] || "Nutrient"}</strong>
          <p>{check.estimated_observation === null ? "No complete estimate available" :
            `${check.estimated_observation.toLocaleString("en-IN", { maximumFractionDigits: 3 })} ${check.unit}`}</p>
          <p>{messages[check.status] || "Unable to compare"}</p>
        </div>)}
      
    </div>}
  </section>;
}

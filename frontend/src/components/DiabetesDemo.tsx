import { useEffect, useRef, useState } from "react";
import "./DiabetesDemo.css";

const API = import.meta.env.DEV ? "" :
  (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const slots = ["breakfast", "lunch", "snacks", "dinner"] as const;
type Slot = typeof slots[number];
type Scenario = "vegetarian" | "omnivore" | "vegetarian_exclusions";
type Result = {
  scenario: Scenario;
  synthetic_research_only: true;
  personalized: false;
  status: string;
  solver_status: string | null;
  timetable: {day: string; meals: Record<Slot, string>}[] | null;
  checks: {complete_days: number; total_meals: number; max_repetitions: number;
    reference_checks_passed: boolean; synthetic_meal_bound_passed: boolean;
    ingredient_text_filter_passed: boolean; diet_mix_passed: boolean} | null;
};

export default function DiabetesDemo({ onSignInRequired }: {
  onSignInRequired: (message: string) => void;
}) {
  const [scenario, setScenario] = useState<Scenario>("vegetarian");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  async function generate() {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true); setResult(null); setError("");
    try {
      const res = await fetch(API + "/api/nutrition/diabetes-demo", {
        method: "POST", credentials: "include", cache: "no-store",
        signal: controller.signal, headers: { "Content-Type": "application/json" },
        body: JSON.stringify({scenario}),
      });
      if (controller.signal.aborted) return;
      if (res.status === 401) {
        onSignInRequired("Your session has expired. Please sign in again.");
        return;
      }
      if (res.status === 429) throw new Error("A demonstration is already running. Try again shortly.");
      if (!res.ok) throw new Error("Demonstration unavailable. Check the backend solver setup.");
      const data = await res.json() as Result;
      if (controller.signal.aborted) return;
      if (data.synthetic_research_only !== true || data.personalized !== false ||
          data.scenario !== scenario || (data.timetable !== null &&
          (data.status !== "feasible_joint_research_week" || data.timetable.length !== 7 ||
           data.checks?.total_meals !== 28 || !data.checks.reference_checks_passed ||
           !data.checks.synthetic_meal_bound_passed || !data.checks.ingredient_text_filter_passed ||
           !data.checks.diet_mix_passed))) {
        throw new Error("Unexpected demonstration result.");
      }
      setResult(data);
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Unable to run demonstration.");
    } finally {
      if (!controller.signal.aborted) { pending.current = null; setBusy(false); }
    }
  }

  return <section className="dd-panel" aria-label="Diabetes timetable demonstration">
    <div className="dd-head"><h2>Diabetes timetable demo</h2><span>Test scenario</span></div>
    <p>Illustrative timetable generated from a fictional profile, not your personal diet plan.</p>
    <div className="dd-controls">
      <label>Scenario
        <select value={scenario} disabled={busy} onChange={e => {
          setScenario(e.target.value as Scenario); setResult(null); setError("");
        }}>
          <option value="vegetarian">Vegetarian</option>
          <option value="omnivore">Mixed diet</option>
          <option value="vegetarian_exclusions">Vegetarian · peanut and mushroom filter test</option>
        </select>
      </label>
      <button type="button" disabled={busy} onClick={() => void generate()}>
        {busy ? "Generating…" : "Generate demonstration"}
      </button>
    </div>
    {busy && <p role="status">Checking the seven-day timetable…</p>}
    {error && <p role="alert">{error}</p>}
    {result && !result.timetable && <p role="status">
      {result.solver_status === "INFEASIBLE" ? "No timetable meets this test scenario's constraints." :
        result.solver_status === "UNKNOWN" ? "No timetable found within the solver time limit. Try again." :
        "No verified timetable is available for this test scenario."}
    </p>}
    {result?.timetable && result.checks && <>
      <div className="dd-summary" role="status">
        <span>{result.checks.complete_days} days</span>
        <span>{result.checks.total_meals} meals</span>
        <span>Maximum {result.checks.max_repetitions} repeats</span>
        <span>Model checks passed</span>
      </div>
      <div className="dd-table"><table>
        <caption>Fictional test timetable · food names only</caption>
        <thead><tr><th scope="col">Day</th>{slots.map(s => <th scope="col" key={s}>{s}</th>)}</tr></thead>
        <tbody>{result.timetable.map(day => <tr key={day.day}>
          <th scope="row">{day.day}</th>{slots.map(s => <td key={s}>{day.meals[s]}</td>)}
        </tr>)}</tbody>
      </table></div>
    </>}
  </section>;
}

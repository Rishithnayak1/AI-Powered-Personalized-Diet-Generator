import { useState } from "react";

const slots = ["daily_kcal", "daily_protein_g", "daily", "breakfast", "lunch", "snacks", "dinner"] as const;
const labels = {
  daily_kcal: "Daily energy (kcal)",
  daily_protein_g: "Daily protein (g)",
  daily: "Daily carbs (g)",
  breakfast: "Breakfast carbs (g)",
  lunch: "Lunch carbs (g)",
  snacks: "Snack carbs (g)",
  dinner: "Dinner carbs (g)",
};
const basis = "available_carbohydrate_estimate" as const;
type Meal = { meal: string; minimum: number; maximum: number; carb_basis: typeof basis };
export type CarbRanges = { basis: typeof basis; daily?: [number, number]; daily_kcal?: [number, number]; daily_protein_g?: [number, number]; meals: Meal[] };

export function CarbRangeForm({ active, busy, apply }: {
  active: CarbRanges | null;
  busy: boolean;
  apply: (value: CarbRanges | null) => void;
}) {
  const [error, setError] = useState("");
  return (
    <section className="status-card" style={{ display: "block", padding: 20 }}>
      <details>
        <summary style={{ cursor: "pointer", fontWeight: 700 }}>Daily energy, protein and available carbohydrate ranges</summary>
        <p>Use individually supplied ranges. Carbs here mean available carbohydrate, excluding fibre.
          Leave unrelated rows blank. Daily ranges cover the four listed meals.
          Any daily range under My Nutritional Ranges also applies.</p>
        <form onSubmit={event => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          const next: CarbRanges = { basis, meals: [] };
          for (const slot of slots) {
            const lo = data.get(slot + "Min");
            const hi = data.get(slot + "Max");
            if (!lo && !hi) continue;
            if (!lo || !hi || Number(lo) > Number(hi)) {
              setError("Enter both bounds in ascending order for " + labels[slot] + ".");
              return;
            }
            if (slot === "daily" || slot === "daily_kcal" || slot === "daily_protein_g") next[slot] = [Number(lo), Number(hi)];
            else next.meals.push({ meal: slot, minimum: Number(lo), maximum: Number(hi), carb_basis: basis });
          }
          if (!next.daily_kcal && !next.daily_protein_g && !next.daily && !next.meals.length) {
            setError("Enter at least one range or clear the ranges.");
            return;
          }
          setError("");
          apply(next);
        }} onReset={() => { setError(""); apply(null); }}>
          {slots.map(slot => (
            <div key={slot} style={{ display: "grid", gridTemplateColumns: "1.3fr 1fr 1fr", gap: 8, marginBlock: 10 }}>
              <span>{labels[slot]}</span>
              {["Min", "Max"].map(side => (
                <input key={side} type="number" name={slot + side} placeholder={side}
                  aria-label={labels[slot] + " " + side}
                  min={slot === "daily_kcal" || slot === "daily_protein_g" ? "0.01" : "0"} max="100000" step="0.01" style={{ minWidth: 0 }} />
              ))}
            </div>
          ))}
          {error && <p role="alert">{error}</p>}
          <button type="submit" disabled={busy} className="secondary-button">Apply and generate</button>{" "}
          <button type="reset" disabled={busy} className="secondary-button">Clear these ranges</button>
        </form>
      </details>
      <p role="status">{active ? "Requested ranges · " + [
        active.daily_kcal && active.daily_kcal.join("–") + " kcal/day",
        active.daily_protein_g && active.daily_protein_g.join("–") + " g protein/day",
        active.daily && active.daily.join("–") + " g available carbs/day",
        ...active.meals.map(m => m.meal + " " + m.minimum + "–" + m.maximum + " g carbs"),
      ].filter(Boolean).join(" · ") : "No extra nutrition ranges selected."}
        {" "}These settings reset when you leave this view.</p>
    </section>
  );
}

import { useEffect, useRef, useState } from "react";
import "./RecordedTimetable.css";

type Condition = "diabetes" | "thyroid" | "pcos";
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"] as const;
const SLOTS = ["breakfast", "lunch", "snacks", "dinner"] as const;
type Day = {day: typeof DAYS[number]} & Record<typeof SLOTS[number], string>;
const NUTRIENTS = {
  calories: "Energy (kcal/day)", protein: "Protein (g/day)",
  carbs: "Carbohydrate (g/day)", fats: "Fat (g/day)", fibre: "Fibre (g/day)",
  total_sugars_g: "Total sugar (g/day)", added_sugars_g: "Added sugar (g/day)",
  free_sugars_g: "Free sugar (g/day)", saturated_fat_g: "Saturated fat (g/day)",
  sodium_mg: "Sodium (mg/day)", calcium_mg: "Calcium (mg/day)",
  iron_mg: "Iron (mg/day)", iodine_ug: "Iodine (µg/day)",
} as const;
type Nutrient = keyof typeof NUTRIENTS;
type Target = {nutrient: Nutrient; minimum: string; maximum: string};
type Saved = {days: Day[]; targets: {nutrient: Nutrient; minimum: string | null; maximum: string | null}[]};
type Data = {version: number; timetable: Saved | null; updated_at: string | null};
const blankDays = (): Day[] => DAYS.map(day => ({day, breakfast: "", lunch: "", snacks: "", dinner: ""}));
const API = import.meta.env.DEV ? "" :
  (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const PATH = "/api/nutrition/recorded-timetable";

export default function RecordedTimetable({condition, onSignInRequired}: {
  condition: Condition; onSignInRequired: (message: string) => void;
}) {
  const [saved, setSaved] = useState<Data | null>(null);
  const [days, setDays] = useState<Day[]>(blankDays);
  const [targets, setTargets] = useState<Target[]>([]);
  const [attested, setAttested] = useState(false);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const signIn = useRef(onSignInRequired);
  signIn.current = onSignInRequired;

  async function request(path: string, signal: AbortSignal, body?: unknown): Promise<Data> {
    const res = await fetch(API + PATH + path, {
      signal, credentials: "include", cache: "no-store",
      ...(body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}),
    });
    if (res.status === 401) {
      signIn.current("Your session has expired. Please sign in again.");
      throw new Error("Please sign in again.");
    }
    if (res.status === 409) throw new Error("Profile or timetable changed. Reload before continuing.");
    if (res.status === 422) throw new Error("Check the entered days and target bounds.");
    if (!res.ok) throw new Error("Unable to access the timetable.");
    return await res.json() as Data;
  }

  function accept(data: Data) {
    setSaved(data);
    setDays(data.timetable?.days.map(d => ({...d})) ?? blankDays());
    setTargets(data.timetable?.targets.map(t => ({
      nutrient: t.nutrient, minimum: t.minimum ?? "", maximum: t.maximum ?? "",
    })) ?? []);
    setAttested(false);
    setEditing(false);
    setConfirmDelete(false);
  }

  function load() {
    pending.current?.abort();
    const c = new AbortController();
    pending.current = c; setBusy(true); setError(""); setNotice("");
    void request("?condition=" + condition, c.signal).then(data => {
      if (!c.signal.aborted) accept(data);
    }).catch(e => {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : "Unable to load timetable.");
    }).finally(() => {
      if (!c.signal.aborted) {pending.current = null; setBusy(false);}
    });
  }
  useEffect(() => {
    load();
    return () => pending.current?.abort();
    // The parent remounts this component on condition change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [condition]);

  async function persist(remove = false) {
    if (!saved || pending.current || (!remove && !attested)) return;
    const c = new AbortController(); pending.current = c;
    setBusy(true); setError(""); setNotice("");
    try {
      const body = remove ? {condition, expected_version: saved.version} : {
        condition, expected_version: saved.version, source: "self_reported_dietitian_plan",
        days, targets: targets.map(t => ({nutrient: t.nutrient, basis: "daily_total",
          minimum: t.minimum.trim() === "" ? null : t.minimum,
          maximum: t.maximum.trim() === "" ? null : t.maximum})),
      };
      const data = await request(remove ? "/delete" : "", c.signal, body);
      if (!c.signal.aborted) {accept(data); setNotice(remove ? "Timetable removed." : "Timetable saved.");}
    } catch (e) {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : "Unable to save timetable.");
    } finally {
      if (!c.signal.aborted) {pending.current = null; setBusy(false);}
    }
  }

  function addTarget() {
    const nutrient = (Object.keys(NUTRIENTS) as Nutrient[]).find(n => !targets.some(t => t.nutrient === n));
    if (nutrient) setTargets(t => [...t, {nutrient, minimum: "", maximum: ""}]);
  }

  return <section className="rt-panel" aria-label="Recorded diet timetable">
    <header className="rt-heading"><div>
      <h1>Your diet timetable</h1>
      <p>Record the meals and targets provided by your dietitian.</p>
    </div>
      {saved && !editing && <button type="button" disabled={busy}
        onClick={() => {setEditing(true); setNotice(""); setConfirmDelete(false);}}>
        {saved.timetable ? "Edit timetable" : "Add timetable"}
      </button>}
    </header>
    {busy && <p role="status">Updating timetable…</p>}
    {error && <p className="rt-alert" role="alert">{error}{" "}
      <button type="button" disabled={busy} onClick={load}>Reload</button></p>}
    {notice && <p role="status">{notice}</p>}
    {saved && !saved.timetable && !editing && <p>No timetable recorded yet.</p>}
    {saved && (editing || saved.timetable) && <>
      <form onSubmit={e => {e.preventDefault(); void persist();}}>
        <fieldset className="rt-fields" disabled={busy}>
          <div className="rt-table"><table>
            <caption>{editing ? "Copy the provided meals and quantities as written. Leave unprovided meals blank." :
              "Dietitian-provided timetable · source reported by you"}</caption>
            <thead><tr><th scope="col">Day</th>{SLOTS.map(s => <th scope="col" key={s}>{s}</th>)}</tr></thead>
            <tbody>{days.map((day, i) => <tr key={day.day}>
              <th scope="row">{day.day}</th>
              {SLOTS.map(slot => <td key={slot}>{editing ?
                <textarea aria-label={day.day + " " + slot} maxLength={500} rows={2}
                  value={day[slot]} onChange={e => setDays(old => old.map((d, n) =>
                    n === i ? {...d, [slot]: e.target.value} : d))} /> :
                (day[slot] || "—")}</td>)}
            </tr>)}</tbody>
          </table></div>
          <h2>Daily nutrition targets</h2>
          {targets.length === 0 && <p>{editing ? "Optional: enter only targets you were given." : "No targets recorded."}</p>}
          {targets.map((target, i) => <div className="rt-target" key={i}>
            {editing ? <>
              <label>Nutrient<select value={target.nutrient} onChange={e => setTargets(old => old.map((t, n) =>
                i === n ? {...t, nutrient: e.target.value as Nutrient} : t))}>
                {(Object.keys(NUTRIENTS) as Nutrient[]).filter(n => n === target.nutrient ||
                  !targets.some(t => t.nutrient === n)).map(n => <option key={n} value={n}>{NUTRIENTS[n]}</option>)}
              </select></label>
              {(["minimum", "maximum"] as const).map(bound => <label key={bound}>{bound}
                <input type="number" min="0" max="100000" step="any" value={target[bound]}
                  onChange={e => setTargets(old => old.map((t, n) => n === i ? {...t, [bound]: e.target.value} : t))} />
              </label>)}
              <button type="button" onClick={() => setTargets(old => old.filter((_, n) => i !== n))}>Remove</button>
            </> : <><strong>{NUTRIENTS[target.nutrient]}</strong>
              <span>Min: {target.minimum || "—"}</span><span>Max: {target.maximum || "—"}</span></>}
          </div>)}
          {editing && <>
            <button type="button" disabled={targets.length >= Object.keys(NUTRIENTS).length} onClick={addTarget}>Add target</button>
            <label className="rt-confirm"><input type="checkbox" checked={attested} required
              onChange={e => setAttested(e.target.checked)} />
              These entries are copied from my dietitian-provided plan, not generated by POSHIKA.</label>
            <div className="rt-actions">
              <button className="rt-primary" type="submit" disabled={!attested || busy ||
                !days.some(day => SLOTS.some(slot => day[slot].trim())) ||
                targets.some(t => !t.minimum && !t.maximum)}>Save timetable</button>
              <button type="button" onClick={() => {accept(saved); setError("");}}>Cancel</button>
            </div>
          </>}
        </fieldset>
      </form>
      {!editing && saved.timetable && <div className="rt-actions">
        {confirmDelete ? <><span>Remove this timetable?</span>
          <button type="button" disabled={busy} onClick={() => void persist(true)}>Confirm removal</button>
          <button type="button" disabled={busy} onClick={() => setConfirmDelete(false)}>Cancel</button>
        </> : <button type="button" disabled={busy} onClick={() => setConfirmDelete(true)}>Remove timetable</button>}
      </div>}
    </>}
  </section>;
}

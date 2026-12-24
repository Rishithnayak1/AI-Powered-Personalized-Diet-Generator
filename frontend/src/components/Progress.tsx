import { useEffect, useState } from "react";
import "./Progress.css";

const keys = ["calories", "protein", "carbs", "fats", "fibre"] as const;
type Key = typeof keys[number];
type Food = { id: string; name: string };
type Day = {
  day: string;
  entries: { id: number; name: string; grams: number }[];
  totals: Record<Key, number>;
  adherence: number | null;
  plan: null | {
    targets: Record<Key, number>;
    meals: (Food & { grams: number; slot: string })[];
  };
};
type Report = { today: string; foods: Food[]; week: Day[] };
const base = import.meta.env.DEV ? "" : (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const api = base + "/api/progress";

function Bar({ value, target }: {value: number; target?: number}) {
  if (!target) return null;
  const percent = Math.round(value / target * 100);
  const color = percent < 90 ? "#2864ab" : percent <= 110 ? "#087564"
    : percent <= 120 ? "#b45b10" : "#b63136";
  return <div className="diary-bar"><div style={{
    width: Math.min(100, value / target * 100) + "%",
    background: color
  }} /></div>;
}

export default function Progress() {
  const [report, setReport] = useState<Report>();
  const [date, setDate] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [key, setKey] = useState<Key>("calories");
  const [food, setFood] = useState("");
  const [grams, setGrams] = useState("100");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setError("");
    fetch(api + (date ? "?day=" + date : ""), {
      credentials: "include", cache: "no-store", signal: controller.signal
    }).then(async res => {
      if (!res.ok) throw Error();
      const data: Report = await res.json();
      if (!controller.signal.aborted) setReport(data);
    }).catch(() => {
      if (!controller.signal.aborted) setError("Couldn’t load your diary. Check your connection and sign-in.");
    });
    return () => controller.abort();
  }, [date, refresh]);

  function reload(next: string) {
    setReport(undefined);
    setDate(next);
    setFood("");
    setGrams("100");
    setRefresh(n => n + 1);
  }

  async function save(path: string, body?: object) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const res = await fetch(api + path, {
        method: "POST", credentials: "include",
        headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
      });
      if (!res.ok) throw Error();
      reload(date);
    } catch {
      setError("Change unconfirmed. Refresh the diary before trying again.");
    } finally {
      setBusy(false);
    }
  }

  if (!report) return error ? <div role="alert">{error} <button onClick={() => reload("")}>Retry today</button></div>
    : <p role="status">Loading diary…</p>;
  const d = report.week[6];
  const logged = report.week.filter(x => x.entries.length);
  const scores = logged.flatMap(x => x.adherence == null ? [] : [x.adherence]);
  const unit = key === "calories" ? "kcal" : "g";
  return <section className="diary">
    <header><h2>Nutritional progress</h2>
      <label>Diary date (IST) <input type="date" value={d.day} max={report.today}
        disabled={busy} onChange={e => e.target.value && reload(e.target.value)} /></label>
      <button disabled={busy} onClick={() => reload("")}>Today</button>
    </header>
    {error && <p role="alert">{error} <button onClick={() => reload(date)}>Refresh</button></p>}
    <article>
      <h3>Food diary</h3>
      {d.plan && <><p>Choose a planned serving to fill in the form. Adjust the grams to what you ate.</p>
        <div className="diary-row">{d.plan.meals.map((m,i) =>
          <button key={i} disabled={busy} onClick={() => {setFood(m.id); setGrams(String(m.grams));}}>
            {m.slot} · {m.name} · {m.grams} g</button>)}</div></>}
      <form onSubmit={e => {e.preventDefault(); void save("", {day:d.day, food_id:food, grams:Number(grams)});}}>
        <label>Food<select required disabled={busy} value={food} onChange={e => setFood(e.target.value)}>
          <option value="">Select a dish</option>
          {report.foods.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select></label>
        <label>Grams<input required disabled={busy} type="number" min="0.1" max="5000" step="0.1"
          value={grams} onChange={e => setGrams(e.target.value)} /></label>
        <button disabled={busy} type="submit">Log food</button>
      </form>
      {d.entries.map(e => <div className="diary-row" key={e.id}>
        <span>{e.name} · {e.grams} g</span>
        <button disabled={busy} onClick={() => void save("/"+e.id+"/delete")}>Remove</button>
      </div>)}
      {!d.entries.length && <p>No food logged for this date.</p>}
    </article>
    <article>
      <h3>Intake / daily target</h3>
      <p>Blue below 90% · Green 90–110% · Orange 111–120% · Red above 120%.
        Colours show distance from the target, not medical risk.</p>
      {!d.plan && <p>No saved plan for this date. Intake can still be logged.</p>}
      {keys.map(k => {
        const t = d.plan?.targets[k], v = d.totals[k];
        return <div key={k}><div className="diary-row"><strong>{k === "fibre" ? "Fibre (planned)" : k}</strong>
          <span>{d.entries.length ? v : "—"} / {t ?? "—"} {k === "calories" ? "kcal" : "g"}
          {t && d.entries.length ? " · "+ Math.round(v/t*100)+"%" : ""}</span></div>
          <Bar value={v} target={t}/></div>;
      })}
      <h3>Plan adherence · {d.adherence == null ? "—" : d.adherence+"%"}</h3>
      <p>Each planned serving counts equally. Half a portion earns half credit. Extra grams and other dishes add nutrients only. The first entry fixes the day’s plan until all entries are removed.</p>
    </article>
    <article>
      <h3>Last seven days · {logged.length}/7 logged</h3>
      <label>Show <select value={key} onChange={e => setKey(e.target.value as Key)}>
        {keys.map(k => <option key={k}>{k}</option>)}</select></label>
      {report.week.map(x => <div key={x.day}>
        <div className="diary-row"><button disabled={busy} onClick={() => reload(x.day)}>{x.day}</button>
          <span>{x.entries.length ? x.totals[key] : "—"} / {x.plan?.targets[key] ?? "—"} {unit}</span></div>
        <Bar value={x.totals[key]} target={x.plan?.targets[key]} /></div>)}
      <p>Mean adherence · {scores.length ? Math.round(scores.reduce((a,b) => a+b,0)/scores.length)+"%" : "—"} across {scores.length} logged days with a plan.</p>
    </article>
  </section>;
}

import { useEffect, useState } from "react";

const url = (import.meta.env.DEV ? "" :
  (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "")) +
  "/api/profile/food-preferences";

const fields = ["allergies", "excluded", "preferred"] as const;
type Field = typeof fields[number];
type Values = Record<Field, string[]>;
const labels = {
  allergies: "Food allergies",
  excluded: "Always exclude dishes or ingredients",
  preferred: "Prefer these ingredients",
};
const hints = {
  allergies: "Peanut, milk, egg",
  excluded: "Mushroom, onion, upma",
  preferred: "Paneer, spinach, tofu",
};
const display = (v: Values) => ({
  allergies: v.allergies.join(", "),
  excluded: v.excluded.join(", "),
  preferred: v.preferred.join(", "),
});

export default function FoodPreferences({onSaved, busy}: {
  onSaved: () => void; busy: boolean;
}) {
  const [draft, setDraft] = useState<ReturnType<typeof display> | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setError("");
    fetch(url, { credentials: "include", signal: controller.signal })
      .then(async r => {
        if (!r.ok) throw Error();
        const values = display(await r.json());
        if (!controller.signal.aborted) setDraft(values);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Unable to load your food preferences.");
      });
    return () => controller.abort();
  }, [attempt]);

  async function save() {
    if (!draft || saving || busy) return;
    setSaving(true);
    setError("");
    setMessage("");
    try {
      const body = Object.fromEntries(fields.map(k =>
        [k, draft[k].split(",").map(s => s.trim()).filter(Boolean)]));
      const r = await fetch(url, {
        method: "POST", credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await r.json();
      if (!r.ok) throw Error(typeof data.detail === "string" ? data.detail :
        "Check each name and use up to 50 entries per field.");
      setDraft(display(data));
      setMessage("Preferences saved.");
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save preferences.");
    } finally { setSaving(false); }
  }

  return (
    <details style={{background:"#fff", color:"#17483b", padding:"16px 20px",
      border:"1px solid #cce4d8", borderRadius:16, marginBottom:18, width:"100%", boxSizing:"border-box"}}>
      <summary style={{cursor:"pointer", fontWeight:700}}>Food preferences &amp; allergies</summary>
      <p>Separate names with commas. Remove a name and save to clear it. Exclusions always take priority.</p>
      <p>Filters use recorded recipe text and some common aliases. Check ingredients and cross-contact yourself.
        Older plans in Meal History may contain excluded foods.</p>
      {draft && <form onSubmit={e => { e.preventDefault(); void save(); }}>
        {fields.map(k => <label key={k} style={{display:"block",margin:"14px 0",fontWeight:600}}>
          {labels[k]}
          <input style={{display:"block",width:"100%",boxSizing:"border-box",padding:12,
            border:"1px solid #9ebeb0",borderRadius:9,marginTop:5,color:"#173c31",background:"#fff"}}
            value={draft[k]} placeholder={hints[k]} disabled={saving}
            onChange={e => {setDraft({...draft,[k]:e.target.value}); setMessage(""); setError("");}} />
        </label>)}
        <button type="submit" disabled={saving || busy} style={{background:"#14634d",color:"white",
          padding:"12px 18px",borderRadius:10,border:0,cursor:"pointer"}}>
          {saving ? "Saving…" : "Save & refresh weekly plan"}
        </button>
      </form>}
      {error && <p role="alert" style={{color:"#962f24"}}>{error}</p>}
      {!draft && (error ? <button type="button" onClick={() => setAttempt(a => a+1)}>Retry</button> : "Loading…")}
      <span role="status">{message}</span>
    </details>
  );
}

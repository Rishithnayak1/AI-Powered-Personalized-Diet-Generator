import {useState,useEffect} from "react";

const fields = ["calories","protein","carbs","fats"] as const;
export type Ranges = Record<typeof fields[number], [number,number]> & {limits?:Record<string,number>};
export function RangeForm({apply,busy,pcos=false}:{pcos?:boolean;apply:(r:Ranges|null)=>void;busy:boolean}){
const [error,setError]=useState("");
 return (
   <details className="status-card"
     style={{
       display: "block",
       padding: "22px",
       borderRadius: "18px",
       marginBottom: "20px",
     }}
   >

     <summary
       style={{
         cursor: "pointer",
         fontSize: "19px",
         fontWeight: 700,
       }}
     >
       My Nutritional Ranges
     </summary>
     <p style={{ marginTop: "14px" }}>
       Enter your daily minimum and maximum nutritional
       requirements. Every generated day must satisfy
       your selected ranges.
     </p>
 <form onSubmit={e=>{
 e.preventDefault(); const data=new FormData(e.currentTarget); const r={} as Ranges;
 for(const k of fields){
 const a=Number(data.get(k+"min")), b=Number(data.get(k+"max"));
 if(a>b || a<=0){setError("Check the range for "+k);return}
 r[k]=[a,b];
 }
 if(pcos){
 const limits:Record<string,number>={}
 for(const k of ["fibre_min_g","sodium_max_mg","saturated_fat_max_g"]){
 if(data.get(k))limits[k]=Number(data.get(k))
 }
 r.limits=limits
 }
 setError("");apply(r)
 }}>
 {fields.map(k=><div key={k} style={{display:"grid",gridTemplateColumns:"1.4fr 1fr 1fr",gap:8,marginBottom:10,alignItems:"center"}}>
 <span>{k === "carbs" ? "Available carbs" : k} ({k==="calories"?"kcal":"g"})</span>
 {["min","max"].map(t=><input key={t} required name={k+t} aria-label={k+" "+t} type="number" step="any" min="0.01" max="100000" placeholder={t} style={{minWidth:0,width:"100%",padding:8}}/>)}</div>)}
 {pcos&&<fieldset><legend>Optional clinician-supplied daily limits</legend>
 {Object.entries({fibre_min_g:"Minimum fibre (g)",sodium_max_mg:"Maximum sodium (mg)",saturated_fat_max_g:"Maximum saturated fat (g)"}).map(([key,label])=><label style={{display:"block"}} key={key}>{label} <input type="number" min="0.01" max="100000" step="any" name={key}/></label>)}</fieldset>}
 {error&&<p role="alert">{error}</p>}
       <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "12px",
          marginTop: "20px",
        }}
      >

        <button
          type="submit"
          className="secondary-button"
          disabled={busy}
          style={{
            padding: "14px 24px",
            borderRadius: "12px",
            fontWeight: 600,
            cursor: busy ? "wait" : "pointer",
          }}
        >
          {busy
            ? "Generating Diet Plan..."
            : "Generate Diet Plan"}
        </button>

        <button
          type="button"
          className="secondary-button"
          disabled={busy}
          onClick={() => {
            setError("");
            apply(null);
          }}
          style={{
            padding: "14px 24px",
            borderRadius: "12px",
            fontWeight: 600,
          }}
        >
          {pcos
            ? "Clear Draft"
            : "Use Reference Menu"}
        </button>

      </div>

    </form>

  </details>

  );
}

import {createPortal} from "react-dom";
type Day={day:string};
/* Chat responses now come from the authenticated backend endpoint. */
/*
 const q=input.toLowerCase();
 const day=days.find(d=>q.includes(d.day.toLowerCase()))??days.find(d=>d.day===current)??days[0];
 const meals=day.meals;
 const dish=meals.find(m=>q.includes(m.meal.toLowerCase().replace(/s$/,""))||q.includes(m.food_item.toLowerCase()));
 const title=(m:Dish)=>m.food_item+" ("+(m.portion_g??m.reference_serving_g??"unknown")+" g)";
 const keys=metrics.filter(([k,,,re])=>re.test(q)&&!(k==="total_sugars_g"&&q.includes("added sugar")));
 const total=(d:Day,k:string)=>((d.selected_meal_totals??d.totals??{}) as Values)[k];
 if(/medicin|dose|insulin|treat|glucose|blood sugar|should i|safe|prescri|diagnos/.test(q))return "I can explain recorded nutrition. Please ask your clinician about treatment or suitability.";
 if(/recipe|cook|prepare|ingredient|make/.test(q))return !dish?"Name a meal, for example “Tuesday lunch recipe”.":title(dish)+"\n"+
   (dish.portion_scale && dish.portion_scale !== 1
     ? "Ingredients below describe the original " + dish.catalogue_serving_g + " g recipe. Serve " +
       Math.round(100 * dish.portion_scale) + "% of each component.\n"
     : "") + [dish.ingredients,dish.preparation_method].filter(Boolean).join("\n").trim() + (!dish.preparation_method?"\nOpen the recipe icon on the meal card for more details.":"");
 if(/replace|swap|change/.test(q))return "Open the weekly timetable and choose Replace Food if available on the meal card. I cannot change your plan from chat.";
 if(/what is|what are|explain/.test(q)&&keys.length&&!dish&&!/my|today|week/.test(q))return ({"protein":"Protein helps build and repair tissues.","carbs":"Carbohydrates are a source of energy.","fibre":"Fibre is a carbohydrate that supports digestion.","calories":"Calories measure food energy.","sodium_mg":"Sodium is a mineral found in salt and many foods.","fats":"Fats supply energy and help absorb certain vitamins.","added_sugars_g":"Added sugar is sugar added during preparation or processing.","total_sugars_g":"Total sugar includes naturally occurring and added sugars."} as Record<string,string>)[keys[0][0]];
 if(keys.length)return keys.map(([k,label,unit])=>{
 const weekly=/week|average|each day|which day/.test(q);
 const list=weekly?days.map(d=>[d.day,total(d,k)] as const):meals.map(m=>[m.food_item,(m.nutrition as Values)[k]] as const);
 const fmt=(v:unknown)=>typeof v==="number"&&Number.isFinite(v)?Number(v.toFixed(2))+" "+unit:"unavailable";
 if(/highest|lowest|most|least|richest|maximum|minimum/.test(q)){
 if(list.some(([,v])=>typeof v!=="number"))return label+" ranking unavailable because some values are missing.";
 const best=list.sort((a,b)=>(a[1]!-b[1]!)*(/lowest|least|minimum/.test(q)?1:-1))[0];
 return label+" · "+best[0]+" — "+fmt(best[1])
 }
 if(weekly){
 if(list.some(([,v])=>typeof v!=="number"))return label+" weekly result unavailable because some days lack data.";
 const sum=list.reduce((a,[,v])=>a+v!,0);
 return label+" · weekly total "+fmt(sum)+" · daily average "+fmt(sum/list.length)
 }
 if(/breakdown|each meal|per meal/.test(q))return label+"\n"+list.map(([name,v])=>name+" · "+fmt(v)).join("\n");
 return label+" · "+(dish?dish.food_item:day.day)+" — "+fmt(dish?(dish.nutrition as Values)[k]:total(day,k))
 }).join("\n");
 if(dish)return day.day+" · "+title(dish);
 if(/menu|meal|serving|portion|plan|eat/.test(q))return day.day+"\n"+meals.map(m=>m.meal+" · "+title(m)).join("\n");
 return "I can check a meal, compare nutrients or find a recipe. Try “Which meal has the most protein?” or “What is my weekly calorie average?”";
}
*/
const CHAT_API=import.meta.env.DEV?"":(import.meta.env.VITE_API_BASE_URL||"").replace(/\/$/,"");
export function PlanChat({day,inline=false}:{day?:Day;days?:Day[];inline?:boolean}){
 const [open,toggle]=useState(false);
 const [messages,set]=useState<Array<{role:"user"|"assistant";text:string;data?:any}>>([]);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const [log,setLog]=useState<HTMLDivElement|null>(null);
 useEffect(()=>{if(log)log.scrollTop=log.scrollHeight},[open,messages,log]);
 async function ask(q:string){
  if(!q.trim()||busy)return;
  setError(""); set(prev=>[...prev.slice(-28),{role:"user",text:q}]); setBusy(true);
  try { const response=await fetch(`${CHAT_API}/api/chat`,{method:"POST",credentials:"include",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:q})});
   const data=await response.json().catch(()=>null); if(!response.ok)throw new Error(data?.detail||"Chat request failed");
   set(prev=>[...prev,{role:"assistant",text:data.reply,data:data.data}]);
  } catch(error) { const text=error instanceof Error?error.message:"Unable to contact POSHIKA chat."; setError(text); set(prev=>[...prev,{role:"assistant",text}]); }
  finally {setBusy(false)}
 }
 const btn={background:"#07594e",color:"white",border:0,borderRadius:18,padding:"10px 14px",cursor:"pointer",fontWeight:600};
 function reset(){set([]);setError("");}
 function structured(data:any){
  const d=data||{}; const nutrition=d.nutrition_per_serving||d.nutrition;
  return <div style={{display:"grid",gap:6,marginTop:6}}>
   {nutrition&&<div style={{display:"grid",gridTemplateColumns:"repeat(3,1fr)",gap:4,fontSize:12}}>{Object.entries(nutrition).map(([key,value])=><div key={key} style={{border:"1px solid #c9e1db",borderRadius:8,padding:5}}><strong>{key}</strong><br/>{value===null?"Unavailable":String(value)}</div>)}</div>}
   {d.ingredients&&<div style={{fontSize:12}}><strong>Ingredients</strong>{(d.ingredients as string[]).map((item:string,i:number)=><div key={i}>{item}</div>)}</div>}
   {d.preparation_method&&<div><strong>Instructions</strong><div style={{whiteSpace:"pre-wrap"}}>{d.preparation_method}</div></div>}
   {d.current_meal&&d.proposed_meal&&<div style={{fontSize:12}}><strong>Current → proposed</strong><br/>{d.current_meal.food_item} ({d.current_meal.portion_g} g) → {d.proposed_meal.food_item} ({d.proposed_meal.portion_g} g)</div>}
   {d.plan?.days&&<div style={{fontSize:12}}><strong>Weekly timetable preview</strong>{d.plan.days.map((x:any)=><div key={x.day}><b>{x.day}</b>: {x.meals?.map((meal:any)=>`${meal.meal}: ${meal.food_item} (${meal.portion_g}g)`).join(" · ")}</div>)}</div>}
   {d.proposal_id&&<div style={{display:"flex",gap:5,flexWrap:"wrap"}}><button type="button" style={{...btn,fontSize:12}} onClick={()=>ask(`confirm ${d.proposal_id}`)}>Apply changes</button><button type="button" style={{...btn,fontSize:12,background:"#6b4b45"}} onClick={()=>ask(`cancel ${d.proposal_id}`)}>Cancel</button><button type="button" style={{...btn,fontSize:12}} onClick={()=>ask("Show another option")}>Show another option</button></div>}
  </div>;
 }
 const chat = <div style={{position:inline?"static":"fixed",bottom:inline?undefined:18,right:inline?undefined:16,zIndex:inline?undefined:9999,font:"15px/1.5 system-ui",color:"#193b36",textAlign:"left",width:inline?"100%":undefined}}>
 {!open?<button type="button" style={{...btn,padding:"14px 22px",boxShadow:"0 4px 16px #0003"}} onClick={()=>toggle(true)}>Ask POSHIKA</button>:
 <section aria-label="POSHIKA chat" style={{display:"flex",flexDirection:"column",gap:10,width:inline?"100%":"min(365px,calc(100vw - 64px))",height:"min(500px,70dvh)",background:"white",border:"1px solid #bedad3",borderRadius:20,padding:14,boxShadow:"0 10px 45px #0003"}}>
 <div style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}><strong>Ask POSHIKA · {day?.day ?? "your plan"}</strong><div style={{display:"flex",gap:5}}><button type="button" style={btn} onClick={reset}>Reset</button><button type="button" style={btn} onClick={()=>toggle(false)}>Close</button></div></div>
 <div ref={setLog} role="log" style={{overflowY:"auto",flex:1}}>Ask about nutrition, recipes, or your timetable. {day ? `Current day: ${day.day}.` : "Your personalized plan will be used when available."}
 {messages.map((m,i)=><div key={i} style={{margin:"9px 0",marginLeft:m.role==="assistant"?0:32,background:m.role==="assistant"?"#edf5f2":"#07594e",color:m.role==="assistant"?"#173b36":"white",borderRadius:14,padding:10,whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}><div>{m.text}</div>{m.role==="assistant"&&structured(m.data)}</div>)}</div>
 {error&&<div role="alert" style={{color:"#a83232",fontSize:12}}>{error}</div>}
 <div style={{display:"flex",flexWrap:"wrap",gap:5}}>{["Protein in 200 g paneer","Generate my weekly plan","Replace Saturday lunch with vegetarian"].map(q=><button type="button" key={q} style={{...btn,fontSize:12,padding:7}} onClick={()=>ask(q)}>{q}</button>)}</div>
 <form style={{display:"flex",gap:6}} onSubmit={e=>{e.preventDefault();ask(String(new FormData(e.currentTarget).get("question")||""));e.currentTarget.reset()}}>
 <input autoFocus name="question" aria-label="Your question" placeholder="Ask POSHIKA…" maxLength={2000} required style={{flex:1,minWidth:0,padding:10,border:"1px solid #9ebbb5",borderRadius:14,color:"#123",background:"white"}}/><button style={btn} type="submit" disabled={busy}>{busy?"…":"Send"}</button></form></section>}
 </div>;
 return inline ? chat : createPortal(chat,document.body);
}

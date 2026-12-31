import {useState} from "react";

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
 <span>{k} ({k==="calories"?"kcal":"g"})</span>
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

import {useRef,useEffect} from "react";
import {createPortal} from "react-dom";
type Values=Record<string,number|null|undefined>;
type Dish={meal:string;food_item:string;nutrition:object;portion_g?:number;reference_serving_g?:number;ingredients?:unknown;preparation_method?:unknown};
type Day={day:string;meals:Dish[];totals?:object;selected_meal_totals?:object};
const metrics=[
 ["calories","Calories","kcal",/calor|kcal|energy/],
 ["protein","Protein","g",/protein/],
 ["carbs","Carbohydrates","g",/carb/],
 ["fats","Fat","g",/\bfats?\b/],
 ["fibre","Fibre","g",/fib[er][er]/],
 ["sodium_mg","Sodium","mg",/sodium/],
 ["added_sugars_g","Added sugar","g",/added sugar/],
 ["total_sugars_g","Total sugar","g",/sugar/]
] as const;
function reply(days:Day[],current:string,input:string){
 const q=input.toLowerCase();
 const day=days.find(d=>q.includes(d.day.toLowerCase()))??days.find(d=>d.day===current)??days[0];
 const meals=day.meals;
 const dish=meals.find(m=>q.includes(m.meal.toLowerCase().replace(/s$/,""))||q.includes(m.food_item.toLowerCase()));
 const title=(m:Dish)=>m.food_item+" ("+(m.portion_g??m.reference_serving_g??"unknown")+" g)";
 const keys=metrics.filter(([k,,,re])=>re.test(q)&&!(k==="total_sugars_g"&&q.includes("added sugar")));
 const total=(d:Day,k:string)=>((d.selected_meal_totals??d.totals??{}) as Values)[k];
 if(/medicin|dose|insulin|treat|glucose|blood sugar|should i|safe|prescri|diagnos/.test(q))return "I can explain recorded nutrition. Please ask your clinician about treatment or suitability.";
 if(/recipe|cook|prepare|ingredient|make/.test(q))return !dish?"Name a meal, for example “Tuesday lunch recipe”.":title(dish)+"\n"+[dish.ingredients,dish.preparation_method].filter(Boolean).join("\n").trim() + (!dish.preparation_method?"\nOpen the recipe icon on the meal card for more details.":"");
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
export function PlanChat({day,days}:{day:Day;days:Day[]}){
 const [open,toggle]=useState(false);
 const [messages,set]=useState<string[]>([]);
 const log=useRef<HTMLDivElement>(null);
 useEffect(()=>{if(log.current)log.current.scrollTop=log.current.scrollHeight},[open,messages]);
 function ask(q:string){if(q.trim())set(prev=>[...prev.slice(-28),q,reply(days,day.day,q)])}
 const btn={background:"#07594e",color:"white",border:0,borderRadius:18,padding:"10px 14px",cursor:"pointer",fontWeight:600};
 return createPortal(<div style={{position:"fixed",bottom:18,right:16,zIndex:9999,font:"15px/1.5 system-ui",color:"#193b36",textAlign:"left"}}>
 {!open?<button type="button" style={{...btn,padding:"14px 22px",boxShadow:"0 4px 16px #0003"}} onClick={()=>toggle(true)}>Ask POSHIKA</button>:
 <section aria-label="POSHIKA chat" style={{display:"flex",flexDirection:"column",gap:10,width:"min(365px,calc(100vw - 64px))",height:"min(500px,70dvh)",background:"white",border:"1px solid #bedad3",borderRadius:20,padding:14,boxShadow:"0 10px 45px #0003"}}>
 <div style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}><strong>Ask POSHIKA · {day.day}</strong><button type="button" style={btn} onClick={()=>toggle(false)}>Close</button></div>
 <div ref={log} role="log" style={{overflowY:"auto",flex:1}}>
 Ask about your selected day or name a weekday. I use the numbers in your timetable.
 {messages.map((m,i)=><div key={i} style={{margin:"9px 0",marginLeft:i%2?0:32,background:i%2?"#edf5f2":"#07594e",color:i%2?"#173b36":"white",borderRadius:14,padding:10,whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{m}</div>)}</div>
 <div style={{display:"flex",flexWrap:"wrap",gap:5}}>{["Most protein","Weekly calories","Lunch recipe"].map(q=><button type="button" key={q} style={{...btn,fontSize:12,padding:7}} onClick={()=>ask(q)}>{q}</button>)}</div>
 <form style={{display:"flex",gap:6}} onSubmit={e=>{e.preventDefault();ask(String(new FormData(e.currentTarget).get("question")||""));e.currentTarget.reset()}}>
 <input autoFocus name="question" aria-label="Your question" placeholder="Ask about a meal…" maxLength={250} required style={{flex:1,minWidth:0,padding:10,border:"1px solid #9ebbb5",borderRadius:14,color:"#123",background:"white"}}/><button style={btn} type="submit">Send</button></form></section>}
 </div>,document.body)
}

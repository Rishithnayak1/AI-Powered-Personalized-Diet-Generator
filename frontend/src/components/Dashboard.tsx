import { CarbRangeForm, type CarbRanges } from "./CarbRangeForm";
import { RangeForm, PlanChat, type Ranges } from "./PlanTools";
import FoodPreferences from "./FoodPreferences";
import NutritionAuditPanel from "./NutritionAuditPanel";
import {
  useEffect,
  useMemo,
  useState,
  useRef,
  type FormEvent
} from "react";

import "./mealChanges.css";


import {
  Activity,
  ArrowRight,
  Calculator,
  ChartNoAxesCombined,
  Droplet,
  Dumbbell,
  Flame,
  Home,
  Info,
  Leaf,
  LogOut,
  MessageCircle,
  RefreshCw,
  Settings,
  Sprout,
  Utensils,
  History,
  Wheat,
  type LucideIcon,
} from "lucide-react";

import type { UserProfile } from "../types/profile";
import type { AuthUser } from "../services/auth";

import {
  assessNutrition,
  type NutritionAssessment,
} from "../services/nutrition";

import {
  generatePersonalizedPlan,
  revisePlan,
  type PlannedMeal,
  type PersonalizedPlanResponse,
} from "../services/personalizedPlan";

import {
  getFoodCatalog,
  getReferenceFoods,
  calculateReferenceFood,
  type FoodRecord,
  type ReferenceFood,
  type ReferenceCalculation,
} from "../services/foods";

import RecipeDialog from "./RecipeDialog";
import RecordedTimetable from "./RecordedTimetable";
import Progress from "./Progress";
import MealHistory from "./MealHistory";
import AccountSettings from "./AccountSettings";

import "./Dashboard.css";


interface DashboardProps {
  profile: UserProfile;
  user: AuthUser;
  onExit: () => void;
  onEditProfile: () => void;
  onNameUpdated: (user: AuthUser) => void;
  onSignInRequired: (message: string) => void;
}


type DashboardTab =
  | "overview"
  | "weekly"
  | "history"
  | "progress"
  | "settings"
  | "chatbot";


type DashboardNav =
  | "Dashboard"
  | "Nutrition Calculator"
  | "Diet Plan"
  | "Meal History"
  | "Progress"
  | "Chatbot"
  | "Settings";


const navigation: Array<{
  label: DashboardNav;
  icon: LucideIcon;
}> = [
  { label: "Dashboard", icon: Home },
  { label: "Nutrition Calculator", icon: Calculator },
  { label: "Diet Plan", icon: Utensils },
  { label: "Meal History", icon: History },
  { label: "Progress", icon: ChartNoAxesCombined },
  { label: "Chatbot", icon: MessageCircle },
  { label: "Settings", icon: Settings },
];


const calculatorNutrients = [
  { key: "calories", label: "Calories", unit: "kcal", icon: Flame },
  { key: "protein", label: "Protein", unit: "g", icon: Dumbbell },
  { key: "carbs", label: "Carbs", unit: "g", icon: Wheat },
  { key: "fats", label: "Fat", unit: "g", icon: Droplet },
  { key: "fibre", label: "Fibre", unit: "g", icon: Sprout },
  { key: "sodium_mg", label: "Sodium", unit: "mg", icon: Droplet },
  { key: "total_sugars_g", label: "Total sugars", unit: "g", icon: Wheat },
  { key: "saturated_fat_g", label: "Saturated fat", unit: "g", icon: Droplet },
] as const;


// ==========================================
// HELPER FUNCTIONS
// ==========================================

function label(value: string): string {

  const labels: Record<string, string> = {
    male: "Male",
    female: "Female",
    vegetarian: "Vegetarian",
    veg: "Vegetarian",
    non_vegetarian: "Non-Vegetarian",
    nonveg: "Non-Vegetarian",
    omnivore: "Omnivore",
    healthy: "No listed condition",
    diabetes: "Diabetes",
    pcos: "PCOD / PCOS",
    weight_loss: "Weight loss",
    weight_gain: "Weight gain",
    muscle_gain: "Muscle gain",
    muscle_gain_fat_loss: "Muscle gain + fat loss",
    muscle_gain_weight_gain: "Muscle gain + weight gain",
    basic: "Basic",
    medium: "Medium",
    intense: "Intense",
    breakfast: "Breakfast",
    lunch: "Lunch",
    snacks: "Snacks",
    dinner: "Dinner",
  };

  return labels[value] ?? value.replaceAll("_", " ");
}


function number(
  value: number | null | undefined,
  decimals = 0
): string {

  if (
    value === undefined ||
    value === null ||
    !Number.isFinite(value)
  ) {
    return "—";
  }

  return value.toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });

}


function getMealArt(meal: string): string {

  const art: Record<string, string> = {
    breakfast: "🍳",
    lunch: "🥗",
    snacks: "🍎",
    dinner: "🍲",
  };

  return art[meal] ?? "🥣";

}


// ==========================================
// DASHBOARD COMPONENT
// ==========================================

type ReferenceMenu = {
  energy_range_kcal?: [number, number];
  scaled_meals?: number;
    goal_review?: {
    goal: string;
    average_kcal: number;
    difference_kcal: number;
    direction_matches: boolean | null;
  };
  energy_context?: {
    resting_kcal_estimate: number;
    expenditure_kcal_estimate: number;
    activity_factor: number;
    is_intake_target: false;
  } | null;

    days: Array<{
    day: string;

    selected_meal_totals?: Record<
      string,
      number | null
    >;

    meals: Array<{
      meal: string;
      food_id: string;
      food_item: string;
      diet_type: string;
      reference_serving_g: number;
      catalogue_serving_g?: number;
      portion_scale?: number;
      nutrition: Record<string, number | null>;
      added_sugar_proxy_g: number | null;
      ingredients: string;
      preparation_method: string;
    }>;
  }>;
};


type ReferenceRevisionRequest = {
  scope: "meal" | "week";
  day?: number;
  meal?: string;
  previous_meals: Array<{
    day: number;
    meal: string;
    food_id: string;
    portion_g: number;
  }>;
};

function ReferenceMenuView({
  profile,
  refreshKey,
  onSignInRequired,
}: {
  profile: UserProfile;
  refreshKey: number;
  onSignInRequired: (message: string) => void;
}) {

  const pcos = profile.healthCondition === "pcos";
  const [carbs, setCarbs] = useState<CarbRanges | null>(null);
  const [ranges,setRanges] = useState<Ranges|null>(null);
  const [energyInputs, setEnergyInputs] = useState(["", ""]);
  const [energyRange, setEnergyRange] = useState<[number, number] | null>(null);
  const [referenceConfirmed,setReferenceConfirmed]=useState(false);
  const [referenceRequested,setReferenceRequested]=useState(false);
  const mode = ranges?"target_review":pcos?"pcos_reference":"reference_menu";
  const [menu, setMenu] =
    useState<ReferenceMenu | null>(null);

  const [selectedDay, setSelectedDay] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [generation, setGeneration] = useState(0);
  const revisionRequest = useRef<ReferenceRevisionRequest | null>(null);

  function requestReferenceChange(scope: "meal" | "week", meal?: string) {
    if (!menu || loading || revisionRequest.current) return;
    revisionRequest.current = {
      scope,
      ...(scope === "meal" ? { day: selectedDay, meal } : {}),
      previous_meals: menu.days.flatMap((d, day) => d.meals.map(m => ({
        day, meal: m.meal, food_id: m.food_id, portion_g: m.reference_serving_g,
      }))),
    };
    setLoading(true);
    setGeneration(g => g + 1);
  }

  const signIn = useRef(onSignInRequired);

  useEffect(() => {
    signIn.current = onSignInRequired;
  }, [onSignInRequired]);

  useEffect(() => {

    const controller = new AbortController();
    const change = revisionRequest.current;
    revisionRequest.current = null;

    // A rejected replacement must leave the displayed reference draft intact.
    if (!change) setMenu(null);
    setError("");
    setLoading(true);

    const base = import.meta.env.DEV
      ? ""
      : (import.meta.env.VITE_API_BASE_URL || "")
          .replace(/\/$/, "");

    async function load() {

      try {

        const response = await fetch(
          base +
          "/api/personalized-plan/generate?mode="+mode,
          {
            method: "POST",
            credentials: "include",
            signal: controller.signal,
            headers: {
              "Content-Type": "application/json",
            },
            body: JSON.stringify({
              reference_revision: change ?? undefined,
              carb_ranges: pcos ? undefined : carbs,
              review_ranges: ranges ? {calories:ranges.calories,protein:ranges.protein,carbs:ranges.carbs,fats:ranges.fats}:null,
              pcos_limits: pcos ? ranges?.limits : undefined,
              pcos_energy_range: mode === "pcos_reference" ? energyRange : undefined,
              pcos_reference_confirmed: pcos && referenceConfirmed,
              age: Number(profile.age),
              sex: profile.sex,
              height_cm: Number(profile.heightCm),
              weight_kg: Number(profile.weightKg),
              activity_level: profile.activityLevel,
              goal: profile.fitnessGoal,
              diet_type: profile.dietPreference,
              condition: profile.healthCondition,
            }),
          }
        );

        if (response.status === 401) {
          signIn.current(
            "Your session expired. Please sign in again."
          );

          throw new Error("Sign in to continue.");
        }

        const data = await response.json();

              if (!response.ok) {

          const message =
            typeof data.detail === "string"
              ? data.detail
              : Array.isArray(data.detail)
                ? data.detail
                    .map(
                      (item: { msg?: string }) =>
                        item.msg || "Invalid input"
                    )
                    .join(", ")
                : "Unable to generate weekly timetable.";

          console.error(
            "Meal generation failed",
            response.status,
            message
          );

          throw new Error(
            `HTTP ${response.status} — ${message}`
          );
        }

        if (
          data.mode !== mode ||
          (mode === "pcos_reference" && energyRange &&
            energyRange.some((value, i) => data.plan?.energy_range_kcal?.[i] !== value)) ||
          (carbs && (!data.plan?.carb_ranges ||
            (carbs.daily_kcal && !data.plan.carb_ranges.daily_kcal) ||
            (carbs.daily_protein_g && !data.plan.carb_ranges.daily_protein_g))) ||
          data.plan?.days?.length !== 7 ||
          data.plan.days.some(
            (d: { meals: unknown[] }) =>
              d.meals.length !== 4
          )
        ) {
          throw new Error(
            "Incomplete timetable received."
          );
        }

        if (!controller.signal.aborted) {
          setMenu(data.plan as ReferenceMenu);
          if (change?.scope !== "meal") setSelectedDay(0);
        }

      } catch (e) {

        if (!controller.signal.aborted) {
          setError(
            e instanceof Error
              ? e.message + (change ? " Your previous timetable is unchanged." : "")
              : "Unable to generate timetable."
          );
        }

      } finally {

        if (!controller.signal.aborted) {
          setLoading(false);
        }

      }
    }

    if(pcos && !ranges && !(referenceConfirmed&&referenceRequested)){setLoading(false);return;}
    void load();
    return () => controller.abort();
  }, [profile, refreshKey, generation, carbs, ranges,pcos,mode,energyRange,referenceConfirmed,referenceRequested]);

  const day = menu?.days[selectedDay];

  const metrics = [
    ["calories", "Calories", "kcal"],
    ["protein", "Protein", "g"],
    ["carbs", "Available carbs", "g"],
    ["fats", "Fats", "g"],
    ["fibre", "Fibre", "g"],
    ["total_sugars_g", "Total sugar", "g"],
    ["added_sugars_g", "Added sugar", "g"],
    ["sodium_mg", "Sodium", "mg"],
    ["saturated_fat_g", "Saturated fat", "g"],
  ];

  return (
    <section className="weekly-view">

            {pcos && (
        <section
          className="status-card"
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "flex-start",
            gap: "16px",
            padding: "24px",
            marginBottom: "20px",
          }}
        >

          <h2 style={{ margin: 0 }}>
            PCOS Weekly Diet Plan
          </h2>

          <p style={{ margin: 0 }}>
            Your saved goal is {label(profile.fitnessGoal)}. Enter an individual daily
            energy range supplied by your clinician or dietitian for this reference week.
            Leave both fields blank to use the maintenance reference. No automatic
            deficit or surplus is applied.
          </p>

          <div>
            <strong>Daily energy range (kcal)</strong>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
              {["Minimum", "Maximum"].map((name, i) => (
                <label key={name}>{name}{" "}
                  <input type="number" min="1" step="1" max="100000"
                    style={{ width: 105 }} disabled={loading}
                    value={energyInputs[i]}
                    onChange={e => {
                      const next = [...energyInputs];
                      next[i] = e.target.value;
                      setEnergyInputs(next);
                      setError("");
                      if (!ranges) {
                        setMenu(null);
                        setReferenceRequested(false);
                      }
                    }} />
                </label>
              ))}
            </div>
            <p>For a complete set of custom daily ranges, use My Nutritional Ranges separately.</p>
            <strong>Dietary preference</strong>
            <p>{label(profile.dietPreference)}</p>
          </div>

          <p style={{ margin: 0 }}>
            By confirming, I declare that I am an adult,
            not pregnant or breastfeeding, and do not have
            another condition or eating disorder requiring
            individualized nutrition care.
          </p>

          <button
            type="button"
            className="secondary-button"
            disabled={loading}
            onClick={() => {

              const [lo, hi] = energyInputs.map(Number);
              const supplied = energyInputs.some(Boolean);
              if (supplied && (!Number.isInteger(lo) || !Number.isInteger(hi)
                || lo < 1 || hi < lo || hi > 100000)) {
                setError("Enter both energy bounds in whole kcal, with the minimum first.");
                return;
              }
              setEnergyRange(supplied ? [lo, hi] : null);

              setError("");
              setMenu(null);
              setRanges(null);
              setSelectedDay(0);

              setReferenceConfirmed(true);
              setReferenceRequested(true);

              setGeneration(
                previous => previous + 1
              );
            }}
            style={{
              padding: "14px 24px",
              borderRadius: "12px",
              fontWeight: 600,
              cursor: loading
                ? "wait"
                : "pointer",
            }}
          >

            {loading
              ? "Generating your diet plan..."
              : "Confirm and Generate Diet Plan"}

          </button>

          {loading && (
            <p role="status">
              Selecting meals and verifying
              nutritional constraints...
            </p>
          )}

          {error && (
            <div
              role="alert"
              style={{
                color: "#b91c1c",
                fontWeight: 600,
              }}
            >
              {error}
            </div>
          )}

          {menu && (
            <div
              role="status"
              style={{
                color: "#15803d",
                fontWeight: 600,
              }}
            >
              Your seven-day timetable is ready.
            </div>
          )}

        </section>
      )}
      {pcos ? (
        <p>Among eligible menus, the planner favours lower added sugar density,
          fibre-rich choices, pulses, oats and millets.</p>
      ) : (
        <CarbRangeForm active={carbs} busy={loading} apply={value => {
          setMenu(null);
          setCarbs(value);
          setGeneration(g => g + 1);
        }} />
      )}
      <RangeForm pcos={pcos} busy={loading} apply={r=>{setMenu(null);setReferenceRequested(false);setRanges(r);setGeneration(g=>g+1)}}/>
      <header className="weekly-header">

        <div>
          <h1>Weekly Meal Timetable</h1>
          <p>{ranges?"Draft for review · supplied daily ranges":pcos?(energyRange ? "Supplied energy range · scaled catalogue servings" : "Maintenance reference draft · scaled catalogue servings"):
            menu?.scaled_meals
              ? "Adjusted portions in " + menu.scaled_meals + " of 28 meals to meet your ranges"
              : "Meal ideas · catalogue reference servings"}</p>
          {menu?.energy_range_kcal && (
            <p>Applied range · {menu.energy_range_kcal.join("–")} kcal/day.
              Energy direction compares the weekly average with estimated expenditure.</p>
          )}
          {menu?.goal_review && (

          <section
            className="weekly-target-grid"
            style={{ marginTop: "18px" }}
          >

            <article className="weekly-target-card">
              <span>Fitness Goal</span>
              <strong>
                {label(menu.goal_review.goal)}
              </strong>
            </article>

            <article className="weekly-target-card">
              <span>Average Daily Calories</span>
              <strong>
                {number(
                  menu.goal_review.average_kcal,
                  1
                )} kcal
              </strong>
            </article>

            <article className="weekly-target-card">
              <span>Estimated Energy Balance</span>
              <strong>
                {menu.goal_review.difference_kcal > 0
                  ? "+"
                  : ""}
                {number(
                  menu.goal_review.difference_kcal,
                  1
                )} kcal/day
              </strong>
            </article>

            <article className="weekly-target-card">
              <span>Energy Direction</span>
              <strong>
                {menu.goal_review.direction_matches === null
                  ? "Not assessed"
                  : menu.goal_review.direction_matches
                    ? "Matches goal"
                    : "Review required"}
              </strong>
            </article>

          </section>

        )}
        {menu?.energy_context && (
  <p>
    Estimated resting energy:{" "}
    {number(
      menu.energy_context.resting_kcal_estimate
    )} kcal/day

    {" · "}

    Estimated energy expenditure:{" "}
    {number(
      menu.energy_context.expenditure_kcal_estimate
    )} kcal/day (not an intake target)
  </p>
)}

        </div>

        <button
          type="button"
          className="secondary-button"
          disabled={loading || (pcos && !ranges && !(referenceConfirmed&&referenceRequested))}
          onClick={() => menu ? requestReferenceChange("week") : setGeneration(g => g + 1)}
        >
          Regenerate Week
        </button>

      </header>

      {loading && (
        <div className="status-card" role="status">
          Generating your timetable…
        </div>
      )}

      {error && (
        <div className="error-card" role="alert">
          {error}
        </div>
      )}

      {menu && (
        <div className="day-selector">

          {menu.days.map((d, i) => (
            <button
              key={d.day}
              type="button"
              className={
                "day-button" +
                (selectedDay === i ? " selected" : "")
              }
              aria-pressed={selectedDay === i}
              onClick={() => setSelectedDay(i)}
            >
              {d.day}
            </button>
          ))}

        </div>
      )}
      {day && <PlanChat day={day} days={menu!.days}/>}
      {day?.selected_meal_totals && (

        <section>

          <h2>Selected Meals — Nutrition Summary</h2>

          <p>
            Estimated nutrient totals for the four displayed servings. Free sugar, trans fat and overall nutritional adequacy have not been verified.
          </p>

          <div className="weekly-target-grid">

            {metrics.map(([key, caption, unit]) => {

              const value =
                day.selected_meal_totals?.[key];

              return (

                <article
                  className="weekly-target-card"
                  key={key}
                >

                  <span>{caption}</span>

                  <strong>
                    {value == null
                      ? "—"
                      : `${number(value, 1)} ${unit}`}
                  </strong>

                </article>

              );

            })}

          </div>

        </section>

      )}
      {day && (
        <div className="weekly-meal-grid">

          {day.meals.map(meal => (
            <article
              className="weekly-meal-card"
              key={day.day + meal.meal + meal.food_id}
            >

              <span className="meal-tag">
                {label(meal.meal)}
              </span>

              <h3>{meal.food_item}</h3>

              <p>
                {label(meal.diet_type)} · Displayed serving{" "}
                {number(meal.reference_serving_g, meal.portion_scale && meal.portion_scale !== 1 ? 2 : 1)} g
                {meal.portion_scale != null && meal.portion_scale !== 1 && (
                  <strong> · {Math.round(100 * meal.portion_scale)}% of the catalogue serving</strong>
                )}
              </p>

              <div className="daily-total-grid">

                {metrics.map(([key, caption, unit]) => (
                  <div key={key}>

                    <span>{caption}</span>

                    <strong>
                      {meal.nutrition[key] == null
                        ? "Not available"
                        : number(meal.nutrition[key], 2)
                          + " " + unit}
                    </strong>

                    {key === "added_sugars_g" &&
                      meal.added_sugar_proxy_g != null && (
                        <small>
                          Reference-food estimate:{" "}
                          {number(meal.added_sugar_proxy_g, 2)} g
                        </small>
                      )}

                  </div>
                ))}

              </div>

              <button
                type="button"
                className="secondary-button"
                disabled={loading}
                aria-label={`Replace ${meal.food_item}`}
                onClick={() => requestReferenceChange("meal", meal.meal)}
              >
                Replace Food
              </button>

              <details>
                <summary>View recipe</summary>
                {meal.catalogue_serving_g!=null && meal.catalogue_serving_g!==meal.reference_serving_g && <p>Recipe quantities describe the original {meal.catalogue_serving_g} g catalogue serving. Displayed nutrition is scaled to the selected portion.</p>}
                <p>{meal.ingredients}</p>
                <p>{meal.preparation_method}</p>
              </details>

            </article>
          ))}

        </div>
      )}

    </section>
  );
}
export default function Dashboard({
  profile,
  user,
  onExit,
  onEditProfile,
  onNameUpdated,
  onSignInRequired,
}: DashboardProps) {

  const [assessment, setAssessment] =
    useState<NutritionAssessment | null>(null);

  const [personalized, setPersonalized] =
    useState<PersonalizedPlanResponse | null>(null);
    // ==========================================
// MEAL REGENERATION STATES
// ==========================================

const revision = useRef<AbortController | null>(null);

const [changing, setChanging] =
  useState(false);

const [feedback, setFeedback] =
  useState("");

const [revisionError, setRevisionError] =
  useState(false);

const [changingMeal, setChangingMeal] =
  useState<string | null>(null);

  const [assessmentLoading, setAssessmentLoading] =
    useState(true);

  const [planLoading, setPlanLoading] =
    useState(true);

  const [assessmentError, setAssessmentError] =
    useState<string | null>(null);

  const [planError, setPlanError] =
    useState<string | null>(null);

  const [activeTab, setActiveTab] =
    useState<DashboardTab>("overview");

  const [activeNav, setActiveNav] =
    useState<DashboardNav>("Dashboard");

  const [selectedDay, setSelectedDay] =
    useState(0);

  const [recipeMeal, setRecipeMeal] =
    useState<PlannedMeal | null>(null);

  const [retryCount, setRetryCount] =
    useState(0);

  const [foodCatalog, setFoodCatalog] =
    useState<FoodRecord[]>([]);

  const [catalogLoading, setCatalogLoading] =
    useState(true);

  const [catalogError, setCatalogError] =
    useState<string | null>(null);

  const [foodQuery, setFoodQuery] =
    useState("");

  const [quantity, setQuantity] =
    useState("100");

  const [calculatorError, setCalculatorError] =
    useState<string | null>(null);

  const [referenceCatalog, setReferenceCatalog] = useState<ReferenceFood[]>([]);
  const [calculatingFood, setCalculatingFood] = useState(false);
  const [calculatedFood, setCalculatedFood] = useState<ReferenceCalculation | null>(null);
  const calculationRequest = useRef(0);
  const referenceOptions = useMemo(() => {
    const normalize = (value: string) => value.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
    const canonicalNames = new Set(referenceCatalog.map((food) => normalize(food.food_item)));
    const aliasCounts = new Map<string, number>();
    for (const food of referenceCatalog) {
      for (const alias of food.aliases) {
        const key = normalize(alias);
        aliasCounts.set(key, (aliasCounts.get(key) ?? 0) + 1);
      }
    }
    return referenceCatalog.flatMap((food) => [
      { key: food.food_id, value: food.food_item, label: food.source.identifier },
      ...food.aliases.filter((alias) => aliasCounts.get(normalize(alias)) === 1 && !canonicalNames.has(normalize(alias)))
        .map((alias) => ({ key: food.food_id + ":" + alias, value: alias, label: food.food_item }))
    ]);
  }, [referenceCatalog]);


  // ==========================================
  // LOAD NUTRITION ASSESSMENT AND MEAL PLAN
  // ==========================================

  useEffect(() => {

    const controller = new AbortController();

    // Assessment must authorize a nonclinical estimate before the plan request.
    // Clear stale plans when a new profile is assessed.
    setAssessment(null);
    setPersonalized(null);
    setAssessmentError(null);
    setPlanError(null);
    setAssessmentLoading(true);
    setPlanLoading(true);

    async function loadNutrition() {
      let assessmentResult: NutritionAssessment;
      try {
        assessmentResult = await assessNutrition(profile, controller.signal);
        if (controller.signal.aborted) return;
        setAssessment(assessmentResult);
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setAssessmentError(error instanceof Error
            ? error.message : "Unable to calculate nutrition assessment.");
          setPlanLoading(false);
        }
        return;
      } finally {
        if (!controller.signal.aborted) setAssessmentLoading(false);
      }

      if (
        profile.healthCondition !== "healthy"
      ) {
        setPlanLoading(false);
        return;
      }

      try {
        const data = await generatePersonalizedPlan(profile, controller.signal);
        if (!controller.signal.aborted) {
          setPersonalized(data);
          setSelectedDay(0);
        }
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setPlanError(error instanceof Error
            ? error.message : "Unable to generate weekly meal plan.");
        }
      } finally {
        if (!controller.signal.aborted) setPlanLoading(false);
      }
    }

    void loadNutrition();

    setChanging(false);
setChangingMeal(null);
setFeedback("");
setRevisionError(false);

return () => {

  controller.abort();

  revision.current?.abort();

  revision.current = null;

};

  }, [profile, retryCount]);


  // ==========================================
  // LOAD FOOD CATALOG
  // ==========================================

  useEffect(() => {

    const controller = new AbortController();

    // Keep the approved catalogue independently available to RecipeDialog.
    getFoodCatalog(controller.signal)
      .then((foods) => { if (!controller.signal.aborted) setFoodCatalog(foods); })
      .catch(() => { if (!controller.signal.aborted) setFoodCatalog([]); });

    getReferenceFoods(controller.signal)
      .then((foods) => { if (!controller.signal.aborted) setReferenceCatalog(foods); })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setCatalogError(error instanceof Error ? error.message : "Unable to load nutrition references.");
        }
      })
      .finally(() => { if (!controller.signal.aborted) setCatalogLoading(false); });

    return () => controller.abort();

  }, []);


  // ==========================================
  // NUTRITION DATA
  // ==========================================

  const calculated = personalized?.assessment ?? (
    assessment?.calculationStatus === "estimated"
      ? {
          target_calories: assessment.dailyCalories,
          target_protein: assessment.proteinGrams,
        }
      : undefined
  );
// ==========================================
// FOOD REPLACEMENT AND MEAL REGENERATION
// ==========================================

async function changePlan(
  day?: number,
  meal?: string
) {

  if (!personalized?.history_id || revision.current) {
    return;
  }

  const scope = meal
    ? "meal"
    : day === undefined
    ? "week"
    : "day";

  // Confirm entire weekly regeneration

  if (scope === "week") {

    const confirmed = window.confirm(
      "Regenerate the entire weekly meal plan? " +
      "Your previous plan will remain available " +
      "in Meal History."
    );

    if (!confirmed) return;
  }

  const controller = new AbortController();

  revision.current = controller;

  setChanging(true);

  setChangingMeal(meal ?? null);

  setRevisionError(false);

  if (scope === "meal") {

    setFeedback(
      "Finding a suitable food alternative..."
    );

  } else if (scope === "day") {

    setFeedback(
      "Regenerating your daily meal plan..."
    );

  } else {

    setFeedback(
      "Generating a new weekly meal plan..."
    );

  }

  try {

    const updated = await revisePlan(
      personalized.history_id,
      {
        scope,
        day,
        meal,
      },
      controller.signal
    );

    if (!controller.signal.aborted) {

      setPersonalized(updated);

      setRecipeMeal(null);

      setRevisionError(false);

      if (scope === "meal") {

        setFeedback(
          "Food replaced successfully!"
        );

      } else if (scope === "day") {

        setFeedback(
          "Daily meal plan regenerated successfully!"
        );

      } else {

        setFeedback(
          "Weekly meal plan regenerated successfully!"
        );

      }

    }

  } catch (error) {

    if (!controller.signal.aborted) {

      setRevisionError(true);

      setFeedback(
        error instanceof Error
          ? error.message
          : "Unable to update your meal plan."
      );

    }

  } finally {

    if (revision.current === controller) {

      revision.current = null;

      setChanging(false);

      setChangingMeal(null);

    }

  }

}
  const days = personalized?.plan.days ?? [];

  const activeDay = days[selectedDay];

  const dailyTotals = activeDay?.totals;


  const metricCards = [
    {
      label: "Calories",
      value: dailyTotals?.calories,
      target: calculated?.target_calories,
      icon: Flame,
      decimals: 0,
    },
    {
      label: "Protein",
      value: dailyTotals?.protein,
      target: calculated?.target_protein,
      icon: Dumbbell,
      decimals: 0,
    },
    {
      label: "Carbs",
      value: dailyTotals?.carbs,
      target: assessment?.carbsGrams,
      icon: Wheat,
      decimals: 0,
    },
    {
      label: "Fats",
      value: dailyTotals?.fats,
      target: assessment?.fatsGrams,
      icon: Droplet,
      decimals: 0,
    },
  ];


  const planTargets = [
    ["Calories", calculated?.target_calories, "kcal"],
    ["Protein", calculated?.target_protein, "g"],
    ["Carbs", assessment?.carbsGrams, "g"],
    ["Fats", assessment?.fatsGrams, "g"],
    ["Fibre (plan)", dailyTotals?.fibre, "g"],
  ] as const;


  const profileDetails: Array<[string, string]> = [
    ["Age", `${profile.age} years`],
    ["Sex", label(profile.sex)],
    ["Height", `${profile.heightCm} cm`],
    ["Weight", `${profile.weightKg} kg`],
    ["Diet", label(profile.dietPreference)],
    ["Health", label(profile.healthCondition)],
    ["Goal", label(profile.fitnessGoal)],
    ["Activity", label(profile.activityLevel)],
  ];


  const chartData = days.map((day) => ({
    day: day.day.slice(0, 3),
    calories: Math.round(day.totals.calories),
  }));

  const maximumPlannedCalories = Math.max(
    1,
    ...chartData.map((day) => day.calories)
  );


  // ==========================================
  // SIDEBAR NAVIGATION
  // ==========================================

  function navigateTo(item: DashboardNav): void {

    setActiveNav(item);

    if (item === "Dashboard") {

      setActiveTab("overview");

      window.scrollTo({
        top: 0,
        behavior: "smooth",
      });

      return;
    }


    if (item === "Diet Plan") {

      setActiveTab("weekly");

      window.scrollTo({
        top: 0,
        behavior: "smooth",
      });

      return;
    }


    if (item === "Progress") {
      setActiveTab("progress");
      window.scrollTo(0, 0);
      return;
    }
    if (item === "Meal History") {

      setActiveTab("history");

      window.scrollTo({
        top: 0,
        behavior: "smooth",
      });

      return;
    }


    if (item === "Settings") {

      setActiveTab("settings");

      window.scrollTo({
        top: 0,
        behavior: "smooth",
      });

      return;
    }


    if (item === "Chatbot") {

      setActiveTab("chatbot");
      setActiveNav("Chatbot");

      window.scrollTo({
        top: 0,
        behavior: "smooth",
      });

      return;
    }


    setActiveTab("overview");

    const sectionIds: Record<
      Exclude<
        DashboardNav,
        | "Dashboard"
        | "Diet Plan"
        | "Meal History"
        | "Progress"
        | "Settings"
        | "Chatbot"
      >,
      string
    > = {
      "Nutrition Calculator": "nutrition-calculator",
    };

    window.requestAnimationFrame(() => {

      document
        .getElementById(sectionIds[item])
        ?.scrollIntoView({
          behavior: "smooth",
          block: "center",
        });

    });

  }


  function openWeeklyPlan(): void {

    setActiveNav("Diet Plan");
    setActiveTab("weekly");

    window.scrollTo({
      top: 0,
      behavior: "smooth",
    });

  }


  // ==========================================
  // RETRY FAILED REQUESTS
  // ==========================================

  function retry(): void {

    setAssessmentLoading(true);
    setPlanLoading(true);
    setAssessment(null);
    setPersonalized(null);
    setAssessmentError(null);
    setPlanError(null);

    setRetryCount((previous) => previous + 1);

  }


  // ==========================================
  // NUTRITION CALCULATOR
  // ==========================================

  function invalidateCalculation() {
    calculationRequest.current++;
    setCalculatedFood(null);
    setCalculatingFood(false);
    setCalculatorError(null);
  }

  async function calculateFood(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const request = ++calculationRequest.current;
    setCalculatorError(null);
    setCalculatedFood(null);
    setCalculatingFood(false);
    const grams = Number(quantity);
    if (!Number.isFinite(grams) || grams <= 0 || grams > 5000) {
      setCalculatorError("Enter a quantity between 0 and 5000 grams.");
      return;
    }
    const normalize = (value: string) => value.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
    const query = normalize(foodQuery);
    const exact = referenceCatalog.filter((food) => normalize(food.food_item) === query);
    const matches = exact.length ? exact : referenceCatalog.filter(
      (food) => food.aliases.some((alias) => normalize(alias) === query)
    );
    if (matches.length !== 1) {
      setCalculatorError(matches.length
        ? "Multiple preparations match. Select a specific food from the list: " + matches.map((food) => food.food_item).join("; ")
        : "Select a food or preparation from the reference list.");
      return;
    }
    setCalculatingFood(true);
    try {
      const result = await calculateReferenceFood(matches[0].food_id, grams);
      if (request === calculationRequest.current) setCalculatedFood(result);
    } catch (error: unknown) {
      if (request === calculationRequest.current) setCalculatorError(error instanceof Error ? error.message : "Nutrition calculation unavailable.");
    } finally {
      if (request === calculationRequest.current) setCalculatingFood(false);
    }
  }

  const calculatedNutrients = calculatedFood
    ? calculatorNutrients.map((nutrient) => ({ ...nutrient, value: calculatedFood.nutrients[nutrient.key] }))
    : [];


  // ==========================================
  // DASHBOARD INTERFACE
  // ==========================================

  return (

    <div className="nutrition-app">

      {/* SIDEBAR */}

      <aside className="dashboard-sidebar">

        <div className="brand-lockup">

          <span className="brand-mark">
            <Leaf size={22} />
          </span>

          <span>NutriAI</span>

        </div>


        <nav
          className="sidebar-nav"
          aria-label="Main navigation"
        >

          {navigation.map(
            ({ label: item, icon: Icon }) => (

              <button
                key={item}
                type="button"
                onClick={() => navigateTo(item)}
                className={`sidebar-link${
                  activeNav === item ? " active" : ""
                }`}
                aria-current={
                  activeNav === item
                    ? "page"
                    : undefined
                }
              >

                <Icon size={17} />

                <span>{item}</span>

              </button>

            )
          )}

        </nav>


        <div className="sidebar-spacer" />


        <button
          type="button"
          onClick={onExit}
          className="sidebar-link sidebar-logout"
        >

          <LogOut size={16} />

          <span>Logout</span>

        </button>

      </aside>


      {/* MAIN CONTENT */}

      <main className="dashboard-main">
{activeTab !== "chatbot" && <PlanChat day={activeDay} days={days}/>}
        <FoodPreferences onSaved={retry} busy={changing} />

        {activeTab === "chatbot" && (
          <section className="dashboard-panel" style={{ maxWidth: 760, margin: "0 auto" }}>
            <p className="eyebrow">POSHIKA ASSISTANT</p>
            <h1>Chat with POSHIKA</h1>
            <p>Ask about nutrition, recipes, or your meal timetable.</p>
            <PlanChat day={activeDay} days={days} inline />
          </section>
        )}




       {profile.healthCondition !== "healthy" &&
  profile.healthCondition !== "diabetes" &&
  activeTab === "weekly" && (
          <div className="status-card">
            <span>Plan status: Nutrition review required</span>

          </div>
        )}


        {profile.healthCondition === "healthy" &&
          assessment && assessment.calculationStatus !== "estimated" &&
          (activeTab === "overview" || activeTab === "weekly") && (
          <section className="nutrition-clinical-review" role="status">
            <h2>Nutrition review required</h2>
            <p>{assessment.notes.filter((note) => !note.includes("Development estimates")).join(" ") || "Automatic meal planning is unavailable for this profile. Please seek an individualized nutrition assessment."}</p>
          </section>
        )}


        {/* HISTORY STORAGE WARNING */}

        {personalized &&
          "history_failed" in personalized &&
          personalized.history_failed === true && (

            <div className="error-card" role="alert">

              <h2>Meal plan could not be saved</h2>

              <p>
                Your current meal plan is available,
                but it could not be added to your history.
              </p>

            </div>

          )}


        {/* DASHBOARD OVERVIEW */}

        {activeTab === "overview" && (

          <div className="dashboard-overview-grid">

            <section className="dashboard-panel welcome-panel">

              <header className="welcome-heading">

                <div>

                  <h1>
                    Welcome back, {user.full_name}! 👋
                  </h1>

                  <p>Eat smart. Live healthy.</p>

                </div>


                <button
                  type="button"
                  className="profile-avatar"
                  aria-label="Open profile settings"
                  onClick={() => navigateTo("Settings")}
                >

                  <Activity size={20} />

                </button>

              </header>


              {/* HERO BANNER */}

              <div className="hero-banner">

                <div className="hero-copy">

                  <p className="eyebrow">
                    Made for your goals
                  </p>

                  <h2>
                    Your Personalized Nutrition Dashboard
                  </h2>

                  <p>
                    Track your plan, explore your meals
                    and make informed choices every day.
                  </p>

                  <button
                    type="button"
                    className="primary-button"
                    onClick={openWeeklyPlan}
                  >

                    View Diet Plan

                    <ArrowRight size={15} />

                  </button>

                </div>


                <div
                  className="bowl-art"
                  aria-hidden="true"
                >
                  🥗
                </div>

              </div>


              {/* NUTRITION METRIC CARDS */}

              <div
                className="metric-grid"
                aria-label="Estimated nutrition for selected day"
              >

                {metricCards.map((metric) => {

                  const Icon = metric.icon;

                  return (

                    <article
                      className="metric-card"
                      key={metric.label}
                    >

                      <div className="metric-icon">

                        <Icon size={18} />

                      </div>

                      <strong>

                        {number(
                          metric.value,
                          metric.decimals
                        )}

                      </strong>

                      <span>{metric.label}</span>

                      <small>

                        {metric.target === undefined ||
                         metric.target === null
                          ? "plan"
                          : `of ${number(
                              metric.target,
                              metric.decimals
                            )} target`}

                      </small>

                    </article>

                  );

                })}

              </div>

            </section>


            {/* NUTRITION CALCULATOR */}

            <section
              className="dashboard-panel calculator-panel"
              id="nutrition-calculator"
            >

              <div className="panel-heading">

                <span className="panel-heading-icon">

                  <Calculator size={23} />

                </span>

                <h2>Nutritional Calculator</h2>

              </div>


              <form
                className="calculator-fields"
                onSubmit={calculateFood}
              >

                <input
                  className="dashboard-input"
                  aria-label="Food item"
                  list="nutriai-food-options"
                  placeholder="Search food or preparation (e.g. raw oats)"
                  value={foodQuery}
                  onChange={(event) => {

                    setFoodQuery(event.target.value);
                    invalidateCalculation();

                  }}
                  required
                />


                <datalist id="nutriai-food-options">

                  {referenceOptions.map((option) => (
                    <option key={option.key} value={option.value} label={option.label} />
                  ))}

                </datalist>


                <input
                  className="dashboard-input"
                  aria-label="Quantity in grams"
                  type="number"
                  min="1"
                  max="5000"
                  step="1"
                  value={quantity}
                  onChange={(event) => { setQuantity(event.target.value); invalidateCalculation(); }}
                  required
                />


                <select
                  className="dashboard-select"
                  aria-label="Quantity unit"
                  value="g"
                  disabled
                >

                  <option value="g">
                    grams (g)
                  </option>

                </select>


                <button
                  type="submit"
                  className="primary-button"
                  disabled={
                    catalogLoading || calculatingFood ||
                    referenceCatalog.length === 0
                  }
                >

                  {calculatingFood ? "Calculating…" : "Calculate"}

                </button>

              </form>


              {catalogLoading && (

                <div
                  className="food-result-empty"
                  role="status"
                >

                  <RefreshCw
                    className="animate-spin"
                    size={17}
                  />

                  &nbsp; Loading foods from your dataset…

                </div>

              )}


              {catalogError && (

                <div
                  className="error-card"
                  role="alert"
                >

                  <h2>Food catalog unavailable</h2>

                  <p>{catalogError}</p>

                </div>

              )}


              {calculatorError && (

                <p
                  className="form-error"
                  role="alert"
                >

                  {calculatorError}

                </p>

              )}


              {calculatedFood ? (

                <div
                  className="food-result"
                  aria-live="polite"
                >

                  <div className="food-result-top">

                    <span
                      className="food-result-icon"
                      aria-hidden="true"
                    >
                      🍛
                    </span>

                    <div>

                      <h3>
                        {calculatedFood.food.food_item}
                      </h3>

                      <p>
                        {number(calculatedFood.grams)} g edible portion
                      </p>
                      <p>{calculatedFood.food.source.organization} · {calculatedFood.food.source.identifier}</p>
                      <p>{calculatedFood.food.source.basis} · {calculatedFood.food.source.evidence_type.replaceAll("_", " ")}</p>
                      <p>{calculatedFood.food.source.carb_basis}</p>
                      {calculatedFood.food.source.url && (
                        <a href={calculatedFood.food.source.url} target="_blank" rel="noreferrer">View food reference</a>
                      )}

                    </div>

                  </div>


                  <div className="nutrient-row">

                    {calculatedNutrients.map(
                      (nutrient) => {

                        const Icon = nutrient.icon;

                        return (

                          <div
                            className="nutrient-item"
                            key={nutrient.label}
                          >

                            <Icon size={16} />

                            <strong>

                              {nutrient.value === null ? "Not reported" : `${nutrient.value.toLocaleString("en-IN", { maximumFractionDigits: 3 })} ${nutrient.unit}`}

                            </strong>

                            <span>
                              {nutrient.label}
                            </span>

                          </div>

                        );

                      }
                    )}

                  </div>

                </div>

              ) : (

                !catalogLoading &&
                !catalogError && (

                  <div className="food-result-empty">

                    Nutrition results will appear here after
                    you choose a food and calculate its serving.

                  </div>

                )

              )}

            </section>


            {/* PERSONALIZED DIET PLAN */}

            <section className="dashboard-panel meal-panel">

              <div className="panel-heading">

                <span className="panel-heading-icon">

                  <Utensils size={22} />

                </span>

                <h2>Your Personalized Diet Plan</h2>

              </div>


              <p className="panel-subtitle">

                Based on your profile, goals and
                estimated nutrition needs.

              </p>


              <div className="meal-targets">

                {planTargets.map(
                  ([title, value, unit]) => (

                    <div
                      className="meal-target"
                      key={title}
                    >

                      <span>{title}</span>

                      <strong>

                        {number(value)} {unit}

                      </strong>

                    </div>

                  )
                )}

              </div>


              <div className="suggested-heading">

                <h3>

                  Suggested Meals

                  {activeDay
                    ? ` · ${activeDay.day}`
                    : ""}

                </h3>


                <button
                  type="button"
                  className="text-button"
                  onClick={openWeeklyPlan}
                >

                  View Full Plan

                  <ArrowRight size={13} />

                </button>

              </div>


              {planLoading && (

                <div
                  className="status-card"
                  role="status"
                >

                  <RefreshCw
                    className="animate-spin"
                    size={16}
                  />

                  Generating your CSV-based meal timetable…

                </div>

              )}

            {!personalized &&
              assessment?.calculationStatus === "estimated" && (

                <div className="weekly-target-grid">

                  <article className="weekly-target-card">
                    <span>Daily calorie target</span>
                    <strong>
                      {number(assessment.dailyCalories)} kcal
                    </strong>
                  </article>

                  <article className="weekly-target-card">
                    <span>Daily protein target</span>
                    <strong>
                      {number(assessment.proteinGrams)} g
                    </strong>
                  </article>

                  <article className="weekly-target-card">
                    <span>Daily carbohydrate target</span>
                    <strong>
                      {number(assessment.carbsGrams)} g
                    </strong>
                  </article>

                  <article className="weekly-target-card">
                    <span>Daily fat target</span>
                    <strong>
                      {number(assessment.fatsGrams)} g
                    </strong>
                  </article>

                </div>

            )}
              {planError && (

                <div
                  className="error-card"
                  role="alert"
                >

                  <h2>
                    Unable to generate your meal plan
                  </h2>

                  <p>{planError}</p>

                  <button
                    type="button"
                    className="secondary-button"
                    onClick={retry}
                    style={{ marginTop: 10 }}
                  >
                    Try again
                  </button>

                </div>

              )}


              {!planLoading &&
                !planError &&
                activeDay && (

                  <div className="suggested-meals">

                    {activeDay.meals
                      .filter(
                        (meal) => meal.meal !== "snacks"
                      )
                      .slice(0, 3)
                      .map((meal) => (

                        <article
                          className="suggested-meal"
                          key={`${meal.meal}-${meal.food_id}`}
                        >

                          <span
                            className="suggested-meal-art"
                            aria-hidden="true"
                          >

                            {getMealArt(meal.meal)}

                          </span>


                          <div className="suggested-meal-copy">

                            <span>
                              {label(meal.meal)}
                            </span>

                            <strong>
                              {meal.food_item}
                            </strong>

                          </div>

                        </article>

                      ))}

                  </div>

                )}

            </section>


            {/* WEEKLY PROGRESS CHART */}

            <div className="lower-panels">

              <section
                className="dashboard-panel progress-panel"
                id="nutrition-progress"
              >

                <div className="compact-heading">

                  <span className="panel-heading-icon">

                    <ChartNoAxesCombined size={17} />

                  </span>

                  <h2>Weekly Plan Overview</h2>

                </div>


                <p className="panel-subtitle">

                  Estimated calories across your
                  seven planned days.

                </p>


                {chartData.length > 0 ? (

                  <div className="chart-wrap">

                    <div
                      className="chart-y-axis"
                      aria-hidden="true"
                    >

                      <span>
                        {number(maximumPlannedCalories)}
                      </span>

                      <span>
                        {number(maximumPlannedCalories / 2)}
                      </span>

                      <span>0</span>

                    </div>


                    <div
                      className="chart-bars"
                      role="img"
                      aria-label="Estimated planned calories for each weekday"
                    >

                      {chartData.map((day) => (

                        <div
                          className="chart-bar-slot"
                          key={day.day}
                        >

                          <div className="chart-bar-track">

                            <div
                              className="chart-bar-fill"
                              title={`${day.day}: ${number(
                                day.calories
                              )} kcal planned`}
                              style={{
                                height: `${Math.max(
                                  8,
                                  (
                                    day.calories /
                                    maximumPlannedCalories
                                  ) * 100
                                )}%`,
                              }}
                            />

                          </div>

                          <span>{day.day}</span>

                        </div>

                      ))}

                    </div>

                  </div>

                ) : (

                  <div className="chart-empty">

                    Weekly plan estimates will appear here.

                  </div>

                )}

              </section>

            </div>

          </div>

        )}


        {/* WEEKLY MEAL TIMETABLE */}


        {activeTab === "weekly" &&
  (profile.healthCondition === "diabetes" || profile.healthCondition === "pcos") && (
    <ReferenceMenuView key={profile.healthCondition}
      profile={profile}
      refreshKey={retryCount}
      onSignInRequired={onSignInRequired}
    />
)}

{activeTab === "weekly" &&
  profile.healthCondition !== "healthy" &&
  profile.healthCondition !== "diabetes" && (
    <RecordedTimetable
      key={profile.healthCondition}
      condition={profile.healthCondition}
      onSignInRequired={onSignInRequired}
    />
)}

        {activeTab === "weekly" && profile.healthCondition === "healthy" && (

          <section className="weekly-view">

            <header className="weekly-header">

              <div>

                <p className="eyebrow">
                  YOUR SEVEN-DAY TIMETABLE
                </p>

                <h1>Your Personalized Diet Plan</h1>

                <p>
                  Your seven-day timetable,
                  personalized to your profile.
                </p>

              </div>


              <button
                type="button"
                className="secondary-button"
                onClick={() => navigateTo("Dashboard")}
              >

                <Home size={15} />

                Dashboard

              </button>

            </header>


            {planLoading && (

              <div
                className="status-card"
                role="status"
              >

                <RefreshCw
                  className="animate-spin"
                  size={16}
                />

                Generating your seven-day meal plan…

              </div>

            )}


            {planError && (

              <div
                className="error-card"
                role="alert"
              >

                <h2>
                  Unable to generate your meal plan
                </h2>

                <p>{planError}</p>

                <button
                  type="button"
                  className="secondary-button"
                  onClick={retry}
                  style={{ marginTop: 10 }}
                >

                  Try again

                </button>

              </div>

            )}


            {assessmentError && (

              <div
                className="error-card"
                role="alert"
              >

                <h2>
                  Nutrition assessment unavailable
                </h2>

                <p>{assessmentError}</p>

              </div>

            )}


            {personalized && (

              <>

                {/* WEEKLY NUTRITION TARGETS */}

                <div className="weekly-target-grid">

                  <article className="weekly-target-card">

                    <span>Daily calorie target</span>

                    <strong>

                      {number(
                        calculated?.target_calories
                      )} kcal

                    </strong>

                  </article>


                  <article className="weekly-target-card">

                    <span>Daily protein target</span>

                    <strong>

                      {number(
                        calculated?.target_protein
                      )} g

                    </strong>

                  </article>


                  <article className="weekly-target-card">

                    <span>Weekly meals</span>

                    <strong>

                      {personalized.plan.summary.total_meals}

                    </strong>

                  </article>

                </div>


                {/* DAY SELECTION */}

                <div
                  className="day-selector"
                  role="group"
                  aria-label="Select day for meal timetable"
                >

                  {days.map((day, index) => (

                    <button
                      key={day.day}
                      type="button"
                      disabled={changing}
                      onClick={() => setSelectedDay(index)}
                      className={`day-button${
                        selectedDay === index
                          ? " selected"
                          : ""
                      }`}
                      aria-pressed={selectedDay === index}
                    >

                      {day.day}

                    </button>

                  ))}

                </div>


                {activeDay && (

                  <>

                    <h2 className="weekly-header">

                      <span>
                        {activeDay.day}’s Meals
                      </span>

                    </h2>

{/* MEAL REGENERATION CONTROLS */}

{personalized?.history_id && (

  <div className="plan-changes">

    <button
      type="button"
      className="regenerate-day-btn"
      disabled={changing}
      onClick={() => changePlan(selectedDay)}
    >
      {changing && !changingMeal
        ? "Generating..."
        : `Regenerate ${activeDay.day}`}
    </button>

    <button
      type="button"
      className="regenerate-week-btn"
      disabled={changing}
      onClick={() => changePlan()}
    >
      Regenerate Week
    </button>

    <small
      role="status"
      className={
        revisionError
          ? "revision-error"
          : "revision-success"
      }
    >
      {feedback ||
        "Previous plans will remain in Meal History."}
    </small>

  </div>

)}
                    {/* INDIVIDUAL MEALS */}

                    <div className="weekly-meal-grid">

                      {activeDay.meals.map((meal) => (

                        <article
                          className="weekly-meal-card"
                          key={`${activeDay.day}-${meal.meal}-${meal.food_id}`}
                        >

                          <div className="weekly-meal-card-header">

                            <span className="meal-tag">

                              {label(meal.meal)}

                            </span>


                            <button
                              type="button"
                              className="meal-recipe-button"
                              aria-label={`View recipe for ${meal.food_item}`}
                              title="View recipe"
                              onClick={() =>
                                setRecipeMeal(meal)
                              }
                            >

                              <Info size={19} />

                            </button>

                          </div>


                          <h3>{meal.food_item}</h3>
                          {/* REPLACE INDIVIDUAL FOOD */}

{personalized?.history_id && (

  <button
    type="button"
    className="replace-dish"
    disabled={changing}
    aria-label={`Replace ${meal.food_item}`}
    onClick={() =>
      changePlan(selectedDay, meal.meal)
    }
  >

    {changing && changingMeal === meal.meal
      ? "Replacing..."
      : "Replace Food"}

  </button>

)}


                          <p>

                            {label(meal.diet_type)} ·{" "}

                            {number(meal.portion_g)} g serving
                            {meal.portion_note && <><br />{meal.portion_note}</>}

                          </p>


                          <div
                            className="daily-total-grid"
                            style={{ marginTop: 12 }}
                          >

                            <div>

                              <span>Calories</span>

                              <strong>

                                {number(
                                  meal.nutrition.calories
                                )} kcal

                              </strong>

                            </div>


                            <div>

                              <span>Protein</span>

                              <strong>

                                {number(
                                  meal.nutrition.protein,
                                  1
                                )} g

                              </strong>

                            </div>


                            <div>

                              <span>Carbs</span>

                              <strong>

                                {number(
                                  meal.nutrition.carbs,
                                  1
                                )} g

                              </strong>

                            </div>


                            <div>

                              <span>Fats</span>

                              <strong>

                                {number(
                                  meal.nutrition.fats,
                                  1
                                )} g

                              </strong>

                            </div>


                            <div>

                              <span>Fibre</span>

                              <strong>

                                {number(
                                  meal.nutrition.fibre,
                                  1
                                )} g

                              </strong>

                            </div>

                          </div>


                          {/* HEALTH WARNINGS */}

                          {meal.health_warnings.length > 0 && (

                            <div className="health-warning-list">

                              {Array.from(
                                new Set(
                                  meal.health_warnings.map(
                                    (warning) =>
                                      warning.reason ||
                                      warning.action
                                  )
                                )
                              ).map((warning) => (

                                <p
                                  className="health-warning"
                                  key={warning}
                                >

                                  {warning}

                                </p>

                              ))}

                            </div>

                          )}

                        </article>

                      ))}

                    </div>


                    <NutritionAuditPanel
                      audit={personalized.plan.nutrition_audit}
                      day={activeDay.day}
                    />

                    {/* DAILY NUTRITION TOTALS */}

                    <section className="daily-totals">

                      <h2>

                        {activeDay.day} · Estimated daily nutrition

                      </h2>


                      <div className="daily-total-grid">

                        <div>

                          <span>Calories</span>

                          <strong>

                            {number(
                              activeDay.totals.calories
                            )} kcal

                          </strong>

                        </div>


                        <div>

                          <span>Protein</span>

                          <strong>

                            {number(
                              activeDay.totals.protein,
                              1
                            )} g

                          </strong>

                        </div>


                        <div>

                          <span>Carbs</span>

                          <strong>

                            {number(
                              activeDay.totals.carbs,
                              1
                            )} g

                          </strong>

                        </div>


                        <div>

                          <span>Fats</span>

                          <strong>

                            {number(
                              activeDay.totals.fats,
                              1
                            )} g

                          </strong>

                        </div>


                        <div>

                          <span>Fibre</span>

                          <strong>

                            {number(
                              activeDay.totals.fibre,
                              1
                            )} g

                          </strong>

                        </div>

                      </div>

                    </section>

                  </>

                )}

              </>

            )}

          </section>

        )}


        {/* ======================================
            MEAL PLAN HISTORY
        ====================================== */}

        {activeTab === "progress" && <Progress />}

        {activeTab === "history" && (

          <MealHistory
            onViewRecipe={setRecipeMeal}
          />

        )}


        {/* PROFILE AND ACCOUNT SETTINGS */}

        {activeTab === "settings" && (

          <section className="settings-view">

            <header className="settings-header">

              <div>

                <h1>Profile Settings</h1>

                <p>
                  Manage your account and nutrition profile.
                </p>

              </div>


              <button
                type="button"
                className="secondary-button"
                onClick={() => navigateTo("Dashboard")}
              >

                <Home size={15} />

                Dashboard

              </button>

            </header>


            <section className="settings-card">

              <h2>Nutrition Profile</h2>


              <div className="settings-list">

                {profileDetails.map(([name, value]) => (

                  <div
                    className="settings-item"
                    key={name}
                  >

                    <span>{name}</span>

                    <strong>{value}</strong>

                  </div>

                ))}

              </div>


              <button
                type="button"
                onClick={onEditProfile}
                className="secondary-button"
                style={{ marginTop: 16 }}
              >

                <Settings size={15} />

                Edit Profile

              </button>

            </section>


            <AccountSettings
              user={user}
              onNameUpdated={onNameUpdated}
              onSignInRequired={onSignInRequired}
            />


            <button
              type="button"
              onClick={onExit}
              className="secondary-button"
            >

              <LogOut size={15} />

              Logout

            </button>

          </section>

        )}


        {/* LOADING STATUS */}

        {(assessmentLoading || planLoading) &&
          activeTab !== "overview" &&
          activeTab !== "history" && (

            <div
              className="status-card"
              role="status"
            >

              <RefreshCw
                className="animate-spin"
                size={16}
              />

              Loading your personalized nutrition data…

            </div>

          )}


        {/* ASSESSMENT ERROR */}

        {activeTab === "overview" &&
          assessmentError && (

            <div
              className="error-card"
              role="alert"
              style={{ marginTop: 14 }}
            >

              <h2>
                Nutrition assessment unavailable
              </h2>

              <p>{assessmentError}</p>

              <button
                type="button"
                className="secondary-button"
                onClick={retry}
                style={{ marginTop: 10 }}
              >

                Try again

              </button>

            </div>

          )}


        {/* FOOTER */}

        <p className="dashboard-footer">

          General nutrition information only —
          not medical advice.

        </p>

      </main>


      {/* RECIPE INFORMATION DIALOG */}

      {recipeMeal && (

        <RecipeDialog
          meal={recipeMeal}
          catalogFood={foodCatalog.find(
            (food) =>
              food.food_id === recipeMeal.food_id
          )}
          catalogLoading={catalogLoading}
          onClose={() => setRecipeMeal(null)}
        />

      )}

    </div>

  );

}


import type { UserProfile } from "../types/profile";

export interface MealNutrition {
  calories: number;
  protein: number;
  carbs: number;
  fats: number;
  fibre: number;
}

export interface PlannedMeal {
  meal: string;
  food_id: string;
  food_item: string;
  diet_type: string;
  portion_g: number;
  staple_code?: string;
  portion_note?: string;
  ingredients: string;
  preparation_method?: string;
  nutrition: MealNutrition;
  health_warnings: Array<{
    action: string;
    reason: string;
    rule_id: string;
  }>;
}

export interface NutrientEstimate {
  estimated_total: number | null;
  known_subtotal: number | null;
  complete: boolean;
  missing_food_ids: string[];
}

export interface PopulationReferenceCheck {
  rule_id: string;
  metric: string;
  status: string;
  observed: number | null;
  threshold: number;
  unit: string;
  missing_food_ids: string[];
  source_url: string;
  limitations: string;
}

export interface PlanNutritionAudit {
  audit_version: number;
  clinical_compliance: string;
  constraint_compliance: string;
  days: Array<{
    day: string;
    estimated_nutrients: Record<string, NutrientEstimate>;
    population_reference_review?: {
      advisory_only: boolean;
      checks: PopulationReferenceCheck[];
    };
  }>;
}

export interface PersonalizedPlanResponse {
  history_id?: number;
  clinical_status?: string;
  success: boolean;
  message: string;

  assessment: {
    bmr: number;
    tdee: number;
    activity_level: string;
    activity_factor: number;
    goal: string;
    goal_adjustment_percent: number;
    target_calories: number;
    target_protein: number;
  };

  plan: {
    diet_type: string;
    condition: string;
    days: Array<{
      day: string;
      meals: PlannedMeal[];
      totals: MealNutrition;
    }>;

    summary: {
      total_meals: number;
      vegetarian_meals: number;
      nonvegetarian_meals: number;
      maximum_food_repetitions: number;
    };

    disclaimer?: string;
    nutrition_audit?: PlanNutritionAudit;
  };

  notices: string[];
}

const API_URL = import.meta.env.DEV
  ? ""
  : (import.meta.env.VITE_API_BASE_URL || "")
      .replace(/\/$/, "");

export async function generatePersonalizedPlan(
  profile: UserProfile,
  signal?: AbortSignal
): Promise<PersonalizedPlanResponse> {

  // Use values entered by the user during onboarding.
  const payload = {
    age: Number(profile.age),
    sex: profile.sex,
    height_cm: Number(profile.heightCm),
    weight_kg: Number(profile.weightKg),
    activity_level: profile.activityLevel,
    goal: profile.fitnessGoal,
    diet_type: profile.dietPreference,
    condition: profile.healthCondition,
  };

  const response = await fetch(
    `${API_URL}/api/personalized-plan/generate?resume=true`,
    {
      method: "POST",
      credentials: "include",
      signal,
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    }
  );

  if (!response.ok) {
    const error = await response.json().catch(() => null);

    throw new Error(
      typeof error?.detail === "string"
        ? error.detail
        : `Unable to generate meal plan (HTTP ${response.status})`
    );
  }

  const data: PersonalizedPlanResponse =
    await response.json();

  if (!data.success || !Array.isArray(data.plan?.days)) {
    throw new Error("Invalid meal plan response from backend.");
  }

  return data;
}


// ==========================================
// MEAL REGENERATION REQUEST
// ==========================================

export interface MealRevisionRequest {
  scope: "meal" | "day" | "week";
  day?: number;
  meal?: string;
}


// ==========================================
// REPLACE FOOD / REGENERATE MEAL PLAN
// ==========================================

export async function revisePlan(
  id: number,
  change: MealRevisionRequest,
  signal?: AbortSignal
): Promise<PersonalizedPlanResponse> {

  const response = await fetch(
    `${API_URL}/api/meal-history/${id}/revise`,
    {
      method: "POST",

      credentials: "include",

      signal,

      headers: {
        "Content-Type": "application/json",
      },

      body: JSON.stringify(change),
    }
  );

  const data = await response
    .json()
    .catch(() => null);

  if (!response.ok) {

    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Unable to regenerate meal plan."
    );

  }

  if (
    !data?.success ||
    !data?.history_id ||
    !Array.isArray(data?.plan?.days) ||
    data.plan.days.length !== 7
  ) {

    throw new Error(
      "Invalid meal plan response from backend."
    );

  }

  return data;
}
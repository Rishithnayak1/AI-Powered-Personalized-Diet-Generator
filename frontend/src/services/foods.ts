export interface FoodRecord {
  food_id: string;
  food_item: string;
  food_category: string;
  diet_type: "veg" | "nonveg";
  ingredients: string;
  preparation_method: string;
  calories_per_100g: number;
  protein_per_100g: number;
  carbs_per_100g: number;
  fats_per_100g: number;
  fibre_per_100g: number;
}

interface FoodCatalogResponse {
  success: boolean;
  foods: FoodRecord[];
}

const API_URL = (
  import.meta.env.VITE_API_BASE_URL ||
  "http://127.0.0.1:8000"
).replace(/\/$/, "");

export async function getFoodCatalog(
  signal?: AbortSignal
): Promise<FoodRecord[]> {
  const response = await fetch(`${API_URL}/api/foods`, { signal });

  if (!response.ok) {
    throw new Error(`Unable to load food catalog (HTTP ${response.status})`);
  }

  const data: FoodCatalogResponse = await response.json();

  if (!data.success || !Array.isArray(data.foods)) {
    throw new Error("Invalid food catalog response from backend.");
  }

  return data.foods;
}

// Reference lookups are separate from /api/foods, which remains the meal pool.
export type ReferenceNutrient =
  | "calories" | "protein" | "carbs" | "fats" | "fibre"
  | "sodium_mg" | "total_sugars_g" | "saturated_fat_g";

export interface ReferenceFood {
  food_id: string;
  food_item: string;
  aliases: string[];
  category: string;
  scope: "approved_recipe" | "reference_only";
  nutrients_per_100g: Record<ReferenceNutrient, number | null>;
  source: {
    organization: string;
    identifier: string;
    url: string | null;
    preparation_state: string;
    basis: string;
    carb_basis: string;
    evidence_type: string;
  };
}
export interface ReferenceCalculation {
  food: ReferenceFood;
  grams: number;
  nutrients: Record<ReferenceNutrient, number | null>;
}

export async function getReferenceFoods(signal?: AbortSignal): Promise<ReferenceFood[]> {
  const response = await fetch(`${API_URL}/api/nutrition/lookup-foods`, { signal });
  if (!response.ok) throw new Error(`Unable to load nutrition references (HTTP ${response.status})`);
  const data = await response.json();
  if (!data.success || !Array.isArray(data.foods)) throw new Error("Invalid food reference catalogue");
  return data.foods;
}

export async function calculateReferenceFood(foodId: string, grams: number): Promise<ReferenceCalculation> {
  const response = await fetch(`${API_URL}/api/nutrition/lookup-calculate`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ food_id: foodId, grams }),
  });
  if (!response.ok) throw new Error(`Unable to calculate nutrients (HTTP ${response.status})`);
  const data = await response.json();
  if (!data.success || !data.food || !data.nutrients) throw new Error("Invalid nutrient calculation");
  return data;
}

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

import type {
  PersonalizedPlanResponse
} from "./personalizedPlan";

const API_URL = import.meta.env.DEV
  ? ""
  : (import.meta.env.VITE_API_BASE_URL || "")
      .replace(/\/$/, "");

export interface MealHistoryEntry {
  id: number;
  created: string;
}

// Retrieve all saved plan dates.

export async function getMealHistory():
  Promise<MealHistoryEntry[]> {

  const response = await fetch(
    `${API_URL}/api/meal-history`,
    {
      method: "GET",
      credentials: "include",
      cache: "no-store",
    }
  );

  if (!response.ok) {
    throw new Error(
      "Unable to load meal plan history."
    );
  }

  return response.json();
}

// Retrieve a complete saved meal plan.

export async function getSavedMealPlan(
  planId: number
): Promise<PersonalizedPlanResponse> {

  const response = await fetch(
    `${API_URL}/api/meal-history/${planId}`,
    {
      method: "GET",
      credentials: "include",
      cache: "no-store",
    }
  );

  if (!response.ok) {
    throw new Error(
      "Unable to retrieve the saved meal plan."
    );
  }

  return response.json();
}

// Delete a selected meal plan.

export async function deleteMealPlan(
  planId: number
): Promise<void> {

  const response = await fetch(
    `${API_URL}/api/meal-history/${planId}/delete`,
    {
      method: "POST",
      credentials: "include",
    }
  );

  if (!response.ok) {
    throw new Error(
      "Unable to delete the meal plan."
    );
  }
}
import { useEffect, useState } from "react";

import {
  History,
  CalendarDays,
  Trash2,
  ArrowLeft,
  Eye,
  Info,
  RefreshCw,
  Utensils,
} from "lucide-react";

import {
  getMealHistory,
  getSavedMealPlan,
  deleteMealPlan,
  type MealHistoryEntry,
} from "../services/mealHistory";

import type {
  PersonalizedPlanResponse,
  PlannedMeal,
} from "../services/personalizedPlan";

import "./MealHistory.css";
import NutritionAuditPanel from "./NutritionAuditPanel";


interface MealHistoryProps {
  onViewRecipe: (meal: PlannedMeal) => void;
}


export default function MealHistory({
  onViewRecipe,
}: MealHistoryProps) {

  const [history, setHistory] =
    useState<MealHistoryEntry[]>([]);

  const [selectedPlan, setSelectedPlan] =
    useState<PersonalizedPlanResponse | null>(null);

  const [selectedEntry, setSelectedEntry] =
    useState<MealHistoryEntry | null>(null);

  const [selectedDay, setSelectedDay] =
    useState(0);

  const [loading, setLoading] =
    useState(true);

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");


  // Load saved meal plans.

  async function loadHistory() {

    try {

      setLoading(true);
      setError("");

      const data = await getMealHistory();

      setHistory(data);

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Unable to load meal history."
      );

    } finally {

      setLoading(false);

    }

  }


  useEffect(() => {
    void loadHistory();
  }, []);


  // Format saved date.

  function formatDate(value: string) {

    return new Date(value).toLocaleDateString(
      "en-IN",
      {
        day: "numeric",
        month: "long",
        year: "numeric",
        timeZone: "Asia/Kolkata",
      }
    );

  }


  // Format saved time.

  function formatTime(value: string) {

    return new Date(value).toLocaleTimeString(
      "en-IN",
      {
        hour: "2-digit",
        minute: "2-digit",
        hour12: true,
        timeZone: "Asia/Kolkata",
      }
    );

  }


  // Open a saved weekly plan.

  async function openPlan(
    entry: MealHistoryEntry
  ) {

    try {

      setBusy(true);
      setError("");

      const data = await getSavedMealPlan(
        entry.id
      );

      setSelectedPlan(data);
      setSelectedEntry(entry);
      setSelectedDay(0);

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Unable to open meal plan."
      );

    } finally {

      setBusy(false);

    }

  }


  // Delete a saved meal plan.

  async function removePlan(
    entry: MealHistoryEntry
  ) {

    const confirmed = window.confirm(
      "Are you sure you want to delete this saved meal plan? This action cannot be undone."
    );

    if (!confirmed) return;

    try {

      setBusy(true);
      setError("");

      await deleteMealPlan(entry.id);

      setHistory((previous) =>
        previous.filter(
          (item) => item.id !== entry.id
        )
      );

      if (selectedEntry?.id === entry.id) {

        setSelectedPlan(null);
        setSelectedEntry(null);

      }

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Unable to delete meal plan."
      );

    } finally {

      setBusy(false);

    }

  }


  // Return to history list.

  function closePlan() {

    setSelectedPlan(null);
    setSelectedEntry(null);
    setSelectedDay(0);
    setError("");

  }


  const activeDay =
    selectedPlan?.plan.days[selectedDay];


  return (

    <section className="meal-history-page">

      {/* Page heading */}

      <div className="history-header">

        <div>

          <div className="history-title">

            <History size={28} />

            <h1>Meal Plan History</h1>

          </div>

          <p>
            Revisit your previous personalized
            meal plans and nutritional summaries.
          </p>

        </div>

        {!selectedPlan && (

          <button
            type="button"
            className="history-refresh"
            disabled={loading || busy}
            onClick={() => void loadHistory()}
          >

            <RefreshCw size={17} />

            Refresh

          </button>

        )}

      </div>


      {/* Error message */}

      {error && (

        <div
          className="history-error"
          role="alert"
        >

          {error}

        </div>

      )}


      {/* Loading state */}

      {loading && (

        <div
          className="history-loading"
          role="status"
        >

          <RefreshCw size={22} />

          <p>Loading your meal history...</p>

        </div>

      )}


      {/* Empty history */}

      {!loading &&
        !error &&
        history.length === 0 && (

          <div className="history-empty">

            <CalendarDays size={52} />

            <h2>No saved meal plans yet</h2>

            <p>
              Your personalized meal plans will
              automatically appear here after
              successful generation.
            </p>

          </div>

        )}


      {/* Saved meal plan cards */}

      {!loading &&
        !selectedPlan &&
        history.length > 0 && (

          <>

            <div className="history-count">

              {history.length} saved meal
              {history.length === 1
                ? " plan"
                : " plans"}

            </div>

            <div className="history-grid">

              {history.map((entry) => (

                <article
                  className="history-card"
                  key={entry.id}
                >

                  <div className="history-card-top">

                    <div className="history-icon">

                      <CalendarDays size={24} />

                    </div>

                    <span className="history-badge">

                      7-Day Plan

                    </span>

                  </div>

                  <h3>

                    {formatDate(entry.created)}

                  </h3>

                  <p className="history-time">

                    Generated at{" "}
                    {formatTime(entry.created)} IST

                  </p>

                  <div className="history-description">

                    <Utensils size={16} />

                    <span>
                      Personalized weekly meal plan
                    </span>

                  </div>

                  <div className="history-actions">

                    <button
                      type="button"
                      className="history-view-btn"
                      disabled={busy}
                      onClick={() =>
                        void openPlan(entry)
                      }
                    >

                      <Eye size={17} />

                      View Plan

                    </button>

                    <button
                      type="button"
                      className="history-delete-btn"
                      disabled={busy}
                      title="Delete meal plan"
                      aria-label="Delete meal plan"
                      onClick={() =>
                        void removePlan(entry)
                      }
                    >

                      <Trash2 size={18} />

                    </button>

                  </div>

                </article>

              ))}

            </div>

          </>

        )}


      {/* Complete saved weekly plan */}

      {selectedPlan && selectedEntry && (

        <div className="history-details">

          <div className="history-detail-header">

            <button
              type="button"
              className="history-back-btn"
              onClick={closePlan}
            >

              <ArrowLeft size={18} />

              Back to History

            </button>

            <button
              type="button"
              className="history-delete-btn"
              disabled={busy}
              onClick={() =>
                void removePlan(selectedEntry)
              }
            >

              <Trash2 size={17} />

              Delete Plan

            </button>

          </div>

          <h2>

            {formatDate(selectedEntry.created)}

          </h2>

          <p className="history-time">

            Generated at{" "}
            {formatTime(selectedEntry.created)} IST

          </p>


          {(selectedPlan.clinical_status === "review_required" ||
            selectedPlan.plan.condition !== "healthy") && (
            <section className="nutrition-clinical-review" role="status">
              <h2>Historical record only</h2>
              <p>This saved plan is not clinically validated and should not be used as a therapeutic meal plan.</p>
            </section>
          )}

          {/* Saved nutritional targets */}

          <div className="history-targets">

            <div className="history-target-card">

              <span>Daily calorie target</span>

              <strong>

                {selectedPlan.assessment
                  .target_calories} kcal

              </strong>

            </div>

            <div className="history-target-card">

              <span>Daily protein target</span>

              <strong>

                {selectedPlan.assessment
                  .target_protein} g

              </strong>

            </div>

            <div className="history-target-card">

              <span>Total meals</span>

              <strong>

                {selectedPlan.plan.summary
                  .total_meals}

              </strong>

            </div>

          </div>


          {/* Day selection */}

          <div className="history-days">

            {selectedPlan.plan.days.map(
              (day, index) => (

                <button
                  type="button"
                  key={day.day}
                  aria-pressed={selectedDay === index}
                  className={
                    selectedDay === index
                      ? "history-day active"
                      : "history-day"
                  }
                  onClick={() =>
                    setSelectedDay(index)
                  }
                >

                  {day.day}

                </button>

              )
            )}

          </div>


          {activeDay && (

            <>

              {/* Daily nutrition summary */}

              <h3 className="history-section-title">

                Daily Nutrition Summary

              </h3>

              <div className="history-nutrition">

                <div>

                  <span>Calories</span>

                  <strong>
                    {activeDay.totals.calories} kcal
                  </strong>

                </div>

                <div>

                  <span>Protein</span>

                  <strong>
                    {activeDay.totals.protein} g
                  </strong>

                </div>

                <div>

                  <span>Carbohydrates</span>

                  <strong>
                    {activeDay.totals.carbs} g
                  </strong>

                </div>

                <div>

                  <span>Fats</span>

                  <strong>
                    {activeDay.totals.fats} g
                  </strong>

                </div>

                <div>

                  <span>Fibre</span>

                  <strong>
                    {activeDay.totals.fibre} g
                  </strong>

                </div>

              </div>


              <NutritionAuditPanel
                audit={selectedPlan.plan.nutrition_audit}
                day={activeDay.day}
              />

              {/* Individual meals */}

              <h3 className="history-section-title">

                {activeDay.day} Meal Timetable

              </h3>

              <div className="history-meals">

                {activeDay.meals.map(
                  (meal, index) => (

                    <article
                      className="history-meal-card"
                      key={`${meal.food_id}-${index}`}
                    >

                      <div className="history-meal-top">

                        <span className="history-meal-type">

                          {meal.meal}

                        </span>

                        <button
                          type="button"
                          className="history-recipe-btn"
                          title="View recipe"
                          aria-label={
                            `View recipe for ${meal.food_item}`
                          }
                          onClick={() =>
                            onViewRecipe(meal)
                          }
                        >

                          <Info size={20} />

                        </button>

                      </div>

                      <h3>{meal.food_item}</h3>

                      <p>

                        Portion — {meal.portion_g} g
                        {meal.portion_note && <><br />{meal.portion_note}</>}

                      </p>

                      <div className="history-meal-values">

                        <span>
                          {meal.nutrition.calories} kcal
                        </span>

                        <span>
                          Protein {meal.nutrition.protein} g
                        </span>

                        <span>
                          Carbs {meal.nutrition.carbs} g
                        </span>

                        <span>
                          Fats {meal.nutrition.fats} g
                        </span>

                        <span>
                          Fibre {meal.nutrition.fibre} g
                        </span>

                      </div>

                      {meal.health_warnings?.map(
                        (warning, warningIndex) => (

                          <p
                            className="history-warning"
                            key={warningIndex}
                          >

                            {warning.reason}

                          </p>

                        )
                      )}

                    </article>

                  )
                )}

              </div>

            </>

          )}


          {/* Saved nutritional notices */}

          <div className="history-notices">

            {selectedPlan.notices.map(
              (notice, index) => (

                <p key={index}>{notice}</p>

              )
            )}

          </div>

        </div>

      )}

    </section>

  );

}
import { useEffect, useId, useRef } from "react";
import { X } from "lucide-react";
import type { FoodRecord } from "../services/foods";
import type { PlannedMeal } from "../services/personalizedPlan";

interface RecipeDialogProps {
  meal: PlannedMeal;
  catalogFood?: FoodRecord;
  catalogLoading: boolean;
  onClose: () => void;
}

function recipeSections(value: string) {
  return value
    .split("|")
    .map((section) => section.trim())
    .filter(Boolean)
    .map((section) => {
      const separator = section.indexOf(":");

      return separator === -1
        ? { name: "", content: section }
        : {
            name: section.slice(0, separator).trim(),
            content: section.slice(separator + 1).trim(),
          };
    });
}

export default function RecipeDialog({
  meal,
  catalogFood,
  catalogLoading,
  onClose,
}: RecipeDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  const ingredients = recipeSections(
    meal.ingredients?.trim() || catalogFood?.ingredients || ""
  );

  const method = recipeSections(
    meal.preparation_method?.trim() ||
      catalogFood?.preparation_method ||
      ""
  );

  useEffect(() => {
    const dialog = dialogRef.current;

    if (dialog && !dialog.open) {
      dialog.showModal();
    }
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className="recipe-dialog"
      aria-labelledby={titleId}
      onClose={onClose}
    >
      <div className="recipe-dialog-header">
        <div>
          <p className="recipe-dialog-eyebrow">Recipe</p>
          <h2 id={titleId}>{meal.food_item}</h2>
          {meal.portion_note && <p>{meal.portion_note} Ingredients below describe the original recipe.</p>}
        </div>

        <button
          type="button"
          className="meal-recipe-button"
          aria-label="Close recipe"
          onClick={() => dialogRef.current?.close()}
        >
          <X size={22} />
        </button>
      </div>

      <p className="recipe-serving-note">
        Ingredient quantities are based on the standard recipe
        in the dataset.
      </p>

      <section className="recipe-section">
        <h3>Ingredients</h3>

        {ingredients.length ? (
          ingredients.map((section, index) => (
            <div className="recipe-component" key={index}>
              {section.name && <h4>{section.name}</h4>}

              <ul>
                {section.content
                  .split(";")
                  .map((item) => item.trim())
                  .filter(Boolean)
                  .map((item, itemIndex) => (
                    <li key={itemIndex}>{item}</li>
                  ))}
              </ul>
            </div>
          ))
        ) : (
          <p>Ingredients unavailable.</p>
        )}
      </section>

      <section className="recipe-section">
        <h3>Preparation Method</h3>

        {method.length ? (
          method.map((section, index) => (
            <div className="recipe-component" key={index}>
              {section.name && <h4>{section.name}</h4>}
              <p>{section.content}</p>
            </div>
          ))
        ) : (
          <p>
            {catalogLoading
              ? "Loading recipe..."
              : "Preparation method unavailable."}
          </p>
        )}
      </section>
    </dialog>
  );
}
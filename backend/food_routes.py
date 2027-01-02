
from fastapi import APIRouter, HTTPException, Query
from food_loader import get_foods, load_health_rules
from pydantic import BaseModel, Field
from food_knowledge import lookup_catalogue, calculate_lookup

router = APIRouter()


@router.get("/api/foods")
def list_foods(
    food_category: str | None = Query(default=None),
    diet_type: str | None = Query(default=None),
):
    try:
        foods = get_foods(
            food_category=food_category,
            diet_type=diet_type
        )

        return {
            "success": True,
            "total": len(foods),
            "foods": foods
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except (FileNotFoundError, OSError) as error:
        raise HTTPException(
            status_code=500,
            detail="Unable to load the food datasets"
        )


@router.get("/api/health-rules/{condition}")
def list_health_rules(condition: str):
    try:
        rules = load_health_rules(condition)

        return {
            "success": True,
            "condition": condition,
            "total": len(rules),
            "rules": rules
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except (FileNotFoundError, OSError):
        raise HTTPException(
            status_code=500,
            detail="Unable to load health guidance"
        )


class FoodLookupCalculation(BaseModel):
    food_id: str = Field(min_length=1, max_length=150)
    grams: float = Field(gt=0, le=5000)


@router.get("/api/nutrition/lookup-foods")
def list_lookup_foods():
    try:
        foods = lookup_catalogue()
        return {"success": True, "total": len(foods), "foods": foods}
    except (ValueError, OSError):
        raise HTTPException(status_code=500, detail="Nutritional reference catalogue unavailable")


@router.post("/api/nutrition/lookup-calculate")
def calculate_lookup_food(request: FoodLookupCalculation):
    try:
        result = calculate_lookup(request.food_id, request.grams)
        return {"success": True, **result}
    except KeyError:
        raise HTTPException(status_code=404, detail="Select a food from the reference catalogue")
    except (ValueError, OSError):
        raise HTTPException(status_code=500, detail="Nutritional calculation unavailable")

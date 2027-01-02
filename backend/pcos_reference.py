"""General adult reference checks with optional externally supplied energy bounds."""
import math
from nutrition_assessment import estimate, _energy_estimates, normalize
from review_week import ReviewRanges, PcosLimits, review_week

def generate_pcos_reference(saved, diet, prefs, energy_range=None, *, reference_revision=None):
    age=saved["age"]
    sex=normalize(saved["sex"])
    height=float(saved["heightCm"])
    weight=float(saved["weightKg"])
    activity=normalize(saved["activityLevel"])
    if not 20 <= age <= 60 or not 120 <= height <= 210 or not 35 <= weight <= 160:
        raise ValueError("Outside the supported adult reference profile scope.")
    bmi=weight/(height/100)**2
    if bmi < 18.5:
        raise ValueError("Individual nutrition review is needed before generating a reference week.")
    estimate(age=age,sex=sex,height_cm=height,weight_kg=weight,
                        activity=activity,goal=saved["fitnessGoal"],condition="pcos")
    resting, expenditure=_energy_estimates(age,sex,height,weight,activity)
    if not math.isfinite(expenditure) or not 1500 <= expenditure <= 3000:
        raise ValueError("Estimated expenditure is outside the supported reference range. Use individual nutrition targets.")
    goal = normalize(saved["fitnessGoal"])
    if energy_range is None:
        lo, hi = math.ceil(expenditure), math.ceil(expenditure * 1.10)
    else:
        lo, hi = energy_range
        if not (math.isfinite(lo) and math.isfinite(hi) and 0 < lo <= hi):
            raise ValueError("Check the supplied daily energy range.")
        # Use a supplied interval as a hard bound. Never generate an
        # automatic deficit or surplus from a condition or goal label.
        if goal == "weight_loss" and lo >= expenditure:
            raise ValueError("The supplied range cannot support energy below estimated expenditure.")
        if goal in ("weight_gain", "muscle_gain_weight_gain") and hi <= expenditure:
            raise ValueError("The supplied range cannot support energy above estimated expenditure.")
    ranges=ReviewRanges(calories=(lo,hi),
                        carbs=(lo*.45/4,hi*.75/4),
                        protein=(lo*.10/4,hi*.35/4),
                        fats=(lo*.15/9,hi*.30/9))
    try:
        plan=review_week(ranges,diet,prefs,pcos=PcosLimits(),population_reference=True,
                         goal_context=(goal, expenditure) if energy_range else None,
                         reference_revision=reference_revision)
    except ValueError as exc:
        if str(exc)=="Search timed out. Please retry.":
            raise ValueError("No verified reference week was found within the search budget. Try the mixed diet preference if it suits you, or use clinician-supplied targets.") from exc
        raise
    plan["energy_context"]={"resting_kcal_estimate":round(resting,1),
        "expenditure_kcal_estimate":round(expenditure,1),
        "is_intake_target":False,
        "method":"Mifflin-St Jeor with configured activity factor"}
    plan.update(reference_scope="general_adult_maintenance_reference",
                reference_checks={"carbs_energy_pct":[45,75],"protein_energy_pct":[10,35],"fat_energy_pct":[15,30],"saturated_fat_energy_pct_max":10,"fibre_g_min":25,"sodium_mg_lt":2000},
                personal_targets_inferred=False, requires_professional_review=True,
                clinical_compliance="not_assessed",
                evidence_sources=[
                    "https://www.monash.edu/__data/assets/pdf_file/0003/3379521/Evidence-Based-Guidelines-2023.pdf",
                    "https://www.who.int/news-room/fact-sheets/detail/healthy-diet",
                    "https://pubmed.ncbi.nlm.nih.gov/2305711/",
                    "https://odphp.health.gov/sites/default/files/2019-09/2015-2020_Dietary_Guidelines.pdf"
                ])
    energies = [d["selected_meal_totals"]["calories"] for d in plan["days"]]
    if len(energies) != 7 or any(not lo <= v <= hi for v in energies):
        raise ValueError("Energy range verification failed.")
    average = math.fsum(energies) / 7
    delta = average - expenditure
    matches = None
    if energy_range is not None:
        plan["reference_scope"] = "supplied_energy_adult_reference"
        if goal == "weight_loss":
            matches = delta < 0
        elif goal in ("weight_gain", "muscle_gain_weight_gain"):
            matches = delta > 0
    plan["energy_range_kcal"] = [lo, hi]
    plan["goal_review"] = dict(goal=goal, average_kcal=round(average, 1),
                               difference_kcal=round(delta, 1), direction_matches=matches)
    return plan

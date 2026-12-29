"""Authenticated interface for an existing, externally provided timetable."""
from fastapi import APIRouter, Depends, HTTPException, Response

from auth_routes import check_origin
from sessions import get_current_user
from recorded_timetable import (
    Condition, TimetableInput, DeleteTimetable, ProfileMismatch, VersionConflict,
    read_timetable, save_timetable, delete_timetable,
)

router = APIRouter(prefix="/api/nutrition/recorded-timetable",
                   dependencies=[Depends(get_current_user), Depends(check_origin)])


def handle(response, operation, *args):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return operation(*args)
    except (ProfileMismatch, VersionConflict) as exc:
        raise HTTPException(409, str(exc), headers={"Cache-Control": "private, no-store"}) from exc


@router.get("")
def get_recorded_timetable(condition: Condition, response: Response,
                           user: dict = Depends(get_current_user)):
    return handle(response, read_timetable, user["id"], condition)


@router.post("")
def post_recorded_timetable(plan: TimetableInput, response: Response,
                            user: dict = Depends(get_current_user)):
    return handle(response, save_timetable, user["id"], plan)


@router.post("/delete")
def remove_recorded_timetable(request: DeleteTimetable, response: Response,
                              user: dict = Depends(get_current_user)):
    return handle(response, delete_timetable, user["id"], request)

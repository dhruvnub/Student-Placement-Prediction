from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class Student(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)

    CGPA: Annotated[float, Field(ge=0, le=10)]
    Internships: Annotated[int, Field(ge=0, le=10)]
    Projects: Annotated[int, Field(ge=0, le=20)]
    AptitudeTestScore: Annotated[int, Field(ge=0, le=100)]
    SoftSkillsRating: Annotated[float, Field(ge=0, le=5)]
    SSC_Marks: Annotated[int, Field(ge=0, le=100)]
    HSC_Marks: Annotated[int, Field(ge=0, le=100)]


FEATURES = list(Student.model_fields)
TARGET = "PlacementStatus"
LABELS = {"Not Placed": 0, "Placed": 1}

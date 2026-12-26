import re
from typing import List

from pydantic import BaseModel, Field


class UserEntries(BaseModel):
    seniority: str = Field(
        ...,
        examples=["Entry-Level", "Junior", "Mid-Level", "Senior", "Team Lead/Head"],
        description="The seniority level the role needs",
    )
    years_of_exp: int = Field(..., ge=0, lt=20, description="Years of experience the role needs")
    job_role: str = Field(..., max_length=200)
    required_skills: List[str] = Field(default_factory=list, max_length=50)
    job_description: str = Field("", max_length=20_000)


def parse_skills(text: str) -> List[str]:
    """Split a recruiter's skill list on commas, semicolons or new lines.

    Spaces and hyphens stay inside a skill: "Machine Learning", "scikit-learn".
    """
    return [s.strip() for s in re.split(r"[,;\n]+", text or "") if s.strip()]

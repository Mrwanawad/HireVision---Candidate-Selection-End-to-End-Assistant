"""Fake SDK responses so provider tests never touch the network."""
import json
from types import SimpleNamespace as NS

VALID_REPORT = {
    "screening_verdict": "Standard",
    "one_line_summary": "Backend engineer, 6 yrs Python.",
    "candidate_overview": {"name": "Jane Doe"},
    "seniority_assessment": {"level": "Senior", "confidence": "High", "justification": "Led teams."},
    "stack_compatibility": {
        "overall_compatibility_score": 80,
        "breakdown": [{"required_skill": "Python", "candidate_status": "Matched", "evidence": "Python"}],
    },
    "career_trajectory": {"trend": "Ascending", "industry_match_score": 70},
    "compensation_signal": {},
    "communication_signal": {"cv_quality_score": 70, "communication_signal": "Strong"},
    "full_evaluation": {
        "strengths": ["Python"],
        "gaps": [],
        "red_flags": [],
        "notable_achievements": [],
        "hiring_recommendation": "Hire",
        "recommendation_rationale": "Solid.",
        "final_fit_score": 78,
    },
}


def openai_style_response(text=None, prompt_tokens=1200, completion_tokens=300):
    text = json.dumps(VALID_REPORT) if text is None else text
    return NS(
        choices=[NS(message=NS(content=text))],
        usage=NS(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
    )


class Recorder:
    """Async callable that records kwargs and returns (or raises) what it is given."""

    def __init__(self, result):
        self.result = result
        self.calls = []

    async def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result

"""Rank resumes against a job description using a skills taxonomy and text similarity."""

__version__ = "1.0.0"

from .extract import ExtractError, extract  # noqa: E402
from .jd import JobDescription, parse_jd  # noqa: E402
from .ranker import Result, Weights, rank  # noqa: E402
from .skills import Taxonomy  # noqa: E402

__all__ = ["ExtractError", "JobDescription", "Result", "Taxonomy", "Weights", "extract", "parse_jd", "rank",
           "__version__"]

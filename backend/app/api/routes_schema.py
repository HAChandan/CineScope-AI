"""GET /api/schema (tables the SQL agent can read) and /api/suggested-questions."""

from fastapi import APIRouter

from app.api.schemas import ColumnOut, TableOut
from app.db.sql_tools import get_table_info

router = APIRouter(tags=["schema"])

SUGGESTED_QUESTIONS = [
    "Top 10 most rented films and their total revenue",
    "Compare monthly revenue for store 1 and store 2",
    "Which 5 countries have the most customers?",
    "Which films have the most copies but the fewest rentals?",
    "What are the current trends in the movie streaming industry?",
    "Which film categories earn the most revenue, and are those genres trending in streaming"
    " today?",
    "Our top actor by revenue: what are they known for today?",
    "Is our average rental price competitive with today's streaming subscription prices?",
]


@router.get("/schema", response_model=list[TableOut])
async def schema() -> list[TableOut]:
    """Tables and views of dvdrental with their columns (hidden columns are left out)."""
    return [
        TableOut(table=t["table"], columns=[ColumnOut(**c) for c in t["columns"]])
        for t in await get_table_info()
    ]


@router.get("/suggested-questions", response_model=list[str])
async def suggested_questions() -> list[str]:
    return SUGGESTED_QUESTIONS

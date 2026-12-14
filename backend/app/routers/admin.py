from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.dependencies import get_db, require_admin
from app.models import ChatMessage, Feedback, FeedbackRating, MessageRole
from app.schemas import AnalyticsOut, DailyCount, FeedbackOut, TopQuestion
from app.services.dates import today_in_cambodia

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

DAYS_SHOWN = 30
TOP_QUESTIONS = 20
FEEDBACK_LISTED = 100
# Days are counted in Cambodian time, so a question at 1 a.m. counts for that day.
LOCAL_TIME_ZONE = "Asia/Phnom_Penh"


@router.get("/analytics", response_model=AnalyticsOut)
def analytics(db: Session = Depends(get_db)) -> AnalyticsOut:
    """Usage numbers for the admin dashboard."""
    questions = _count_messages(db, MessageRole.user)
    answers = _count_messages(db, MessageRole.assistant)
    refusals = db.scalar(
        select(func.count()).select_from(ChatMessage).where(
            ChatMessage.role == MessageRole.assistant, ChatMessage.was_refusal
        )
    )
    ratings = dict(db.execute(select(Feedback.rating, func.count()).group_by(Feedback.rating)).all())
    helpful = ratings.get(FeedbackRating.helpful, 0)
    not_helpful = ratings.get(FeedbackRating.not_helpful, 0)

    return AnalyticsOut(
        total_questions=questions,
        total_answers=answers,
        refusals=refusals,
        refusal_rate=refusals / answers if answers else 0.0,
        helpful=helpful,
        not_helpful=not_helpful,
        helpful_ratio=helpful / (helpful + not_helpful) if helpful + not_helpful else None,
        questions_per_day=_questions_per_day(db),
        top_questions=_top_questions(db),
    )


@router.get("/feedback", response_model=list[FeedbackOut])
def feedback_list(db: Session = Depends(get_db)) -> list[FeedbackOut]:
    """The newest feedback, each with the answer it rates and the question before it."""
    answer = aliased(ChatMessage)
    question = aliased(ChatMessage)
    # The question is the user's last message before the answer, in the same session.
    question_text = (
        select(question.content)
        .where(
            question.session_id == answer.session_id,
            question.role == MessageRole.user,
            question.created_at <= answer.created_at,
        )
        .order_by(question.created_at.desc())
        .limit(1)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Feedback, answer.content, question_text)
        .join(answer, Feedback.chat_message_id == answer.id)
        .order_by(Feedback.created_at.desc())
        .limit(FEEDBACK_LISTED)
    ).all()
    return [
        FeedbackOut(
            id=item.id,
            rating=item.rating,
            reason=item.reason,
            comment=item.comment,
            created_at=item.created_at,
            question=question_content,
            answer=answer_content,
        )
        for item, answer_content, question_content in rows
    ]


def _count_messages(db: Session, role: MessageRole) -> int:
    return db.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.role == role))


def _questions_per_day(db: Session) -> list[DailyCount]:
    """Questions asked on each of the last DAYS_SHOWN days, including days with none."""
    today = today_in_cambodia()
    first_day = today - timedelta(days=DAYS_SHOWN - 1)
    local_day = func.date(func.timezone(LOCAL_TIME_ZONE, ChatMessage.created_at))
    counts = dict(
        db.execute(
            select(local_day, func.count())
            .where(ChatMessage.role == MessageRole.user, local_day >= first_day)
            .group_by(local_day)
        ).all()
    )
    days = [first_day + timedelta(days=offset) for offset in range(DAYS_SHOWN)]
    return [DailyCount(day=day, questions=counts.get(day, 0)) for day in days]


def _top_questions(db: Session) -> list[TopQuestion]:
    """The most asked questions. Questions that differ only in capitals or
    surrounding spaces count as the same question."""
    normalised = func.lower(func.trim(ChatMessage.content))
    rows = db.execute(
        select(func.min(ChatMessage.content), func.count().label("asked"))
        .where(ChatMessage.role == MessageRole.user)
        .group_by(normalised)
        .order_by(func.count().desc(), func.min(ChatMessage.content))
        .limit(TOP_QUESTIONS)
    ).all()
    return [TopQuestion(question=text, count=count) for text, count in rows]

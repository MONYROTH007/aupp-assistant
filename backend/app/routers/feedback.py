from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.models import ChatMessage, Feedback, FeedbackRating, MessageRole
from app.schemas import FeedbackRequest, FeedbackResponse

router = APIRouter(prefix="/api/feedback", tags=["feedback"])

MESSAGE_NOT_FOUND = "This answer could not be found."


@router.post("", response_model=FeedbackResponse)
def give_feedback(body: FeedbackRequest, db: Session = Depends(get_db)) -> FeedbackResponse:
    """Rate an assistant answer as helpful or not. No login needed.

    Each answer keeps one rating: rating it again (e.g. changing thumbs up to
    thumbs down) updates the existing feedback instead of adding another row,
    so the analytics count each answer once.
    """
    message = db.get(ChatMessage, body.chat_message_id)
    if message is None or message.role != MessageRole.assistant:
        raise HTTPException(status.HTTP_404_NOT_FOUND, MESSAGE_NOT_FOUND)

    feedback = db.scalar(select(Feedback).where(Feedback.chat_message_id == message.id))
    if feedback is None:
        feedback = Feedback(chat_message_id=message.id)
        db.add(feedback)
    feedback.rating = body.rating
    # A reason only makes sense for an answer that was not helpful.
    feedback.reason = body.reason if body.rating == FeedbackRating.not_helpful else None
    feedback.comment = body.comment
    db.commit()

    return FeedbackResponse(
        id=feedback.id,
        chat_message_id=feedback.chat_message_id,
        rating=feedback.rating,
        reason=feedback.reason,
    )

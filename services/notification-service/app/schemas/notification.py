from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    recipient_email: str
    order_id: str | None
    event_id: str
    event_type: str
    channel: str
    subject: str
    body: str
    status: str
    correlation_id: str | None
    created_at: datetime


class EventProcessResult(BaseModel):
    processed: bool
    duplicate: bool
    notification: NotificationResponse | None = None

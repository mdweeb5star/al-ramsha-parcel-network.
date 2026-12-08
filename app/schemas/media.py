from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ParcelMediaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    parcel_id: UUID
    parcel_event_id: UUID | None
    kind: str
    content_type: str
    sha256: str
    byte_size: int
    description: str | None
    uploaded_by: UUID
    captured_at: datetime

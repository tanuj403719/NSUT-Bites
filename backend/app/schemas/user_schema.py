import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


# Safe public view of a user. It deliberately has no password_hash field.
class UserResponse(BaseModel):
    # from_attributes lets Pydantic read data straight from a SQLAlchemy object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    campus_id: uuid.UUID
    full_name: str
    email: str
    role: str
    is_email_verified: bool
    is_campus_verified: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

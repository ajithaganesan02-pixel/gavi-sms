"""Authentication and Multi-Tenant Workspace registration schemas."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

WorkspaceCategory = Literal[
    "GENERAL",
    "BUSINESS",
    "SCHOOL",
    "COLLEGE",
    "GOVERNMENT",
    "POLICE",
    "DRIVING_SCHOOL",
    "HOSPITAL",
    "NGO",
]


class LoginRequest(BaseModel):
    """Operator login payload."""

    username: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=1, max_length=128)


class WorkspaceRegisterRequest(BaseModel):
    """Create a brand-new isolated customer workspace + admin operator."""

    organization_name: str = Field(..., min_length=2, max_length=160)
    category: WorkspaceCategory = Field(default="GENERAL")
    full_name: str = Field(..., min_length=2, max_length=120)
    username: str = Field(..., min_length=3, max_length=80)
    password: str = Field(..., min_length=6, max_length=128)


class WorkspaceUpdateRequest(BaseModel):
    """Update workspace display name or category."""

    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    category: Optional[WorkspaceCategory] = None


class OrganizationResponse(BaseModel):
    """Serialized workspace summary with Product Owner plan allocation."""

    id: int
    slug: str
    name: str
    category: str
    plan_name: str = "STARTER"
    max_daily_sms: int = 500
    max_monthly_sms: int = 15000
    allow_telecom_dlt: bool = True
    is_active: bool
    suggested_groups: List[str]
    created_at: datetime


class UserProfileResponse(BaseModel):
    """Authenticated operator profile including workspace & plan context."""

    id: int
    organization_id: int
    organization_name: str
    organization_slug: str
    organization_category: str
    plan_name: str = "STARTER"
    max_daily_sms: int = 500
    max_monthly_sms: int = 15000
    allow_telecom_dlt: bool = True
    username: str
    full_name: str
    role: str
    is_active: bool


class LoginResponse(BaseModel):
    """JWT login or registration response."""

    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse

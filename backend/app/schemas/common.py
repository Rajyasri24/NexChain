from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="USER", pattern="^(USER|ADMIN)$")


class RecoveryRequest(BaseModel):
    disruption_id: int


class ApproveRecoveryRequest(BaseModel):
    plan_id: int


class CustomAllocation(BaseModel):
    production_order_id: int
    allocated_quantity: int = Field(ge=0)


class CustomRecoveryRequest(BaseModel):
    disruption_id: int
    allocations: list[CustomAllocation]


class LogisticsRunRequest(BaseModel):
    shipment_ids: list[int] | None = None
    vehicle_ids: list[int] | None = None


class VehicleAvailabilityRequest(BaseModel):
    available: bool


class CustomerUpsert(BaseModel):
    client_code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=140)
    destination: str = Field(min_length=2, max_length=160)
    contact_name: str | None = None
    contact_email: EmailStr | None = None
    service_window_start: str = Field(default="09:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    service_window_end: str = Field(default="18:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    priority: str = Field(default="NORMAL", pattern="^(NORMAL|HIGH|CRITICAL)$")
    lat: float | None = None
    lon: float | None = None
    active: bool = True

"""
Shared data models and enums for the 2PC demo application.
These are used across all services (coordinator and participants).
"""

from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel
from datetime import datetime


class TransactionState(Enum):
    """Transaction states in the 2PC protocol lifecycle."""
    INIT = "INIT"
    PREPARING = "PREPARING"
    PREPARED = "PREPARED"
    COMMITTING = "COMMITTING"
    COMMITTED = "COMMITTED"
    ABORTED = "ABORTED"
    TIMEOUT = "TIMEOUT"


class Vote(Enum):
    """Participant vote responses during prepare phase."""
    YES = "YES"
    NO = "NO"
    TIMEOUT = "TIMEOUT"


class MessageType(Enum):
    """2PC protocol message types."""
    PREPARE = "PREPARE"
    COMMIT = "COMMIT"
    ABORT = "ABORT"
    ACK = "ACK"


# === Request/Response Models ===

class OrderRequest(BaseModel):
    """Client request to create a new order (transaction)."""
    order_id: str
    product_id: int
    quantity: int
    payment_amount: float
    shipping_address: str


class TransactionRequest(BaseModel):
    """Internal transaction data passed between services."""
    transaction_id: str
    order_id: str
    product_id: int
    quantity: int
    payment_amount: float
    shipping_address: str


class PrepareRequest(BaseModel):
    """Request sent to participants during prepare phase."""
    transaction_id: str
    transaction_data: TransactionRequest


class PrepareResponse(BaseModel):
    """Response from participants during prepare phase."""
    transaction_id: str
    participant_id: str
    vote: Vote
    message: Optional[str] = None
    timestamp: datetime


class CommitAbortRequest(BaseModel):
    """Request sent to participants during commit/abort phase."""
    transaction_id: str


class CommitAbortResponse(BaseModel):
    """Response from participants during commit/abort phase."""
    transaction_id: str
    participant_id: str
    success: bool
    message: Optional[str] = None
    timestamp: datetime


# === Transaction Management Models ===

class ParticipantInfo(BaseModel):
    """Information about a 2PC participant service."""
    id: str
    name: str
    url: str
    timeout_seconds: int = 10


class Transaction(BaseModel):
    """Complete transaction state managed by coordinator."""
    transaction_id: str
    order_id: str
    state: TransactionState
    participants: List[str]
    votes: Dict[str, Vote] = {}
    transaction_data: TransactionRequest
    created_at: datetime
    updated_at: datetime
    timeout_at: Optional[datetime] = None
    error_message: Optional[str] = None


class TransactionSummary(BaseModel):
    """Summary view of transaction for API responses."""
    transaction_id: str
    order_id: str
    state: TransactionState
    participant_votes: Dict[str, str]
    created_at: datetime
    updated_at: datetime
    error_message: Optional[str] = None


# === Business Logic Models ===

class Product(BaseModel):
    """Product information for inventory service."""
    product_id: int
    name: str
    price: float
    stock_quantity: int


class Reservation(BaseModel):
    """Resource reservation for participants."""
    transaction_id: str
    resource_id: str
    quantity: int
    reserved_at: datetime
    expires_at: datetime


class PaymentMethod(BaseModel):
    """Payment method information."""
    payment_id: str
    card_number: str  # Last 4 digits only
    expiry: str
    balance: float


class ShippingOption(BaseModel):
    """Shipping option information."""
    shipping_id: str
    service_type: str
    estimated_days: int
    cost: float
    available_slots: int


# === Health Check Models ===

class HealthCheck(BaseModel):
    """Health check response model."""
    service: str
    status: str
    timestamp: datetime
    version: str = "1.0.0"


# === Error Models ===

class ErrorResponse(BaseModel):
    """Standard error response format."""
    error: str
    message: str
    transaction_id: Optional[str] = None
    timestamp: datetime


# === Constants ===

class Config:
    """Application configuration constants."""
    
    # Service ports
    COORDINATOR_PORT = 8000
    INVENTORY_PORT = 8001
    PAYMENT_PORT = 8002
    SHIPPING_PORT = 8003
    
    # Timeouts (in seconds)
    PREPARE_TIMEOUT = 30
    COMMIT_TIMEOUT = 15
    PARTICIPANT_TIMEOUT = 10
    
    # Service URLs (for development)
    COORDINATOR_URL = f"http://localhost:{COORDINATOR_PORT}"
    INVENTORY_URL = f"http://localhost:{INVENTORY_PORT}"
    PAYMENT_URL = f"http://localhost:{PAYMENT_PORT}"
    SHIPPING_URL = f"http://localhost:{SHIPPING_PORT}"
    
    # Participants configuration
    PARTICIPANTS = [
        ParticipantInfo(
            id="inventory", 
            name="Inventory Service", 
            url=f"{INVENTORY_URL}",
            timeout_seconds=PARTICIPANT_TIMEOUT
        ),
        ParticipantInfo(
            id="payment", 
            name="Payment Service", 
            url=f"{PAYMENT_URL}",
            timeout_seconds=PARTICIPANT_TIMEOUT
        ),
        ParticipantInfo(
            id="shipping", 
            name="Shipping Service", 
            url=f"{SHIPPING_URL}",
            timeout_seconds=PARTICIPANT_TIMEOUT
        ),
    ]
"""
Utility functions for the 2PC demo application.
"""

import uuid
import logging
from datetime import datetime, timedelta
from typing import Dict, Any
import json


def generate_transaction_id() -> str:
    """Generate a unique transaction ID."""
    return f"TXN-{uuid.uuid4().hex[:8].upper()}"


def generate_order_id() -> str:
    """Generate a unique order ID."""
    return f"ORD-{uuid.uuid4().hex[:8].upper()}"


def setup_logging(service_name: str, level: str = "INFO") -> logging.Logger:
    """
    Setup structured logging for a service.
    
    Args:
        service_name: Name of the service (e.g., "coordinator", "inventory")
        level: Logging level (DEBUG, INFO, WARNING, ERROR)
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(service_name)
    
    # Clear any existing handlers
    logger.handlers.clear()
    
    # Create console handler
    handler = logging.StreamHandler()
    
    # Create detailed formatter for 2PC debugging
    formatter = logging.Formatter(
        '%(asctime)s | %(name)s | %(levelname)s | %(message)s'
    )
    handler.setFormatter(formatter)
    
    # Set level and add handler
    logger.setLevel(getattr(logging, level.upper()))
    logger.addHandler(handler)
    
    # Prevent duplicate logs
    logger.propagate = False
    
    return logger


def log_2pc_phase(logger: logging.Logger, transaction_id: str, phase: str, 
                  details: Dict[str, Any]) -> None:
    """
    Log 2PC phase information in a structured format.
    
    Args:
        logger: Logger instance
        transaction_id: Transaction ID
        phase: 2PC phase (PREPARE, COMMIT, ABORT, etc.)
        details: Additional context information
    """
    log_data = {
        "transaction_id": transaction_id,
        "phase": phase,
        "timestamp": datetime.now().isoformat(),
        **details
    }
    
    logger.info(f"2PC [{phase}] TXN-{transaction_id[-8:]} | {json.dumps(log_data, default=str)}")


def calculate_timeout(base_seconds: int) -> datetime:
    """
    Calculate timeout timestamp.
    
    Args:
        base_seconds: Number of seconds from now
        
    Returns:
        Datetime object representing the timeout
    """
    return datetime.now() + timedelta(seconds=base_seconds)


def is_expired(timeout_at: datetime) -> bool:
    """
    Check if a timeout has expired.
    
    Args:
        timeout_at: Timeout datetime
        
    Returns:
        True if expired, False otherwise
    """
    return datetime.now() > timeout_at


def mask_sensitive_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Mask sensitive information in data for logging.
    
    Args:
        data: Dictionary that may contain sensitive info
        
    Returns:
        Dictionary with sensitive fields masked
    """
    masked = data.copy()
    
    # Fields to mask
    sensitive_fields = ['card_number', 'cvv', 'password', 'token']
    
    for field in sensitive_fields:
        if field in masked:
            if field == 'card_number' and len(str(masked[field])) >= 4:
                # Show last 4 digits of card number
                masked[field] = f"****{str(masked[field])[-4:]}"
            else:
                masked[field] = "****"
    
    return masked


def format_currency(amount: float) -> str:
    """Format currency amount for display."""
    return f"${amount:.2f}"


def validate_transaction_data(data: Dict[str, Any]) -> Dict[str, str]:
    """
    Validate transaction data and return any errors.
    
    Args:
        data: Transaction data to validate
        
    Returns:
        Dictionary of field -> error message mappings
    """
    errors = {}
    
    # Required fields
    required_fields = ['order_id', 'product_id', 'quantity', 'payment_amount', 'shipping_address']
    for field in required_fields:
        if not data.get(field):
            errors[field] = f"{field} is required"
    
    # Validate quantity
    if data.get('quantity', 0) <= 0:
        errors['quantity'] = "Quantity must be greater than 0"
    
    # Validate payment amount
    if data.get('payment_amount', 0) <= 0:
        errors['payment_amount'] = "Payment amount must be greater than 0"
    
    # Validate product ID
    if data.get('product_id', 0) <= 0:
        errors['product_id'] = "Product ID must be greater than 0"
    
    return errors


class TransactionLogger:
    """Enhanced logger specifically for 2PC transaction tracing."""
    
    def __init__(self, service_name: str, transaction_id: str):
        self.service_name = service_name
        self.transaction_id = transaction_id
        self.logger = setup_logging(service_name)
    
    def log_phase_start(self, phase: str, participants: list = None):
        """Log the start of a 2PC phase."""
        details = {"action": "PHASE_START"}
        if participants:
            details["participants"] = participants
        log_2pc_phase(self.logger, self.transaction_id, phase, details)
    
    def log_phase_end(self, phase: str, result: str, details: Dict[str, Any] = None):
        """Log the end of a 2PC phase."""
        log_details = {"action": "PHASE_END", "result": result}
        if details:
            log_details.update(details)
        log_2pc_phase(self.logger, self.transaction_id, phase, log_details)
    
    def log_participant_response(self, participant: str, vote: str, message: str = None):
        """Log a participant's response."""
        details = {
            "action": "PARTICIPANT_RESPONSE",
            "participant": participant,
            "vote": vote
        }
        if message:
            details["message"] = message
        log_2pc_phase(self.logger, self.transaction_id, "PREPARE", details)
    
    def log_decision(self, decision: str, reason: str):
        """Log coordinator's decision."""
        details = {
            "action": "COORDINATOR_DECISION",
            "decision": decision,
            "reason": reason
        }
        log_2pc_phase(self.logger, self.transaction_id, "DECISION", details)
    
    def log_error(self, error: str, phase: str = "UNKNOWN"):
        """Log an error during 2PC processing."""
        details = {
            "action": "ERROR",
            "error": error
        }
        log_2pc_phase(self.logger, self.transaction_id, phase, details)
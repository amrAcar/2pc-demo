"""
Payment Processing Business Logic

This module contains the core business logic for payment processing,
including payment method management, authorization handling, and
payment capture/release operations.

Key Components:
- PaymentAuthorization: Represents a temporary payment hold
- PaymentProcessor: Core business logic for payment operations
- Payment validation and fraud detection
- Authorization lifecycle management

Business Rules:
1. Authorizations are temporary holds on funds
2. Authorizations must be captured or released within timeout period
3. Only valid, active payment methods can be used
4. All amounts must pass validation and fraud checks
5. Payment operations are logged for audit trails
"""

from datetime import datetime, timedelta
from typing import Dict, Optional, List, Tuple
from decimal import Decimal
from dataclasses import dataclass
import logging

# Import shared models
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import PaymentMethod
from shared.utils import setup_logging

from config import PaymentConfig


@dataclass
class PaymentAuthorization:
    """
    Represents a payment authorization (temporary hold on funds).
    
    In real payment processing, this would represent a pre-authorization
    from a payment processor (like Stripe, PayPal, etc.). The authorization
    reserves funds but doesn't actually charge the customer until captured.
    
    Attributes:
        transaction_id: 2PC transaction ID this auth belongs to
        payment_id: Payment method that was authorized
        amount: Amount authorized (held)
        authorized_at: When the authorization was created
        expires_at: When the authorization expires (auto-release)
        auth_reference: Reference number from payment processor (simulated)
    """
    transaction_id: str
    payment_id: str
    amount: float
    authorized_at: datetime
    expires_at: datetime
    auth_reference: str = None
    
    def __post_init__(self):
        """Generate a simulated authorization reference."""
        if not self.auth_reference:
            # Simulate a payment processor reference number
            import uuid
            self.auth_reference = f"AUTH_{uuid.uuid4().hex[:8].upper()}"
    
    def is_expired(self) -> bool:
        """Check if this authorization has expired."""
        return datetime.now() > self.expires_at
    
    def time_remaining(self) -> timedelta:
        """Get time remaining until expiration."""
        return max(self.expires_at - datetime.now(), timedelta(0))


class PaymentProcessor:
    """
    Core payment processing business logic.
    
    This class handles all payment-related business operations:
    - Payment method management
    - Payment authorization (temporary holds)
    - Payment capture (actual charging)
    - Payment release (canceling holds)
    - Validation and fraud detection
    
    In a production system, this would integrate with real payment
    processors like Stripe, Square, or PayPal.
    """
    
    def __init__(self):
        """Initialize the payment processor with demo data."""
        self.logger = setup_logging("payment-processor")
        
        # Initialize payment methods from configuration
        self.payment_methods: Dict[str, PaymentMethod] = {}
        self._initialize_payment_methods()
        
        # Active payment authorizations (transaction_id -> authorization)
        self.authorizations: Dict[str, PaymentAuthorization] = {}
        
        # Transaction history for monitoring/auditing
        self.transaction_history: List[dict] = []
        
        self.logger.info(f"Payment processor initialized with {len(self.payment_methods)} payment methods")
    
    def _initialize_payment_methods(self):
        """
        Initialize demo payment methods from configuration.
        
        In a production system, payment methods would be:
        1. Stored securely in a payment vault
        2. Tokenized for PCI compliance
        3. Retrieved from payment processors
        4. Associated with customer accounts
        """
        for payment_id, payment_data in PaymentConfig.DEFAULT_PAYMENT_METHODS.items():
            # Convert detailed config data to simple PaymentMethod model
            expiry_str = f"{payment_data['expiry_month']:02d}/{str(payment_data['expiry_year'])[2:]}"
            
            payment_method = PaymentMethod(
                payment_id=payment_data["payment_id"],
                card_number=payment_data["card_number"],
                expiry=expiry_str,
                balance=payment_data["balance"]
            )
            self.payment_methods[payment_id] = payment_method
            
            self.logger.debug(f"Loaded payment method: {payment_id} ({payment_data['card_holder']})")
    
    def get_payment_method(self, payment_id: str = None) -> Optional[PaymentMethod]:
        """
        Get a payment method by ID.
        
        Args:
            payment_id: Payment method ID (uses default if None)
            
        Returns:
            PaymentMethod object or None if not found
        """
        if payment_id is None:
            payment_id = PaymentConfig.get_default_payment_id()
        
        return self.payment_methods.get(payment_id)
    
    def get_all_payment_methods(self) -> List[PaymentMethod]:
        """
        Get all available payment methods.
        
        Returns:
            List of all payment methods
        """
        return list(self.payment_methods.values())
    
    def get_active_payment_methods(self) -> List[PaymentMethod]:
        """
        Get only active (enabled) payment methods.
        
        Returns:
            List of active payment methods
        """
        return [pm for pm in self.payment_methods.values() if pm.is_active]
    
    def validate_payment_method(self, payment_id: str) -> Tuple[bool, str]:
        """
        Validate that a payment method can be used for transactions.
        
        Args:
            payment_id: Payment method to validate
            
        Returns:
            (is_valid, error_message)
        """
        payment_method = self.get_payment_method(payment_id)
        
        if not payment_method:
            return False, PaymentConfig.ERROR_MESSAGES["payment_not_found"]
        
        # Check if payment method is active
        if not payment_method.is_active:
            return False, PaymentConfig.ERROR_MESSAGES["card_inactive"]
        
        # Check if card is expired
        if not PaymentConfig.validate_card_expiry(payment_method.expiry_month, payment_method.expiry_year):
            return False, PaymentConfig.ERROR_MESSAGES["card_expired"]
        
        # Validate CVV if required
        if PaymentConfig.REQUIRE_CVV_VALIDATION:
            if not PaymentConfig.validate_cvv(payment_method.cvv):
                return False, "Invalid CVV format"
        
        return True, ""
    
    def can_authorize(self, amount: float, payment_id: str = None) -> Tuple[bool, str]:
        """
        Check if a payment authorization can be created.
        
        This performs all the business rule checks before creating
        a payment authorization during the 2PC prepare phase.
        
        Args:
            amount: Amount to authorize
            payment_id: Payment method to use
            
        Returns:
            (can_authorize, reason)
        """
        # Validate amount
        amount_valid, amount_error = PaymentConfig.validate_amount(amount)
        if not amount_valid:
            return False, amount_error
        
        # Get payment method
        payment_method = self.get_payment_method(payment_id)
        if not payment_method:
            return False, PaymentConfig.ERROR_MESSAGES["payment_not_found"]
        
        # Validate payment method
        method_valid, method_error = self.validate_payment_method(payment_method.payment_id)
        if not method_valid:
            return False, method_error
        
        # Check available balance
        if payment_method.balance < amount:
            return False, f"Insufficient funds: available {PaymentConfig.format_currency(payment_method.balance)}, need {PaymentConfig.format_currency(amount)}"
        
        # Fraud detection checks
        if PaymentConfig.ENABLE_FRAUD_DETECTION:
            is_suspicious, fraud_reason = PaymentConfig.is_suspicious_transaction(
                amount, PaymentConfig.DEFAULT_PAYMENT_METHODS.get(payment_method.payment_id)
            )
            if is_suspicious:
                return False, f"Transaction flagged: {fraud_reason}"
        
        return True, "Payment can be authorized"
    
    def create_authorization(self, transaction_id: str, amount: float, payment_id: str = None) -> Tuple[bool, str]:
        """
        Create a payment authorization for the 2PC prepare phase.
        
        This creates a temporary hold on the customer's funds without
        actually charging them. The hold can later be captured (charged)
        or released (cancelled) based on the 2PC outcome.
        
        Args:
            transaction_id: 2PC transaction ID
            amount: Amount to authorize
            payment_id: Payment method to use
            
        Returns:
            (success, message)
        """
        # Check if we can authorize
        can_auth, reason = self.can_authorize(amount, payment_id)
        if not can_auth:
            self.logger.warning(f"Authorization declined for TXN-{transaction_id[-8:]}: {reason}")
            return False, reason
        
        # Get payment method
        payment_method = self.get_payment_method(payment_id)
        
        # Create authorization
        authorization = PaymentAuthorization(
            transaction_id=transaction_id,
            payment_id=payment_method.payment_id,
            amount=amount,
            authorized_at=datetime.now(),
            expires_at=datetime.now() + PaymentConfig.get_authorization_timeout_delta()
        )
        
        # Store authorization
        self.authorizations[transaction_id] = authorization
        
        # Log transaction
        self._log_transaction("AUTHORIZE", transaction_id, amount, payment_method.payment_id, True)
        
        self.logger.info(
            f"✅ Payment authorized: TXN-{transaction_id[-8:]} | "
            f"Amount {PaymentConfig.format_currency(amount)} | "
            f"Card {payment_method.card_number} | "
            f"Auth: {authorization.auth_reference}"
        )
        
        return True, f"Authorized {PaymentConfig.format_currency(amount)} on card {payment_method.card_number}"
    
    def capture_payment(self, transaction_id: str) -> Tuple[bool, str]:
        """
        Capture a payment authorization (actually charge the customer).
        
        This converts a temporary authorization into a real charge,
        reducing the customer's available balance.
        
        Args:
            transaction_id: Transaction ID to capture
            
        Returns:
            (success, message)
        """
        # Find authorization
        authorization = self.authorizations.get(transaction_id)
        if not authorization:
            self.logger.warning(f"No authorization found for capture: TXN-{transaction_id[-8:]}")
            return False, PaymentConfig.ERROR_MESSAGES["authorization_not_found"]
        
        # Check if authorization has expired
        if authorization.is_expired():
            self.logger.warning(f"Authorization expired for capture: TXN-{transaction_id[-8:]}")
            # Clean up expired authorization
            del self.authorizations[transaction_id]
            return False, PaymentConfig.ERROR_MESSAGES["authorization_expired"]
        
        # Get payment method
        payment_method = self.payment_methods.get(authorization.payment_id)
        if not payment_method:
            self.logger.error(f"Payment method not found during capture: {authorization.payment_id}")
            return False, PaymentConfig.ERROR_MESSAGES["payment_not_found"]
        
        # Capture payment (reduce actual balance)
        if payment_method.balance >= authorization.amount:
            payment_method.balance -= authorization.amount
            
            # Log successful capture
            self._log_transaction("CAPTURE", transaction_id, authorization.amount, authorization.payment_id, True)
            
            self.logger.info(
                f"💳 Payment captured: TXN-{transaction_id[-8:]} | "
                f"Amount {PaymentConfig.format_currency(authorization.amount)} | "
                f"Card {payment_method.card_number} | "
                f"New balance: {PaymentConfig.format_currency(payment_method.balance)} | "
                f"Auth: {authorization.auth_reference}"
            )
            
            # Remove authorization (no longer needed)
            del self.authorizations[transaction_id]
            
            return True, f"Payment captured: {PaymentConfig.format_currency(authorization.amount)}"
        else:
            # This should rarely happen since we validated during authorization
            error_msg = f"Insufficient funds during capture: need {PaymentConfig.format_currency(authorization.amount)}, available {PaymentConfig.format_currency(payment_method.balance)}"
            
            self._log_transaction("CAPTURE", transaction_id, authorization.amount, authorization.payment_id, False, error_msg)
            
            self.logger.error(f"❌ Capture failed: TXN-{transaction_id[-8:]}: {error_msg}")
            
            return False, error_msg
    
    def release_authorization(self, transaction_id: str) -> Tuple[bool, str]:
        """
        Release a payment authorization (cancel the hold).
        
        This cancels a temporary authorization without charging the customer,
        making the held funds available again.
        
        Args:
            transaction_id: Transaction ID to release
            
        Returns:
            (success, message)
        """
        authorization = self.authorizations.get(transaction_id)
        if not authorization:
            # Not finding an authorization to release is OK (idempotent operation)
            self.logger.info(f"No authorization found for release: TXN-{transaction_id[-8:]} (already released?)")
            return True, "Authorization already released or not found"
        
        # Log the release
        self._log_transaction("RELEASE", transaction_id, authorization.amount, authorization.payment_id, True)
        
        self.logger.info(
            f"🔓 Authorization released: TXN-{transaction_id[-8:]} | "
            f"Amount {PaymentConfig.format_currency(authorization.amount)} | "
            f"Auth: {authorization.auth_reference}"
        )
        
        # Remove authorization (funds are now available again)
        del self.authorizations[transaction_id]
        
        return True, f"Authorization released: {PaymentConfig.format_currency(authorization.amount)}"
    
    def cleanup_expired_authorizations(self) -> int:
        """
        Clean up expired payment authorizations.
        
        This should be called periodically to prevent resource leaks
        from authorizations that were never captured or released.
        
        Returns:
            Number of expired authorizations cleaned up
        """
        current_time = datetime.now()
        expired_auths = []
        
        for transaction_id, auth in self.authorizations.items():
            if auth.is_expired():
                expired_auths.append(transaction_id)
        
        # Remove expired authorizations
        for transaction_id in expired_auths:
            auth = self.authorizations[transaction_id]
            self.logger.warning(
                f"🕐 Cleaning up expired authorization: TXN-{transaction_id[-8:]} | "
                f"Amount {PaymentConfig.format_currency(auth.amount)} | "
                f"Expired {auth.time_remaining()} ago"
            )
            
            # Log the cleanup
            self._log_transaction("EXPIRE", transaction_id, auth.amount, auth.payment_id, True, "Authorization expired")
            
            del self.authorizations[transaction_id]
        
        if expired_auths:
            self.logger.info(f"Cleaned up {len(expired_auths)} expired authorizations")
        
        return len(expired_auths)
    
    def get_payment_summary(self) -> dict:
        """
        Get comprehensive payment system summary and metrics.
        
        Returns:
            Dictionary with payment system status and metrics
        """
        active_auths = []
        total_authorized_amount = 0.0
        
        for transaction_id, auth in self.authorizations.items():
            auth_info = {
                "transaction_id": transaction_id,
                "payment_id": auth.payment_id,
                "amount": auth.amount,
                "authorized_at": auth.authorized_at.isoformat(),
                "expires_at": auth.expires_at.isoformat(),
                "auth_reference": auth.auth_reference,
                "is_expired": auth.is_expired(),
                "time_remaining_seconds": int(auth.time_remaining().total_seconds())
            }
            active_auths.append(auth_info)
            total_authorized_amount += auth.amount
        
        # Calculate payment method statistics
        payment_method_stats = []
        for payment_method in self.payment_methods.values():
            # Calculate authorized amount for this payment method
            authorized_for_method = sum(
                auth.amount for auth in self.authorizations.values()
                if auth.payment_id == payment_method.payment_id
            )
            
            available_balance = payment_method.balance - authorized_for_method
            
            stats = {
                "payment_id": payment_method.payment_id,
                "card_holder": payment_method.card_holder,
                "card_number": payment_method.card_number,
                "payment_type": payment_method.payment_type,
                "total_balance": payment_method.balance,
                "authorized_amount": authorized_for_method,
                "available_balance": available_balance,
                "utilization_percent": (authorized_for_method / payment_method.balance * 100) if payment_method.balance > 0 else 0,
                "is_active": payment_method.is_active,
                "is_expired": not PaymentConfig.validate_card_expiry(payment_method.expiry_month, payment_method.expiry_year)
            }
            payment_method_stats.append(stats)
        
        return {
            "service_status": {
                "total_payment_methods": len(self.payment_methods),
                "active_payment_methods": len(self.get_active_payment_methods()),
                "active_authorizations": len(self.authorizations),
                "total_authorized_amount": total_authorized_amount,
                "authorization_timeout_minutes": PaymentConfig.AUTHORIZATION_TIMEOUT_MINUTES
            },
            "active_authorizations": active_auths,
            "payment_methods": payment_method_stats,
            "transaction_history_count": len(self.transaction_history),
            "recent_transactions": self.transaction_history[-10:] if self.transaction_history else []
        }
    
    def _log_transaction(self, operation: str, transaction_id: str, amount: float, payment_id: str, success: bool, message: str = ""):
        """
        Log transaction for audit trail.
        
        Args:
            operation: Type of operation (AUTHORIZE, CAPTURE, RELEASE, EXPIRE)
            transaction_id: Transaction ID
            amount: Transaction amount
            payment_id: Payment method used
            success: Whether operation was successful
            message: Additional message
        """
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "operation": operation,
            "transaction_id": transaction_id,
            "amount": amount,
            "payment_id": payment_id,
            "success": success,
            "message": message
        }
        
        self.transaction_history.append(log_entry)
        
        # Keep only last 1000 transactions to prevent unbounded growth
        if len(self.transaction_history) > 1000:
            self.transaction_history = self.transaction_history[-1000:]
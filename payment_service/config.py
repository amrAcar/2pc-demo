"""
Payment Service Configuration

This module contains all configuration settings for the payment service,
including business rules, payment method definitions, security settings,
and service parameters.

Key Configuration Areas:
- Service connection settings
- Payment method validation rules  
- Authorization timeout settings
- Demo payment data setup
- Security and fraud prevention parameters

The configuration follows the principle of centralized settings management,
making it easy to adjust business rules and service behavior.
"""

from decimal import Decimal
from typing import Dict, List, Optional
from dataclasses import dataclass
from datetime import timedelta


@dataclass
class PaymentServiceConfig:
    """
    Central configuration class for the Payment Service.
    
    This class contains all the configurable parameters that control
    the behavior of the payment service, including business rules,
    timeouts, and service settings.
    """
    
    # === Service Connection Settings ===
    SERVICE_NAME: str = "payment"
    SERVICE_PORT: int = 8082
    PARTICIPANT_ID: str = "payment"
    
    # === Payment Authorization Settings ===
    AUTHORIZATION_TIMEOUT_MINUTES: int = 10  # How long payment auth is valid
    MAX_AUTHORIZATION_AMOUNT: Decimal = Decimal("10000.00")  # Maximum single auth
    MIN_AUTHORIZATION_AMOUNT: Decimal = Decimal("0.01")  # Minimum auth amount
    
    # === Business Rules ===
    ALLOW_PARTIAL_AUTHORIZATIONS: bool = False  # Must authorize full amount
    REQUIRE_CVV_VALIDATION: bool = True  # Validate CVV codes
    ENABLE_FRAUD_DETECTION: bool = True  # Basic fraud checking
    
    # === Demo Payment Methods Configuration ===
    # In a real system, these would come from secure payment processors
    DEFAULT_PAYMENT_METHODS = {
        "card_001": {
            "payment_id": "card_001",
            "payment_type": "credit_card",
            "card_number": "**** **** **** 1234",
            "card_holder": "John Doe",
            "expiry_month": 12,
            "expiry_year": 2025,
            "cvv": "123",
            "balance": 5000.00,  # Available credit limit
            "is_active": True
        },
        "card_002": {
            "payment_id": "card_002",
            "payment_type": "debit_card",
            "card_number": "**** **** **** 5678",
            "card_holder": "Jane Smith",
            "expiry_month": 8,
            "expiry_year": 2026,
            "cvv": "456",
            "balance": 2500.00,  # Account balance
            "is_active": True
        },
        "card_003": {
            "payment_id": "card_003",
            "payment_type": "credit_card",
            "card_number": "**** **** **** 9999",
            "card_holder": "Alice Johnson",
            "expiry_month": 3,
            "expiry_year": 2024,  # Expired card
            "cvv": "789",
            "balance": 1000.00,
            "is_active": False  # Disabled card
        },
        "card_004": {
            "payment_id": "card_004",
            "payment_type": "debit_card",
            "card_number": "**** **** **** 0001",
            "card_holder": "Bob Wilson",
            "expiry_month": 11,
            "expiry_year": 2027,
            "cvv": "321",
            "balance": 0.50,  # Insufficient funds
            "is_active": True
        }
    }
    
    # === Payment Validation Rules ===
    CARD_NUMBER_MIN_LENGTH: int = 13
    CARD_NUMBER_MAX_LENGTH: int = 19
    CVV_LENGTH: int = 3
    
    # === Fraud Detection Rules ===
    MAX_DAILY_TRANSACTIONS: int = 100
    MAX_HOURLY_AMOUNT: Decimal = Decimal("5000.00")
    SUSPICIOUS_AMOUNT_THRESHOLD: Decimal = Decimal("1000.00")
    
    # === Error Messages ===
    ERROR_MESSAGES = {
        "insufficient_funds": "Insufficient funds available",
        "card_expired": "Payment card has expired", 
        "card_inactive": "Payment card is not active",
        "invalid_amount": "Invalid payment amount",
        "payment_not_found": "Payment method not found",
        "authorization_expired": "Payment authorization has expired",
        "authorization_not_found": "Payment authorization not found",
        "fraud_detected": "Transaction flagged by fraud detection",
        "amount_too_large": "Payment amount exceeds limits",
        "amount_too_small": "Payment amount below minimum"
    }
    
    @classmethod
    def get_default_payment_id(cls) -> str:
        """
        Get the default payment method ID for demo purposes.
        
        Returns:
            Payment ID of the primary demo card
        """
        return "card_001"
    
    @classmethod
    def validate_amount(cls, amount: float) -> tuple[bool, str]:
        """
        Validate a payment amount against business rules.
        
        Args:
            amount: Payment amount to validate
            
        Returns:
            (is_valid, error_message)
        """
        amount_decimal = Decimal(str(amount))
        
        if amount_decimal < cls.MIN_AUTHORIZATION_AMOUNT:
            return False, cls.ERROR_MESSAGES["amount_too_small"]
        
        if amount_decimal > cls.MAX_AUTHORIZATION_AMOUNT:
            return False, cls.ERROR_MESSAGES["amount_too_large"]
        
        # Check for negative amounts
        if amount_decimal <= 0:
            return False, cls.ERROR_MESSAGES["invalid_amount"]
        
        return True, ""
    
    @classmethod
    def validate_card_expiry(cls, month: int, year: int) -> bool:
        """
        Validate if a card expiry date is still valid.
        
        Args:
            month: Expiry month (1-12)
            year: Expiry year (YYYY)
            
        Returns:
            True if card is not expired
        """
        from datetime import datetime
        
        try:
            # Cards expire at the end of the expiry month
            current_date = datetime.now()
            expiry_date = datetime(year, month, 1)
            
            # Add one month to get end of expiry month
            if month == 12:
                expiry_date = datetime(year + 1, 1, 1)
            else:
                expiry_date = datetime(year, month + 1, 1)
            
            return current_date < expiry_date
            
        except (ValueError, TypeError):
            return False
    
    @classmethod
    def validate_cvv(cls, cvv: str) -> bool:
        """
        Validate CVV format.
        
        Args:
            cvv: CVV code to validate
            
        Returns:
            True if CVV format is valid
        """
        if not cvv or not isinstance(cvv, str):
            return False
        
        # Remove any spaces or special characters
        clean_cvv = ''.join(c for c in cvv if c.isdigit())
        
        return len(clean_cvv) == cls.CVV_LENGTH
    
    @classmethod
    def is_suspicious_transaction(cls, amount: float, payment_method: dict = None) -> tuple[bool, str]:
        """
        Basic fraud detection for suspicious transactions.
        
        Args:
            amount: Transaction amount
            payment_method: Payment method details (optional)
            
        Returns:
            (is_suspicious, reason)
        """
        amount_decimal = Decimal(str(amount))
        
        # Check for unusually large amounts
        if amount_decimal >= cls.SUSPICIOUS_AMOUNT_THRESHOLD:
            return True, f"Large transaction amount: {amount}"
        
        # Check payment method status (if provided)
        if payment_method:
            if not payment_method.get("is_active", True):
                return True, "Inactive payment method"
            
            # Check if card is expired
            month = payment_method.get("expiry_month")
            year = payment_method.get("expiry_year")
            if month and year and not cls.validate_card_expiry(month, year):
                return True, "Expired payment card"
        
        return False, ""
    
    @classmethod
    def format_currency(cls, amount: float) -> str:
        """
        Format currency amounts for display.
        
        Args:
            amount: Amount to format
            
        Returns:
            Formatted currency string
        """
        return f"${amount:.2f}"
    
    @classmethod
    def mask_card_number(cls, card_number: str) -> str:
        """
        Mask credit card number for secure display.
        
        Args:
            card_number: Full card number
            
        Returns:
            Masked card number (shows only last 4 digits)
        """
        if not card_number or len(card_number) < 4:
            return "**** **** **** ****"
        
        # Extract last 4 digits
        last_four = card_number[-4:]
        return f"**** **** **** {last_four}"
    
    @classmethod
    def validate_configuration(cls) -> List[str]:
        """
        Validate the service configuration for common issues.
        
        Returns:
            List of configuration errors (empty if valid)
        """
        errors = []
        
        # Validate timeout settings
        if cls.AUTHORIZATION_TIMEOUT_MINUTES <= 0:
            errors.append("Authorization timeout must be positive")
        
        # Validate amount limits
        if cls.MIN_AUTHORIZATION_AMOUNT <= 0:
            errors.append("Minimum authorization amount must be positive")
        
        if cls.MAX_AUTHORIZATION_AMOUNT <= cls.MIN_AUTHORIZATION_AMOUNT:
            errors.append("Maximum authorization amount must be greater than minimum")
        
        # Validate default payment methods
        for payment_id, payment_data in cls.DEFAULT_PAYMENT_METHODS.items():
            if not payment_data.get("payment_id"):
                errors.append(f"Payment method {payment_id} missing payment_id")
            
            if not payment_data.get("card_holder"):
                errors.append(f"Payment method {payment_id} missing card_holder")
            
            # Validate balance
            balance = payment_data.get("balance", 0)
            if balance < 0:
                errors.append(f"Payment method {payment_id} has negative balance")
        
        # Validate service settings
        if not cls.SERVICE_NAME:
            errors.append("Service name cannot be empty")
        
        if cls.SERVICE_PORT <= 0 or cls.SERVICE_PORT > 65535:
            errors.append("Service port must be between 1 and 65535")
        
        return errors
    
    @classmethod
    def get_authorization_timeout_delta(cls) -> timedelta:
        """
        Get authorization timeout as timedelta object.
        
        Returns:
            Timedelta representing authorization timeout
        """
        return timedelta(minutes=cls.AUTHORIZATION_TIMEOUT_MINUTES)


# Create global configuration instance
PaymentConfig = PaymentServiceConfig()

# Configuration validation on import
_config_errors = PaymentConfig.validate_configuration()
if _config_errors:
    import warnings
    warnings.warn(f"Payment service configuration issues: {_config_errors}")
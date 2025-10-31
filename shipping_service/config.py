"""
Shipping Service Configuration

This module contains all configuration settings for the shipping service,
including business rules, shipping option definitions, delivery parameters,
and service settings.

Key Configuration Areas:
- Service connection settings
- Shipping option definitions and pricing
- Delivery time window settings
- Capacity and availability rules
- Demo shipping data setup
- Geographic and logistics parameters

The configuration follows the principle of centralized settings management,
making it easy to adjust business rules and delivery logistics.
"""

from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class ShippingServiceConfig:
    """
    Central configuration class for the Shipping Service.
    
    This class contains all the configurable parameters that control
    the behavior of the shipping service, including delivery options,
    capacity limits, timing rules, and service settings.
    """
    
    # === Service Connection Settings ===
    SERVICE_NAME: str = "shipping"
    SERVICE_PORT: int = 8083
    PARTICIPANT_ID: str = "shipping"
    
    # === Shipping Reservation Settings ===
    RESERVATION_TIMEOUT_MINUTES: int = 10  # How long shipping reservations are held
    MAX_DAILY_DELIVERIES: int = 100  # Maximum deliveries per day
    MIN_DELIVERY_LEAD_TIME_HOURS: int = 2  # Minimum time before delivery
    
    # === Business Rules ===
    ALLOW_WEEKEND_DELIVERY: bool = True  # Deliver on weekends
    ALLOW_SAME_DAY_DELIVERY: bool = True  # Same-day delivery option
    REQUIRE_ADDRESS_VALIDATION: bool = True  # Validate shipping addresses
    ENABLE_RUSH_DELIVERY: bool = True  # Premium rush delivery
    
    # === Delivery Time Windows ===
    DELIVERY_START_HOUR: int = 9   # Earliest delivery time (9 AM)
    DELIVERY_END_HOUR: int = 18    # Latest delivery time (6 PM)
    LUNCH_BREAK_START: int = 12    # Lunch break start (no delivery)
    LUNCH_BREAK_END: int = 13      # Lunch break end
    
    # === Demo Shipping Options Configuration ===
    # In a real system, these would come from logistics providers
    DEFAULT_SHIPPING_OPTIONS = {
        "standard": {
            "shipping_id": "standard",
            "name": "Standard Delivery",
            "description": "Regular delivery within 3-5 business days",
            "cost": 9.99,
            "estimated_days": 4,
            "is_available": True,
            "max_daily_capacity": 50,
            "current_bookings": 0
        },
        "express": {
            "shipping_id": "express",
            "name": "Express Delivery",
            "description": "Fast delivery within 1-2 business days",
            "cost": 19.99,
            "estimated_days": 1,
            "is_available": True,
            "max_daily_capacity": 20,
            "current_bookings": 0
        },
        "overnight": {
            "shipping_id": "overnight",
            "name": "Overnight Delivery",
            "description": "Next business day delivery",
            "cost": 39.99,
            "estimated_days": 1,
            "is_available": True,
            "max_daily_capacity": 10,
            "current_bookings": 0
        },
        "same_day": {
            "shipping_id": "same_day",
            "name": "Same Day Delivery",
            "description": "Delivery within 4-6 hours (local areas only)",
            "cost": 29.99,
            "estimated_days": 0,
            "is_available": True,
            "max_daily_capacity": 5,
            "current_bookings": 0
        },
        "economy": {
            "shipping_id": "economy",
            "name": "Economy Delivery",
            "description": "Budget delivery within 7-10 business days",
            "cost": 4.99,
            "estimated_days": 8,
            "is_available": True,
            "max_daily_capacity": 100,
            "current_bookings": 0
        },
        "premium": {
            "shipping_id": "premium",
            "name": "Premium Delivery",
            "description": "White-glove delivery service with tracking",
            "cost": 59.99,
            "estimated_days": 2,
            "is_available": False,  # Currently unavailable
            "max_daily_capacity": 3,
            "current_bookings": 0
        }
    }
    
    # === Address Validation Rules ===
    REQUIRED_ADDRESS_FIELDS = ["street", "city", "state", "zip_code"]
    MAX_ADDRESS_LENGTH = 200
    SUPPORTED_STATES = {
        "CA": "California",
        "NY": "New York", 
        "TX": "Texas",
        "FL": "Florida",
        "WA": "Washington",
        "OR": "Oregon",
        "NV": "Nevada",
        "AZ": "Arizona"
    }
    
    # === Delivery Capacity Rules ===
    PEAK_SEASON_MULTIPLIER = 0.7  # Reduce capacity during peak season
    WEEKEND_CAPACITY_MULTIPLIER = 0.5  # Reduced weekend capacity
    HOLIDAY_BLACKOUT_DAYS = [
        "12-25",  # Christmas
        "01-01",  # New Year
        "07-04",  # Independence Day
        "11-23",  # Thanksgiving (varies but using fixed date for demo)
    ]
    
    # === Error Messages ===
    ERROR_MESSAGES = {
        "shipping_not_found": "Shipping option not found",
        "shipping_unavailable": "Shipping option is currently unavailable",
        "insufficient_capacity": "No delivery capacity available for selected date",
        "invalid_address": "Invalid or incomplete shipping address",
        "address_not_serviceable": "Delivery not available to this address",
        "lead_time_violation": "Insufficient lead time for delivery",
        "reservation_not_found": "Shipping reservation not found",
        "reservation_expired": "Shipping reservation has expired",
        "weekend_not_allowed": "Weekend delivery not available for this service",
        "holiday_blackout": "Delivery not available on holidays",
        "outside_delivery_window": "Delivery requested outside service hours"
    }
    
    @classmethod
    def get_default_shipping_id(cls) -> str:
        """
        Get the default shipping option ID for demo purposes.
        
        Returns:
            Shipping ID of the standard shipping option
        """
        return "standard"
    
    @classmethod
    def get_delivery_date(cls, shipping_option: dict, order_date: datetime = None) -> datetime:
        """
        Calculate expected delivery date for a shipping option.
        
        Args:
            shipping_option: Shipping option configuration
            order_date: When the order was placed (defaults to now)
            
        Returns:
            Expected delivery date
        """
        if order_date is None:
            order_date = datetime.now()
        
        estimated_days = shipping_option.get("estimated_days", 3)
        
        # Add estimated days
        delivery_date = order_date + timedelta(days=estimated_days)
        
        # Skip weekends if weekend delivery not allowed
        if not cls.ALLOW_WEEKEND_DELIVERY:
            while delivery_date.weekday() >= 5:  # Saturday = 5, Sunday = 6
                delivery_date += timedelta(days=1)
        
        # Skip holidays
        for holiday in cls.HOLIDAY_BLACKOUT_DAYS:
            month, day = map(int, holiday.split("-"))
            holiday_date = datetime(delivery_date.year, month, day)
            if delivery_date.date() == holiday_date.date():
                delivery_date += timedelta(days=1)
        
        # Set delivery time within service window
        delivery_date = delivery_date.replace(
            hour=cls.DELIVERY_START_HOUR,
            minute=0,
            second=0,
            microsecond=0
        )
        
        return delivery_date
    
    @classmethod
    def validate_address(cls, address: dict) -> Tuple[bool, str]:
        """
        Validate a shipping address.
        
        Args:
            address: Address dictionary to validate
            
        Returns:
            (is_valid, error_message)
        """
        # Check required fields
        for field in cls.REQUIRED_ADDRESS_FIELDS:
            if not address.get(field):
                return False, f"Missing required field: {field}"
        
        # Check address length
        full_address = " ".join(str(address.get(field, "")) for field in cls.REQUIRED_ADDRESS_FIELDS)
        if len(full_address) > cls.MAX_ADDRESS_LENGTH:
            return False, f"Address too long (max {cls.MAX_ADDRESS_LENGTH} characters)"
        
        # Check state (simplified validation)
        state = address.get("state", "").upper()
        if state not in cls.SUPPORTED_STATES:
            return False, f"Delivery not available to state: {state}"
        
        # Check ZIP code format (simplified)
        zip_code = address.get("zip_code", "")
        if not zip_code or len(zip_code) < 5:
            return False, "Invalid ZIP code format"
        
        return True, ""
    
    @classmethod
    def is_serviceable_address(cls, address: dict) -> Tuple[bool, str]:
        """
        Check if an address is within our delivery service area.
        
        Args:
            address: Address dictionary to check
            
        Returns:
            (is_serviceable, reason)
        """
        # Basic validation first
        is_valid, error = cls.validate_address(address)
        if not is_valid:
            return False, error
        
        state = address.get("state", "").upper()
        zip_code = address.get("zip_code", "")
        
        # Check if state is supported
        if state not in cls.SUPPORTED_STATES:
            return False, cls.ERROR_MESSAGES["address_not_serviceable"]
        
        # Simple ZIP code range check (demo purposes)
        # In reality, this would be a complex geographic lookup
        if state == "CA" and not zip_code.startswith(("9", "8")):
            return False, "Delivery not available to this area of California"
        
        return True, ""
    
    @classmethod
    def can_deliver_on_date(cls, target_date: datetime) -> Tuple[bool, str]:
        """
        Check if delivery is possible on a specific date.
        
        Args:
            target_date: Requested delivery date
            
        Returns:
            (can_deliver, reason)
        """
        # Check lead time
        min_lead_time = timedelta(hours=cls.MIN_DELIVERY_LEAD_TIME_HOURS)
        if target_date < datetime.now() + min_lead_time:
            return False, cls.ERROR_MESSAGES["lead_time_violation"]
        
        # Check weekend delivery
        if not cls.ALLOW_WEEKEND_DELIVERY and target_date.weekday() >= 5:
            return False, cls.ERROR_MESSAGES["weekend_not_allowed"]
        
        # Check holidays
        for holiday in cls.HOLIDAY_BLACKOUT_DAYS:
            month, day = map(int, holiday.split("-"))
            holiday_date = datetime(target_date.year, month, day)
            if target_date.date() == holiday_date.date():
                return False, cls.ERROR_MESSAGES["holiday_blackout"]
        
        # Check delivery hours
        if target_date.hour < cls.DELIVERY_START_HOUR or target_date.hour >= cls.DELIVERY_END_HOUR:
            return False, cls.ERROR_MESSAGES["outside_delivery_window"]
        
        # Check lunch break
        if cls.LUNCH_BREAK_START <= target_date.hour < cls.LUNCH_BREAK_END:
            return False, "Delivery not available during lunch break"
        
        return True, ""
    
    @classmethod
    def calculate_available_capacity(cls, shipping_option: dict, target_date: datetime = None) -> int:
        """
        Calculate available delivery capacity for a shipping option.
        
        Args:
            shipping_option: Shipping option configuration
            target_date: Target delivery date (defaults to tomorrow)
            
        Returns:
            Available capacity (number of deliveries possible)
        """
        if target_date is None:
            target_date = datetime.now() + timedelta(days=1)
        
        base_capacity = shipping_option.get("max_daily_capacity", 10)
        current_bookings = shipping_option.get("current_bookings", 0)
        
        # Apply weekend multiplier
        if target_date.weekday() >= 5 and cls.ALLOW_WEEKEND_DELIVERY:
            base_capacity = int(base_capacity * cls.WEEKEND_CAPACITY_MULTIPLIER)
        
        # Apply peak season multiplier (simplified - check if December)
        if target_date.month == 12:
            base_capacity = int(base_capacity * cls.PEAK_SEASON_MULTIPLIER)
        
        available = max(0, base_capacity - current_bookings)
        return available
    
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
    def format_delivery_estimate(cls, shipping_option: dict) -> str:
        """
        Format delivery time estimate for display.
        
        Args:
            shipping_option: Shipping option configuration
            
        Returns:
            Human-readable delivery estimate
        """
        estimated_days = shipping_option.get("estimated_days", 3)
        
        if estimated_days == 0:
            return "Same day"
        elif estimated_days == 1:
            return "Next business day"
        elif estimated_days <= 3:
            return f"{estimated_days} business days"
        else:
            return f"{estimated_days}-{estimated_days + 2} business days"
    
    @classmethod
    def validate_configuration(cls) -> List[str]:
        """
        Validate the service configuration for common issues.
        
        Returns:
            List of configuration errors (empty if valid)
        """
        errors = []
        
        # Validate timeout settings
        if cls.RESERVATION_TIMEOUT_MINUTES <= 0:
            errors.append("Reservation timeout must be positive")
        
        # Validate delivery hours
        if cls.DELIVERY_START_HOUR >= cls.DELIVERY_END_HOUR:
            errors.append("Delivery start hour must be before end hour")
        
        if cls.DELIVERY_START_HOUR < 0 or cls.DELIVERY_END_HOUR > 24:
            errors.append("Delivery hours must be between 0 and 24")
        
        # Validate lunch break
        if cls.LUNCH_BREAK_START >= cls.LUNCH_BREAK_END:
            errors.append("Lunch break start must be before end")
        
        # Validate capacity limits
        if cls.MAX_DAILY_DELIVERIES <= 0:
            errors.append("Maximum daily deliveries must be positive")
        
        # Validate default shipping options
        for shipping_id, shipping_data in cls.DEFAULT_SHIPPING_OPTIONS.items():
            if not shipping_data.get("shipping_id"):
                errors.append(f"Shipping option {shipping_id} missing shipping_id")
            
            if shipping_data.get("cost", 0) < 0:
                errors.append(f"Shipping option {shipping_id} has negative cost")
            
            if shipping_data.get("estimated_days", 0) < 0:
                errors.append(f"Shipping option {shipping_id} has negative estimated days")
            
            if shipping_data.get("max_daily_capacity", 0) <= 0:
                errors.append(f"Shipping option {shipping_id} has invalid capacity")
        
        # Validate service settings
        if not cls.SERVICE_NAME:
            errors.append("Service name cannot be empty")
        
        if cls.SERVICE_PORT <= 0 or cls.SERVICE_PORT > 65535:
            errors.append("Service port must be between 1 and 65535")
        
        return errors
    
    @classmethod
    def get_reservation_timeout_delta(cls) -> timedelta:
        """
        Get reservation timeout as timedelta object.
        
        Returns:
            Timedelta representing reservation timeout
        """
        return timedelta(minutes=cls.RESERVATION_TIMEOUT_MINUTES)


# Create global configuration instance
ShippingConfig = ShippingServiceConfig()

# Configuration validation on import
_config_errors = ShippingConfig.validate_configuration()
if _config_errors:
    import warnings
    warnings.warn(f"Shipping service configuration issues: {_config_errors}")
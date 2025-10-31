"""
Shipping Business Logic

This module contains the core business logic for shipping management,
including shipping option management, reservation handling, and
delivery scheduling operations.

Key Components:
- ShippingReservation: Represents a temporary shipping slot hold
- ShippingManager: Core business logic for shipping operations
- Shipping validation and capacity checking
- Reservation lifecycle management

Business Rules:
1. Reservations are temporary holds on delivery capacity
2. Reservations must be confirmed or released within timeout period
3. Only valid, available shipping options can be used
4. All addresses must pass validation and serviceability checks
5. Delivery dates must respect lead times and business rules
6. Shipping operations are logged for audit trails
"""

from datetime import datetime, timedelta
from typing import Dict, Optional, List, Tuple
from dataclasses import dataclass
import logging

# Import shared models
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import ShippingOption
from shared.utils import setup_logging

from config import ShippingConfig


@dataclass
class ShippingReservation:
    """
    Represents a shipping reservation (temporary hold on delivery capacity).
    
    In real shipping management, this would represent a reserved delivery
    slot with a logistics provider. The reservation holds capacity but
    doesn't create an actual booking until confirmed.
    
    Attributes:
        transaction_id: 2PC transaction ID this reservation belongs to
        shipping_id: Shipping option that was reserved
        address: Delivery address for the reservation
        delivery_date: Expected delivery date
        reserved_at: When the reservation was created
        expires_at: When the reservation expires (auto-release)
        tracking_reference: Reference number from shipping provider (simulated)
    """
    transaction_id: str
    shipping_id: str
    address: str
    delivery_date: datetime
    reserved_at: datetime
    expires_at: datetime
    tracking_reference: str = None
    
    def __post_init__(self):
        """Generate a simulated tracking reference."""
        if not self.tracking_reference:
            # Simulate a shipping provider reference number
            import uuid
            self.tracking_reference = f"SHIP_{uuid.uuid4().hex[:8].upper()}"
    
    def is_expired(self) -> bool:
        """Check if this reservation has expired."""
        return datetime.now() > self.expires_at
    
    def time_remaining(self) -> timedelta:
        """Get time remaining until expiration."""
        return max(self.expires_at - datetime.now(), timedelta(0))


class ShippingManager:
    """
    Core shipping management business logic.
    
    This class handles all shipping-related business operations:
    - Shipping option management
    - Delivery capacity management
    - Shipping reservations (temporary holds)
    - Shipping confirmations (actual bookings)
    - Address validation and serviceability
    - Delivery scheduling and logistics
    
    In a production system, this would integrate with real shipping
    providers like FedEx, UPS, DHL, or local courier services.
    """
    
    def __init__(self):
        """Initialize the shipping manager with demo data."""
        self.logger = setup_logging("shipping-manager")
        
        # Initialize shipping options from configuration
        self.shipping_options: Dict[str, ShippingOption] = {}
        self._initialize_shipping_options()
        
        # Active shipping reservations (transaction_id -> reservation)
        self.reservations: Dict[str, ShippingReservation] = {}
        
        # Delivery schedule tracking (date -> count of deliveries)
        self.delivery_schedule: Dict[str, int] = {}
        
        # Transaction history for monitoring/auditing
        self.transaction_history: List[dict] = []
        
        self.logger.info(f"Shipping manager initialized with {len(self.shipping_options)} shipping options")
    
    def _initialize_shipping_options(self):
        """
        Initialize demo shipping options from configuration.
        
        In a production system, shipping options would be:
        1. Retrieved from shipping provider APIs
        2. Updated with real-time pricing and availability
        3. Customized based on customer location and preferences
        4. Integrated with inventory and fulfillment systems
        """
        for shipping_id, shipping_data in ShippingConfig.DEFAULT_SHIPPING_OPTIONS.items():
            shipping_option = ShippingOption(
                shipping_id=shipping_data["shipping_id"],
                name=shipping_data["name"],
                description=shipping_data["description"],
                cost=shipping_data["cost"],
                estimated_days=shipping_data["estimated_days"],
                is_available=shipping_data["is_available"]
            )
            self.shipping_options[shipping_id] = shipping_option
            
            self.logger.debug(f"Loaded shipping option: {shipping_id} ({shipping_data['name']})")
    
    def get_shipping_option(self, shipping_id: str = None) -> Optional[ShippingOption]:
        """
        Get a shipping option by ID.
        
        Args:
            shipping_id: Shipping option ID (uses default if None)
            
        Returns:
            ShippingOption object or None if not found
        """
        if shipping_id is None:
            shipping_id = ShippingConfig.get_default_shipping_id()
        
        return self.shipping_options.get(shipping_id)
    
    def get_all_shipping_options(self) -> List[ShippingOption]:
        """
        Get all shipping options.
        
        Returns:
            List of all shipping options
        """
        return list(self.shipping_options.values())
    
    def get_available_shipping_options(self, address: dict = None, target_date: datetime = None) -> List[ShippingOption]:
        """
        Get shipping options available for a specific address and date.
        
        Args:
            address: Delivery address (optional)
            target_date: Target delivery date (optional)
            
        Returns:
            List of available shipping options
        """
        available_options = []
        
        for shipping_option in self.shipping_options.values():
            # Check basic availability
            if not shipping_option.is_available:
                continue
            
            # Check address serviceability if provided
            if address:
                is_serviceable, _ = ShippingConfig.is_serviceable_address(address)
                if not is_serviceable:
                    continue
            
            # Check delivery date constraints if provided
            if target_date:
                can_deliver, _ = ShippingConfig.can_deliver_on_date(target_date)
                if not can_deliver:
                    continue
            
            # Check capacity
            config_data = ShippingConfig.DEFAULT_SHIPPING_OPTIONS[shipping_option.shipping_id]
            available_capacity = ShippingConfig.calculate_available_capacity(config_data, target_date)
            if available_capacity <= 0:
                continue
            
            available_options.append(shipping_option)
        
        return available_options
    
    def validate_shipping_request(self, shipping_id: str, address: dict, target_date: datetime = None) -> Tuple[bool, str]:
        """
        Validate a shipping request against business rules.
        
        Args:
            shipping_id: Shipping option to validate
            address: Delivery address
            target_date: Requested delivery date (optional)
            
        Returns:
            (is_valid, error_message)
        """
        # Check if shipping option exists
        shipping_option = self.get_shipping_option(shipping_id)
        if not shipping_option:
            return False, ShippingConfig.ERROR_MESSAGES["shipping_not_found"]
        
        # Check if shipping option is available
        if not shipping_option.is_available:
            return False, ShippingConfig.ERROR_MESSAGES["shipping_unavailable"]
        
        # Validate address
        is_valid_address, address_error = ShippingConfig.validate_address(address)
        if not is_valid_address:
            return False, f"Address validation failed: {address_error}"
        
        # Check serviceability
        is_serviceable, service_error = ShippingConfig.is_serviceable_address(address)
        if not is_serviceable:
            return False, service_error
        
        # Calculate expected delivery date if not provided
        if target_date is None:
            config_data = ShippingConfig.DEFAULT_SHIPPING_OPTIONS[shipping_id]
            target_date = ShippingConfig.get_delivery_date(config_data)
        
        # Check delivery date constraints
        can_deliver, delivery_error = ShippingConfig.can_deliver_on_date(target_date)
        if not can_deliver:
            return False, delivery_error
        
        # Check capacity
        config_data = ShippingConfig.DEFAULT_SHIPPING_OPTIONS[shipping_id]
        available_capacity = ShippingConfig.calculate_available_capacity(config_data, target_date)
        if available_capacity <= 0:
            return False, ShippingConfig.ERROR_MESSAGES["insufficient_capacity"]
        
        return True, ""
    
    def can_reserve_shipping(self, shipping_id: str, address: dict, target_date: datetime = None) -> Tuple[bool, str]:
        """
        Check if a shipping reservation can be created.
        
        This performs all the business rule checks before creating
        a shipping reservation during the 2PC prepare phase.
        
        Args:
            shipping_id: Shipping option to reserve
            address: Delivery address
            target_date: Requested delivery date
            
        Returns:
            (can_reserve, reason)
        """
        return self.validate_shipping_request(shipping_id, address, target_date)
    
    def create_reservation(self, transaction_id: str, shipping_id: str, address: dict, target_date: datetime = None) -> Tuple[bool, str]:
        """
        Create a shipping reservation for the 2PC prepare phase.
        
        This creates a temporary hold on shipping capacity without
        actually booking the delivery. The reservation can later be
        confirmed (booked) or released (cancelled) based on the 2PC outcome.
        
        Args:
            transaction_id: 2PC transaction ID
            shipping_id: Shipping option to reserve
            address: Delivery address
            target_date: Requested delivery date
            
        Returns:
            (success, message)
        """
        # Check if we can reserve
        can_reserve, reason = self.can_reserve_shipping(shipping_id, address, target_date)
        if not can_reserve:
            self.logger.warning(f"Shipping reservation declined for TXN-{transaction_id[-8:]}: {reason}")
            return False, reason
        
        # Get shipping option and calculate delivery date
        shipping_option = self.get_shipping_option(shipping_id)
        if target_date is None:
            config_data = ShippingConfig.DEFAULT_SHIPPING_OPTIONS[shipping_id]
            target_date = ShippingConfig.get_delivery_date(config_data)
        
        # Create reservation
        reservation = ShippingReservation(
            transaction_id=transaction_id,
            shipping_id=shipping_id,
            address=str(address),  # Simplified address storage
            delivery_date=target_date,
            reserved_at=datetime.now(),
            expires_at=datetime.now() + ShippingConfig.get_reservation_timeout_delta()
        )
        
        # Store reservation
        self.reservations[transaction_id] = reservation
        
        # Update capacity tracking
        date_key = target_date.strftime("%Y-%m-%d")
        self.delivery_schedule[date_key] = self.delivery_schedule.get(date_key, 0) + 1
        
        # Update shipping option booking count
        config_data = ShippingConfig.DEFAULT_SHIPPING_OPTIONS[shipping_id]
        config_data["current_bookings"] = config_data.get("current_bookings", 0) + 1
        
        # Log transaction
        self._log_transaction("RESERVE", transaction_id, shipping_id, address, True)
        
        self.logger.info(
            f"✅ Shipping reserved: TXN-{transaction_id[-8:]} | "
            f"Option: {shipping_option.name} | "
            f"Delivery: {target_date.strftime('%Y-%m-%d %H:%M')} | "
            f"Ref: {reservation.tracking_reference}"
        )
        
        return True, f"Reserved {shipping_option.name} for delivery on {target_date.strftime('%Y-%m-%d')}"
    
    def confirm_reservation(self, transaction_id: str) -> Tuple[bool, str]:
        """
        Confirm a shipping reservation (create actual booking).
        
        This converts a temporary reservation into a real shipping booking,
        making the delivery arrangement permanent.
        
        Args:
            transaction_id: Transaction ID to confirm
            
        Returns:
            (success, message)
        """
        # Find reservation
        reservation = self.reservations.get(transaction_id)
        if not reservation:
            self.logger.warning(f"No reservation found for confirmation: TXN-{transaction_id[-8:]}")
            return False, ShippingConfig.ERROR_MESSAGES["reservation_not_found"]
        
        # Check if reservation has expired
        if reservation.is_expired():
            self.logger.warning(f"Reservation expired for confirmation: TXN-{transaction_id[-8:]}")
            # Clean up expired reservation
            self._cleanup_reservation(transaction_id)
            return False, ShippingConfig.ERROR_MESSAGES["reservation_expired"]
        
        # Get shipping option
        shipping_option = self.get_shipping_option(reservation.shipping_id)
        if not shipping_option:
            self.logger.error(f"Shipping option not found during confirmation: {reservation.shipping_id}")
            return False, ShippingConfig.ERROR_MESSAGES["shipping_not_found"]
        
        # Confirm the booking (in real system, this would create actual shipping label/booking)
        # For demo purposes, we just log the confirmation
        
        # Log successful confirmation
        self._log_transaction("CONFIRM", transaction_id, reservation.shipping_id, reservation.address, True)
        
        self.logger.info(
            f"📦 Shipping confirmed: TXN-{transaction_id[-8:]} | "
            f"Option: {shipping_option.name} | "
            f"Delivery: {reservation.delivery_date.strftime('%Y-%m-%d %H:%M')} | "
            f"Ref: {reservation.tracking_reference}"
        )
        
        # Remove reservation (now it's a confirmed booking)
        del self.reservations[transaction_id]
        
        return True, f"Shipping confirmed: {shipping_option.name} on {reservation.delivery_date.strftime('%Y-%m-%d')} (Ref: {reservation.tracking_reference})"
    
    def release_reservation(self, transaction_id: str) -> Tuple[bool, str]:
        """
        Release a shipping reservation (cancel the hold).
        
        This cancels a temporary reservation without creating a booking,
        making the shipping capacity available again.
        
        Args:
            transaction_id: Transaction ID to release
            
        Returns:
            (success, message)
        """
        reservation = self.reservations.get(transaction_id)
        if not reservation:
            # Not finding a reservation to release is OK (idempotent operation)
            self.logger.info(f"No reservation found for release: TXN-{transaction_id[-8:]} (already released?)")
            return True, "Shipping reservation already released or not found"
        
        # Log the release
        self._log_transaction("RELEASE", transaction_id, reservation.shipping_id, reservation.address, True)
        
        self.logger.info(
            f"🔓 Shipping reservation released: TXN-{transaction_id[-8:]} | "
            f"Option: {reservation.shipping_id} | "
            f"Ref: {reservation.tracking_reference}"
        )
        
        # Clean up the reservation
        self._cleanup_reservation(transaction_id)
        
        return True, f"Shipping reservation released: {reservation.tracking_reference}"
    
    def _cleanup_reservation(self, transaction_id: str):
        """
        Clean up a reservation and update capacity tracking.
        
        Args:
            transaction_id: Transaction ID to clean up
        """
        reservation = self.reservations.get(transaction_id)
        if not reservation:
            return
        
        # Update delivery schedule
        date_key = reservation.delivery_date.strftime("%Y-%m-%d")
        if date_key in self.delivery_schedule:
            self.delivery_schedule[date_key] = max(0, self.delivery_schedule[date_key] - 1)
            if self.delivery_schedule[date_key] == 0:
                del self.delivery_schedule[date_key]
        
        # Update shipping option booking count
        if reservation.shipping_id in ShippingConfig.DEFAULT_SHIPPING_OPTIONS:
            config_data = ShippingConfig.DEFAULT_SHIPPING_OPTIONS[reservation.shipping_id]
            config_data["current_bookings"] = max(0, config_data.get("current_bookings", 0) - 1)
        
        # Remove reservation
        del self.reservations[transaction_id]
    
    def cleanup_expired_reservations(self) -> int:
        """
        Clean up expired shipping reservations.
        
        This should be called periodically to prevent resource leaks
        from reservations that were never confirmed or released.
        
        Returns:
            Number of expired reservations cleaned up
        """
        current_time = datetime.now()
        expired_reservations = []
        
        for transaction_id, reservation in self.reservations.items():
            if reservation.is_expired():
                expired_reservations.append(transaction_id)
        
        # Clean up expired reservations
        for transaction_id in expired_reservations:
            reservation = self.reservations[transaction_id]
            self.logger.warning(
                f"🕐 Cleaning up expired reservation: TXN-{transaction_id[-8:]} | "
                f"Option: {reservation.shipping_id} | "
                f"Expired {reservation.time_remaining()} ago"
            )
            
            # Log the cleanup
            self._log_transaction("EXPIRE", transaction_id, reservation.shipping_id, reservation.address, True, "Reservation expired")
            
            self._cleanup_reservation(transaction_id)
        
        if expired_reservations:
            self.logger.info(f"Cleaned up {len(expired_reservations)} expired reservations")
        
        return len(expired_reservations)
    
    def get_shipping_summary(self) -> dict:
        """
        Get comprehensive shipping system summary and metrics.
        
        Returns:
            Dictionary with shipping system status and metrics
        """
        active_reservations = []
        total_reserved_capacity = 0
        
        for transaction_id, reservation in self.reservations.items():
            reservation_info = {
                "transaction_id": transaction_id,
                "shipping_id": reservation.shipping_id,
                "delivery_date": reservation.delivery_date.isoformat(),
                "reserved_at": reservation.reserved_at.isoformat(),
                "expires_at": reservation.expires_at.isoformat(),
                "tracking_reference": reservation.tracking_reference,
                "is_expired": reservation.is_expired(),
                "time_remaining_seconds": int(reservation.time_remaining().total_seconds())
            }
            active_reservations.append(reservation_info)
            total_reserved_capacity += 1
        
        # Calculate shipping option statistics
        shipping_option_stats = []
        for shipping_option in self.shipping_options.values():
            config_data = ShippingConfig.DEFAULT_SHIPPING_OPTIONS[shipping_option.shipping_id]
            
            # Calculate reserved capacity for this option
            reserved_for_option = sum(
                1 for reservation in self.reservations.values()
                if reservation.shipping_id == shipping_option.shipping_id
            )
            
            max_capacity = config_data.get("max_daily_capacity", 10)
            available_capacity = ShippingConfig.calculate_available_capacity(config_data)
            
            stats = {
                "shipping_id": shipping_option.shipping_id,
                "name": shipping_option.name,
                "cost": shipping_option.cost,
                "estimated_days": shipping_option.estimated_days,
                "max_daily_capacity": max_capacity,
                "current_reservations": reserved_for_option,
                "available_capacity": available_capacity,
                "utilization_percent": (reserved_for_option / max_capacity * 100) if max_capacity > 0 else 0,
                "is_available": shipping_option.is_available
            }
            shipping_option_stats.append(stats)
        
        return {
            "service_status": {
                "total_shipping_options": len(self.shipping_options),
                "available_shipping_options": len(self.get_available_shipping_options()),
                "active_reservations": len(self.reservations),
                "total_reserved_capacity": total_reserved_capacity,
                "reservation_timeout_minutes": ShippingConfig.RESERVATION_TIMEOUT_MINUTES
            },
            "active_reservations": active_reservations,
            "shipping_options": shipping_option_stats,
            "delivery_schedule": dict(self.delivery_schedule),
            "transaction_history_count": len(self.transaction_history),
            "recent_transactions": self.transaction_history[-10:] if self.transaction_history else []
        }
    
    def _log_transaction(self, operation: str, transaction_id: str, shipping_id: str, address: str, success: bool, message: str = ""):
        """
        Log transaction for audit trail.
        
        Args:
            operation: Type of operation (RESERVE, CONFIRM, RELEASE, EXPIRE)
            transaction_id: Transaction ID
            shipping_id: Shipping option used
            address: Delivery address
            success: Whether operation was successful
            message: Additional message
        """
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "operation": operation,
            "transaction_id": transaction_id,
            "shipping_id": shipping_id,
            "address": address,
            "success": success,
            "message": message
        }
        
        self.transaction_history.append(log_entry)
        
        # Keep only last 1000 transactions to prevent unbounded growth
        if len(self.transaction_history) > 1000:
            self.transaction_history = self.transaction_history[-1000:]
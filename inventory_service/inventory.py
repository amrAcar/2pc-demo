"""
Inventory Management Models and Business Logic

This module contains the core business logic for inventory management,
including stock tracking, reservations, and inventory operations.

Key Concepts:
- Available Stock = Total Stock - Reserved Stock
- Reservations are temporary locks during 2PC prepare phase
- Commits reduce actual stock, aborts release reservations
- Concurrent access protection through proper state management
"""

from datetime import datetime, timedelta
from typing import Dict, Optional, List, Tuple
from dataclasses import dataclass
from enum import Enum

from shared.models import Product, Reservation
from shared.utils import setup_logging

from config import InventoryConfig


class ReservationStatus(Enum):
    """Status of an inventory reservation."""
    ACTIVE = "ACTIVE"      # Reservation is active and holding stock
    COMMITTED = "COMMITTED"  # Reservation was committed (stock reduced)
    ABORTED = "ABORTED"    # Reservation was aborted (stock released)
    EXPIRED = "EXPIRED"    # Reservation timed out


@dataclass
class InventoryReservation:
    """
    Represents a temporary inventory reservation during 2PC prepare phase.
    
    Reservations are created when a participant votes YES during prepare phase.
    They hold inventory items temporarily until the coordinator decides to
    commit (reduce actual stock) or abort (release reservation).
    """
    transaction_id: str
    product_id: int
    quantity: int
    reserved_at: datetime
    expires_at: datetime
    status: ReservationStatus = ReservationStatus.ACTIVE
    committed_at: Optional[datetime] = None
    
    def is_expired(self) -> bool:
        """Check if this reservation has expired."""
        return datetime.now() > self.expires_at
    
    def is_active(self) -> bool:
        """Check if this reservation is currently active (holding stock)."""
        return self.status == ReservationStatus.ACTIVE and not self.is_expired()
    
    def commit(self):
        """Mark reservation as committed."""
        self.status = ReservationStatus.COMMITTED
        self.committed_at = datetime.now()
    
    def abort(self):
        """Mark reservation as aborted."""
        self.status = ReservationStatus.ABORTED
    
    def expire(self):
        """Mark reservation as expired."""
        self.status = ReservationStatus.EXPIRED


class InventoryManager:
    """
    Core inventory management system with 2PC support.
    
    This class manages:
    1. Product catalog and stock levels
    2. Temporary reservations during 2PC prepare phase
    3. Stock commits and rollbacks
    4. Concurrent access protection
    
    Key Operations:
    - check_availability(): Check if items can be reserved
    - create_reservation(): Reserve items during prepare phase
    - commit_reservation(): Reduce actual stock (commit phase)
    - abort_reservation(): Release reserved items (abort phase)
    """
    
    def __init__(self):
        """
        Initialize the inventory manager with the configured product catalog.
        """
        self.logger = setup_logging("inventory")
        
        # Product catalog (product_id -> Product)
        # In production, this would be backed by a database
        self.products: Dict[int, Product] = {}
        
        # Initialize products from configuration
        for product_id, product_config in InventoryConfig.INITIAL_PRODUCTS.items():
            # Create a copy to avoid modifying the configuration
            self.products[product_id] = Product(
                product_id=product_config.product_id,
                name=product_config.name,
                price=product_config.price,
                stock_quantity=product_config.stock_quantity
            )
        
        # Active reservations (transaction_id -> InventoryReservation)
        self.reservations: Dict[str, InventoryReservation] = {}
        
        # Track reservation history for debugging
        self.reservation_history: List[InventoryReservation] = []
        
        self.logger.info(f"Inventory manager initialized with {len(self.products)} products")
        
        # Log initial inventory state
        for product in self.products.values():
            self.logger.info(f"  Product {product.product_id}: {product.name} - {product.stock_quantity} units")
    
    def get_product(self, product_id: int) -> Optional[Product]:
        """
        Get product information by ID.
        
        Args:
            product_id: Product ID to look up
            
        Returns:
            Product object or None if not found
        """
        return self.products.get(product_id)
    
    def get_all_products(self) -> List[Product]:
        """
        Get all products in the catalog.
        
        Returns:
            List of all Product objects
        """
        return list(self.products.values())
    
    def get_available_quantity(self, product_id: int) -> int:
        """
        Get available quantity for a product (total stock - reserved).
        
        This is the key calculation for inventory management in a 2PC system:
        Available = Total Stock - Currently Reserved Stock
        
        Args:
            product_id: Product ID to check
            
        Returns:
            Available quantity (can be 0 if all stock is reserved)
        """
        product = self.products.get(product_id)
        if not product:
            return 0
        
        # Calculate total reserved quantity for this product
        reserved_quantity = 0
        for reservation in self.reservations.values():
            if (reservation.product_id == product_id and 
                reservation.is_active()):
                reserved_quantity += reservation.quantity
        
        # Available = Total - Reserved
        available = max(0, product.stock_quantity - reserved_quantity)
        
        return available
    
    def can_reserve(self, product_id: int, quantity: int) -> Tuple[bool, str]:
        """
        Check if a quantity of product can be reserved.
        
        This is called during the 2PC prepare phase to determine if the
        inventory service should vote YES or NO.
        
        Args:
            product_id: Product to check
            quantity: Quantity to reserve
            
        Returns:
            Tuple of (can_reserve: bool, reason: str)
        """
        # Validate inputs
        if quantity <= 0:
            return False, f"Invalid quantity: {quantity}"
        
        # Check if product exists
        product = self.products.get(product_id)
        if not product:
            return False, f"Product {product_id} not found in catalog"
        
        # Check available quantity
        available = self.get_available_quantity(product_id)
        if available < quantity:
            return False, f"Insufficient stock: need {quantity}, available {available}"
        
        # Check against maximum reservations limit
        if len(self.reservations) >= InventoryConfig.MAX_CONCURRENT_RESERVATIONS:
            return False, f"Maximum concurrent reservations ({InventoryConfig.MAX_CONCURRENT_RESERVATIONS}) exceeded"
        
        return True, f"Can reserve {quantity} units of {product.name}"
    
    def create_reservation(self, transaction_id: str, product_id: int, quantity: int) -> Tuple[bool, str]:
        """
        Create a reservation for the 2PC prepare phase.
        
        This method is called when the inventory service votes YES during
        the prepare phase. It creates a temporary reservation that locks
        the requested inventory until commit or abort.
        
        Args:
            transaction_id: Unique transaction ID
            product_id: Product to reserve
            quantity: Quantity to reserve
            
        Returns:
            Tuple of (success: bool, message: str)
        """
        # Check if we already have a reservation for this transaction
        if transaction_id in self.reservations:
            existing = self.reservations[transaction_id]
            return False, f"Reservation already exists for transaction {transaction_id}"
        
        # Validate the reservation request
        can_reserve, reason = self.can_reserve(product_id, quantity)
        if not can_reserve:
            return False, reason
        
        # Create the reservation
        reservation = InventoryReservation(
            transaction_id=transaction_id,
            product_id=product_id,
            quantity=quantity,
            reserved_at=datetime.now(),
            expires_at=datetime.now() + timedelta(minutes=InventoryConfig.RESERVATION_TIMEOUT_MINUTES)
        )
        
        # Store reservation
        self.reservations[transaction_id] = reservation
        self.reservation_history.append(reservation)
        
        # Log reservation creation
        product = self.products[product_id]
        self.logger.info(
            f"Created reservation: TXN-{transaction_id[-8:]} | "
            f"Product {product_id} ({product.name}) | "
            f"Quantity {quantity} | "
            f"Available after reservation: {self.get_available_quantity(product_id)}"
        )
        
        return True, f"Reserved {quantity} units of {product.name} for transaction {transaction_id[-8:]}"
    
    def commit_reservation(self, transaction_id: str) -> Tuple[bool, str]:
        """
        Commit a reservation (reduce actual stock).
        
        This method is called during the 2PC commit phase. It finalizes
        the reservation by actually reducing the product stock quantity.
        
        Args:
            transaction_id: Transaction ID to commit
            
        Returns:
            Tuple of (success: bool, message: str)
        """
        # Find the reservation
        reservation = self.reservations.get(transaction_id)
        if not reservation:
            return False, f"No reservation found for transaction {transaction_id}"
        
        # Check reservation status
        if not reservation.is_active():
            return False, f"Reservation for transaction {transaction_id} is not active (status: {reservation.status})"
        
        # Get product and verify stock
        product = self.products.get(reservation.product_id)
        if not product:
            return False, f"Product {reservation.product_id} not found"
        
        # Verify we still have enough stock
        # (In a highly concurrent system, stock could have been reduced by other commits)
        if product.stock_quantity < reservation.quantity:
            return False, f"Insufficient stock to commit: need {reservation.quantity}, have {product.stock_quantity}"
        
        # Commit the reservation: reduce actual stock
        old_stock = product.stock_quantity
        product.stock_quantity -= reservation.quantity
        
        # Mark reservation as committed
        reservation.commit()
        
        # Remove from active reservations (but keep in history)
        del self.reservations[transaction_id]
        
        # Log the commit
        self.logger.info(
            f"Committed reservation: TXN-{transaction_id[-8:]} | "
            f"Product {product.product_id} ({product.name}) | "
            f"Reduced stock: {old_stock} → {product.stock_quantity} (-{reservation.quantity})"
        )
        
        return True, f"Committed {reservation.quantity} units of {product.name}"
    
    def abort_reservation(self, transaction_id: str) -> Tuple[bool, str]:
        """
        Abort a reservation (release reserved items).
        
        This method is called during the 2PC abort phase. It releases
        the reservation without reducing actual stock.
        
        Args:
            transaction_id: Transaction ID to abort
            
        Returns:
            Tuple of (success: bool, message: str)
        """
        # Find the reservation
        reservation = self.reservations.get(transaction_id)
        if not reservation:
            # Not an error - reservation might have already been aborted or never existed
            self.logger.info(f"No reservation found for transaction {transaction_id} (already aborted?)")
            return True, f"No reservation to abort for transaction {transaction_id[-8:]}"
        
        # Get product info for logging
        product = self.products.get(reservation.product_id)
        product_name = product.name if product else f"Product {reservation.product_id}"
        
        # Mark reservation as aborted
        reservation.abort()
        
        # Remove from active reservations (but keep in history)
        del self.reservations[transaction_id]
        
        # Log the abort
        self.logger.info(
            f"Aborted reservation: TXN-{transaction_id[-8:]} | "
            f"Product {reservation.product_id} ({product_name}) | "
            f"Released {reservation.quantity} units | "
            f"Available after abort: {self.get_available_quantity(reservation.product_id)}"
        )
        
        return True, f"Aborted reservation for {reservation.quantity} units of {product_name}"
    
    def cleanup_expired_reservations(self) -> int:
        """
        Clean up expired reservations.
        
        This method should be called periodically to prevent resource leaks
        from reservations that were never committed or aborted.
        
        Returns:
            Number of reservations cleaned up
        """
        expired_transactions = []
        
        # Find expired reservations
        for transaction_id, reservation in self.reservations.items():
            if reservation.is_expired():
                expired_transactions.append(transaction_id)
        
        # Clean up expired reservations
        cleaned_count = 0
        for transaction_id in expired_transactions:
            reservation = self.reservations[transaction_id]
            
            # Mark as expired and remove
            reservation.expire()
            del self.reservations[transaction_id]
            
            cleaned_count += 1
            
            # Log cleanup
            product = self.products.get(reservation.product_id)
            product_name = product.name if product else f"Product {reservation.product_id}"
            
            self.logger.warning(
                f"Cleaned up expired reservation: TXN-{transaction_id[-8:]} | "
                f"Product {reservation.product_id} ({product_name}) | "
                f"Quantity {reservation.quantity} | "
                f"Expired at {reservation.expires_at}"
            )
        
        if cleaned_count > 0:
            self.logger.info(f"Cleaned up {cleaned_count} expired reservations")
        
        return cleaned_count
    
    def get_inventory_summary(self) -> Dict[str, any]:
        """
        Get a summary of current inventory state.
        
        This is useful for monitoring, debugging, and reporting.
        
        Returns:
            Dictionary with inventory statistics
        """
        total_products = len(self.products)
        total_stock = sum(p.stock_quantity for p in self.products.values())
        total_reserved = sum(r.quantity for r in self.reservations.values() if r.is_active())
        available_stock = total_stock - total_reserved
        
        # Product-level details
        product_details = []
        for product in self.products.values():
            available = self.get_available_quantity(product.product_id)
            reserved = product.stock_quantity - available
            
            product_details.append({
                "product_id": product.product_id,
                "name": product.name,
                "price": product.price,
                "total_stock": product.stock_quantity,
                "reserved_stock": reserved,
                "available_stock": available,
                "utilization_percent": round((reserved / product.stock_quantity * 100) if product.stock_quantity > 0 else 0, 1)
            })
        
        return {
            "summary": {
                "total_products": total_products,
                "total_stock_units": total_stock,
                "total_reserved_units": total_reserved,
                "total_available_units": available_stock,
                "active_reservations": len(self.reservations),
                "reservation_history_count": len(self.reservation_history),
                "overall_utilization_percent": round((total_reserved / total_stock * 100) if total_stock > 0 else 0, 1)
            },
            "products": product_details,
            "active_reservations": [
                {
                    "transaction_id": r.transaction_id,
                    "product_id": r.product_id,
                    "quantity": r.quantity,
                    "reserved_at": r.reserved_at.isoformat(),
                    "expires_at": r.expires_at.isoformat(),
                    "status": r.status.value
                }
                for r in self.reservations.values()
            ]
        }
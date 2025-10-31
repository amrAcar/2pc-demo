"""
Inventory Service Configuration

This module contains configuration settings for the inventory participant service.
It defines business logic parameters, 2PC behavior, and service settings.

Key Concepts:
- Inventory reservations vs committed stock reductions
- Reservation timeouts prevent indefinite resource locking
- Product catalog initialization and management
"""

from typing import Dict, List
from shared.models import Product, Config as SharedConfig


class InventoryConfig:
    """
    Configuration settings for the Inventory Service.
    
    This class centralizes all configuration parameters that affect
    inventory management and 2PC participation behavior.
    """
    
    # === Service Configuration ===
    
    # Port this service will listen on
    SERVICE_PORT = SharedConfig.INVENTORY_PORT
    
    # Service identification for 2PC protocol
    PARTICIPANT_ID = "inventory"
    PARTICIPANT_NAME = "Inventory Management Service"
    
    # === Reservation Management ===
    # These settings control how inventory reservations work during 2PC prepare phase
    
    # How long reservations are held during 2PC (in minutes)
    # This should be longer than the coordinator's total 2PC timeout
    RESERVATION_TIMEOUT_MINUTES = 10
    
    # Maximum number of concurrent reservations allowed
    MAX_CONCURRENT_RESERVATIONS = 1000
    
    # Whether to allow overbooking (reserving more than current stock)
    # In production, this would typically be false for critical inventory
    ALLOW_OVERBOOKING = False
    
    # === Initial Product Catalog ===
    # In production, this would come from a database or external service
    
    INITIAL_PRODUCTS: Dict[int, Product] = {
        123: Product(
            product_id=123, 
            name="Laptop Computer", 
            price=999.99, 
            stock_quantity=10
        ),
        124: Product(
            product_id=124, 
            name="Wireless Mouse", 
            price=29.99, 
            stock_quantity=50
        ),
        125: Product(
            product_id=125, 
            name="USB Keyboard", 
            price=79.99, 
            stock_quantity=25
        ),
        126: Product(
            product_id=126, 
            name="Monitor 24inch", 
            price=299.99, 
            stock_quantity=5
        ),
        127: Product(
            product_id=127, 
            name="External Hard Drive", 
            price=149.99, 
            stock_quantity=0  # Intentionally out of stock for testing
        ),
        128: Product(
            product_id=128,
            name="Smartphone",
            price=699.99,
            stock_quantity=15
        ),
        129: Product(
            product_id=129,
            name="Tablet",
            price=449.99,
            stock_quantity=8
        ),
        130: Product(
            product_id=130,
            name="Headphones",
            price=199.99,
            stock_quantity=30
        ),
    }
    
    # === 2PC Participant Behavior ===
    
    # Whether to simulate slow responses (for testing timeouts)
    SIMULATE_SLOW_RESPONSES = False
    
    # Delay in seconds for slow response simulation
    SLOW_RESPONSE_DELAY_SECONDS = 5
    
    # Probability of random failures (0.0 to 1.0) for testing
    RANDOM_FAILURE_PROBABILITY = 0.0
    
    # === Logging Configuration ===
    
    # Log level for inventory operations
    LOG_LEVEL = "INFO"
    
    # Whether to log detailed inventory operations
    ENABLE_DETAILED_INVENTORY_LOGGING = True
    
    # Whether to log all 2PC interactions
    ENABLE_2PC_LOGGING = True
    
    @classmethod
    def get_product_by_id(cls, product_id: int) -> Product:
        """
        Get product configuration by ID.
        
        Args:
            product_id: Product ID to look up
            
        Returns:
            Product configuration object
            
        Raises:
            ValueError: If product ID not found
        """
        if product_id not in cls.INITIAL_PRODUCTS:
            raise ValueError(f"Product {product_id} not found in catalog")
        
        return cls.INITIAL_PRODUCTS[product_id]
    
    @classmethod
    def get_all_product_ids(cls) -> List[int]:
        """
        Get list of all available product IDs.
        
        Returns:
            List of product ID integers
        """
        return list(cls.INITIAL_PRODUCTS.keys())
    
    @classmethod
    def validate_configuration(cls) -> List[str]:
        """
        Validate the inventory service configuration.
        
        Returns:
            List of validation error messages (empty if valid)
        """
        errors = []
        
        # Check reservation timeout is reasonable
        if cls.RESERVATION_TIMEOUT_MINUTES <= 0:
            errors.append("RESERVATION_TIMEOUT_MINUTES must be positive")
        
        if cls.RESERVATION_TIMEOUT_MINUTES < 5:
            errors.append("RESERVATION_TIMEOUT_MINUTES should be at least 5 minutes")
        
        # Check product catalog
        if not cls.INITIAL_PRODUCTS:
            errors.append("No products configured in catalog")
        
        # Validate individual products
        for product_id, product in cls.INITIAL_PRODUCTS.items():
            if product.product_id != product_id:
                errors.append(f"Product {product_id} has mismatched product_id {product.product_id}")
            
            if product.price <= 0:
                errors.append(f"Product {product_id} has invalid price {product.price}")
            
            if product.stock_quantity < 0:
                errors.append(f"Product {product_id} has negative stock {product.stock_quantity}")
        
        # Check participant configuration
        if not cls.PARTICIPANT_ID:
            errors.append("PARTICIPANT_ID must be set")
        
        if not cls.PARTICIPANT_NAME:
            errors.append("PARTICIPANT_NAME must be set")
        
        # Check probability values
        if not (0.0 <= cls.RANDOM_FAILURE_PROBABILITY <= 1.0):
            errors.append("RANDOM_FAILURE_PROBABILITY must be between 0.0 and 1.0")
        
        return errors
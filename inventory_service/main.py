"""
Inventory Service - FastAPI Application

This is the main FastAPI application for the inventory management service that
participates in Two-Phase Commit (2PC) transactions as a participant.

Architecture:
- FastAPI handles HTTP requests and responses
- InventoryManager handles business logic (stock, reservations)
- InventoryParticipant handles 2PC protocol interactions
- Comprehensive logging tracks all operations

Key Endpoints:
- POST /prepare: 2PC prepare phase (vote YES/NO)
- POST /commit: 2PC commit phase (finalize inventory changes)
- POST /abort: 2PC abort phase (release reservations)
- GET /inventory: View product catalog and availability
- GET /health: Service health check

The inventory service manages product stock and creates temporary reservations
during 2PC transactions to ensure atomic operations across distributed services.
"""

from datetime import datetime
from typing import List
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

# Import shared models
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import Product, PrepareRequest, PrepareResponse, CommitAbortRequest, CommitAbortResponse, HealthCheck
from shared.utils import setup_logging

# Import inventory service modules
from config import InventoryConfig
from inventory import InventoryManager
from participant import InventoryParticipant


# === Global Service Instances ===
# These are the core components of the inventory service

# Business logic layer - manages product catalog and reservations
inventory_manager = InventoryManager()

# 2PC protocol layer - handles coordinator interactions
participant = InventoryParticipant(inventory_manager)


# === Application Lifecycle Management ===

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage application lifecycle events.
    
    This function handles startup and shutdown procedures:
    - Startup: Initialize service, validate configuration, setup cleanup tasks
    - Shutdown: Cleanup resources and graceful shutdown
    """
    # === STARTUP ===
    logger = setup_logging("inventory-app")
    logger.info("🏪 Inventory Service starting up...")
    
    # Validate configuration
    config_errors = InventoryConfig.validate_configuration()
    if config_errors:
        logger.error(f"Configuration validation failed: {config_errors}")
        raise RuntimeError(f"Invalid configuration: {config_errors}")
    
    logger.info(f"Inventory service configured as participant '{InventoryConfig.PARTICIPANT_ID}'")
    logger.info(f"Managing {len(inventory_manager.products)} products with reservation timeout of {InventoryConfig.RESERVATION_TIMEOUT_MINUTES} minutes")
    
    # Start background cleanup task for expired reservations
    import asyncio
    cleanup_task = asyncio.create_task(_periodic_cleanup())
    
    logger.info("✅ Inventory service ready to participate in 2PC transactions")
    
    yield  # Application runs here
    
    # === SHUTDOWN ===
    logger.info("🛑 Inventory Service shutting down...")
    
    # Cancel cleanup task
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass
    
    # Clean up any remaining reservations (emergency cleanup)
    active_reservations = len(inventory_manager.reservations)
    if active_reservations > 0:
        logger.warning(f"Cleaning up {active_reservations} active reservations during shutdown")
        for transaction_id in list(inventory_manager.reservations.keys()):
            inventory_manager.abort_reservation(transaction_id)
    
    logger.info("✅ Inventory service shutdown completed")


async def _periodic_cleanup():
    """
    Background task to periodically clean up expired reservations.
    
    This prevents resource leaks from reservations that were never
    committed or aborted due to coordinator failures.
    """
    import asyncio
    logger = setup_logging("inventory-cleanup")
    
    while True:
        try:
            # Clean up expired reservations every 60 seconds
            await asyncio.sleep(60)
            
            cleaned_count = inventory_manager.cleanup_expired_reservations()
            if cleaned_count > 0:
                logger.info(f"Cleanup cycle completed: removed {cleaned_count} expired reservations")
                
        except asyncio.CancelledError:
            logger.info("Cleanup task cancelled")
            break
        except Exception as e:
            logger.error(f"Error in cleanup task: {str(e)}")
            # Continue running even if cleanup fails


# === FastAPI Application Setup ===

app = FastAPI(
    title="Inventory Management Service",
    description="""
    Inventory Management Service with 2PC Transaction Support
    
    This service manages product inventory and participates in distributed transactions
    using the Two-Phase Commit (2PC) protocol. It provides atomic inventory operations
    across multiple services.
    
    **Key Features:**
    - Product catalog management
    - Inventory reservation system
    - 2PC transaction participation
    - Automatic reservation cleanup
    - Real-time availability tracking
    
    **2PC Protocol Support:**
    - PREPARE phase: Vote YES/NO based on inventory availability
    - COMMIT phase: Finalize inventory reductions
    - ABORT phase: Release inventory reservations
    
    **Business Operations:**
    - View product catalog with real-time availability
    - Monitor active inventory reservations
    - Track inventory utilization and metrics
    """,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add CORS middleware for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# === 2PC Protocol Endpoints ===
# These endpoints are called by the transaction coordinator during 2PC execution

@app.post("/prepare", 
          response_model=PrepareResponse,
          summary="2PC Prepare Phase",
          description="""
          Handle PREPARE message from 2PC coordinator.
          
          **Process:**
          1. Validate product exists and quantity is valid
          2. Check inventory availability (stock - current reservations)
          3. If sufficient inventory: create reservation and vote YES
          4. If insufficient inventory: vote NO with explanation
          5. Return vote and detailed message to coordinator
          
          **Voting Logic:**
          - YES: "I can reserve this inventory and guarantee commit"
          - NO: "I cannot fulfill this request"
          
          **Critical Rule:** 
          Voting YES is a promise. If we vote YES, we MUST be able to commit when asked.
          """)
async def prepare_phase(request: PrepareRequest):
    """
    Handle the PREPARE phase of a 2PC transaction.
    
    This is where the inventory service decides whether it can participate
    in the transaction by checking product availability and creating reservations.
    
    Args:
        request: PREPARE request from coordinator with transaction details
        
    Returns:
        PrepareResponse with YES/NO vote and explanation
    """
    return await participant.handle_prepare(request)


@app.post("/commit", 
          response_model=CommitAbortResponse,
          summary="2PC Commit Phase",
          description="""
          Handle COMMIT message from 2PC coordinator.
          
          **Process:**
          1. Find the reservation created during prepare phase
          2. Reduce actual product stock by reserved quantity
          3. Remove the reservation (no longer needed)
          4. Report success/failure to coordinator
          
          **Expected Outcome:**
          Since we voted YES during prepare, commit should always succeed.
          Commit failure indicates a serious system inconsistency.
          """)
async def commit_phase(request: CommitAbortRequest):
    """
    Handle the COMMIT phase of a 2PC transaction.
    
    This finalizes the inventory changes by actually reducing product stock.
    The reservation created during prepare phase is converted to a permanent change.
    
    Args:
        request: COMMIT request from coordinator
        
    Returns:
        CommitAbortResponse indicating success/failure
    """
    return await participant.handle_commit(request)


@app.post("/abort", 
          response_model=CommitAbortResponse,
          summary="2PC Abort Phase",
          description="""
          Handle ABORT message from 2PC coordinator.
          
          **Process:**
          1. Find the reservation created during prepare phase
          2. Release the reservation without changing actual stock
          3. Free up inventory for other transactions
          4. Report completion to coordinator
          
          **Note:**
          Abort is always considered successful, even if cleanup has issues.
          The transaction is aborted regardless of minor cleanup problems.
          """)
async def abort_phase(request: CommitAbortRequest):
    """
    Handle the ABORT phase of a 2PC transaction.
    
    This releases any inventory reservations made during the prepare phase
    without making permanent changes to product stock.
    
    Args:
        request: ABORT request from coordinator
        
    Returns:
        CommitAbortResponse indicating completion
    """
    return await participant.handle_abort(request)


# === Business Logic Endpoints ===
# These endpoints provide access to inventory data and operations

@app.get("/inventory", 
         response_model=List[Product],
         summary="View Product Catalog",
         description="""
         Get current product catalog with real-time availability.
         
         **Information Provided:**
         - Product details (ID, name, price)
         - Available quantity (total stock - current reservations)
         - Real-time inventory levels
         
         **Use Cases:**
         - Check product availability before creating orders
         - Monitor inventory levels
         - Display product catalog to customers
         
         **Note:** 
         Available quantity = Total Stock - Currently Reserved Stock
         This ensures accurate availability during concurrent transactions.
         """)
async def get_inventory():
    """
    Get the current product catalog with real-time availability.
    
    This endpoint shows available inventory, which is calculated as:
    Available = Total Stock - Currently Reserved Stock
    
    This ensures that concurrent transactions see accurate availability
    without double-booking inventory.
    
    Returns:
        List of products with current availability
    """
    products = []
    
    for product in inventory_manager.get_all_products():
        # Calculate real-time availability
        available_quantity = inventory_manager.get_available_quantity(product.product_id)
        
        # Create response with available quantity
        # Note: We show available quantity instead of total stock for accuracy
        available_product = Product(
            product_id=product.product_id,
            name=product.name,
            price=product.price,
            stock_quantity=available_quantity  # This shows available, not total
        )
        products.append(available_product)
    
    return products


@app.get("/inventory/{product_id}", 
         response_model=Product,
         summary="View Specific Product",
         description="""
         Get detailed information for a specific product.
         
         **Information Provided:**
         - Product details (ID, name, price)
         - Current available quantity
         - Real-time inventory status
         """)
async def get_product_details(product_id: int):
    """
    Get detailed information for a specific product.
    
    Args:
        product_id: Product ID to look up
        
    Returns:
        Product information with current availability
        
    Raises:
        HTTPException: If product not found (404)
    """
    product = inventory_manager.get_product(product_id)
    if not product:
        raise HTTPException(
            status_code=404, 
            detail=f"Product {product_id} not found in inventory"
        )
    
    # Get real-time availability
    available_quantity = inventory_manager.get_available_quantity(product_id)
    
    return Product(
        product_id=product.product_id,
        name=product.name,
        price=product.price,
        stock_quantity=available_quantity
    )


@app.get("/reservations",
         summary="View Active Reservations",
         description="""
         Get list of currently active inventory reservations.
         
         **Use Cases:**
         - Monitor ongoing 2PC transactions
         - Debug reservation issues
         - Track inventory utilization
         - System administration
         
         **Information Provided:**
         - Transaction IDs and product reservations
         - Reservation timestamps and expiration times
         - Current reservation status
         """)
async def get_active_reservations():
    """
    Get information about currently active inventory reservations.
    
    This endpoint is useful for monitoring, debugging, and understanding
    the current state of inventory reservations during 2PC transactions.
    
    Returns:
        Dictionary with reservation details and summary statistics
    """
    inventory_summary = inventory_manager.get_inventory_summary()
    
    return {
        "active_reservations": inventory_summary["active_reservations"],
        "summary": {
            "total_active_reservations": len(inventory_summary["active_reservations"]),
            "total_reserved_units": sum(r["quantity"] for r in inventory_summary["active_reservations"]),
            "reservation_timeout_minutes": InventoryConfig.RESERVATION_TIMEOUT_MINUTES
        }
    }


@app.get("/inventory-summary",
         summary="Inventory Summary Report",
         description="""
         Get comprehensive inventory summary with utilization metrics.
         
         **Information Provided:**
         - Overall inventory statistics
         - Per-product utilization rates
         - Active reservation details
         - Historical reservation data
         
         **Use Cases:**
         - Inventory monitoring and reporting
         - Capacity planning
         - Performance analysis
         - System health monitoring
         """)
async def get_inventory_summary():
    """
    Get comprehensive inventory summary and metrics.
    
    This endpoint provides detailed insights into inventory utilization,
    reservation patterns, and overall system health.
    
    Returns:
        Detailed inventory summary with metrics and analysis
    """
    return inventory_manager.get_inventory_summary()


@app.post("/inventory/{product_id}/restock")
async def restock_product(product_id: int, quantity: int):
    """
    Restock a product (for demo/testing purposes).
    
    In a production system, this would typically be done through
    administrative interfaces or supply chain integration.
    
    Args:
        product_id: Product to restock
        quantity: Additional quantity to add
        
    Returns:
        Updated product information
    """
    product = inventory_manager.get_product(product_id)
    if not product:
        raise HTTPException(
            status_code=404, 
            detail=f"Product {product_id} not found"
        )
    
    if quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Restock quantity must be positive"
        )
    
    # Add to stock
    old_stock = product.stock_quantity
    product.stock_quantity += quantity
    
    logger = setup_logging("inventory-restock")
    logger.info(f"Restocked product {product_id}: {old_stock} → {product.stock_quantity} (+{quantity})")
    
    return {
        "message": f"Restocked {product.name} with {quantity} units",
        "old_stock": old_stock,
        "new_stock": product.stock_quantity,
        "available_quantity": inventory_manager.get_available_quantity(product_id)
    }


@app.get("/participant-status",
         summary="Participant Status",
         description="""
         Get current status of this 2PC participant.
         
         **Information Provided:**
         - Participant configuration
         - Service health status
         - Current operational metrics
         - Inventory summary
         """)
async def get_participant_status():
    """
    Get comprehensive status information for this 2PC participant.
    
    This endpoint provides insight into the service's configuration,
    health, and current operational state.
    
    Returns:
        Detailed participant status information
    """
    return participant.get_participant_status()


@app.get("/health", 
         response_model=HealthCheck,
         summary="Health Check",
         description="""
         Service health check endpoint.
         
         **Health Indicators:**
         - Service is running and responding
         - Configuration is valid
         - Business logic is operational
         - 2PC participant is ready
         """)
async def health_check():
    """
    Perform health check and return service status.
    
    This endpoint is used by monitoring systems, load balancers,
    and the coordinator to verify service health.
    
    Returns:
        HealthCheck object with service status
    """
    return HealthCheck(
        service="inventory",
        status="healthy",
        timestamp=datetime.now(),
        version="1.0.0"
    )


# === Application Entry Point ===

if __name__ == "__main__":
    """
    Run the inventory service directly (for development).
    
    In production, this would typically be run using uvicorn or similar
    ASGI server with proper configuration.
    """
    import uvicorn
    
    print("🏪 Starting Inventory Management Service...")
    print(f"📡 Service will be available at http://localhost:{InventoryConfig.SERVICE_PORT}")
    print(f"📚 API documentation at http://localhost:{InventoryConfig.SERVICE_PORT}/docs")
    print(f"🔗 2PC Participant ID: {InventoryConfig.PARTICIPANT_ID}")
    
    uvicorn.run(
        app, 
        host="0.0.0.0", 
        port=InventoryConfig.SERVICE_PORT,
        log_level="info"
    )
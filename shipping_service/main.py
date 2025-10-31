"""
Shipping Service - FastAPI Application

This is the main FastAPI application for the shipping management service that
participates in Two-Phase Commit (2PC) transactions as a participant.

Architecture:
- FastAPI handles HTTP requests and responses
- ShippingManager handles business logic (options, reservations, bookings)
- ShippingParticipant handles 2PC protocol interactions
- Comprehensive logging tracks all shipping operations

Key Endpoints:
- POST /prepare: 2PC prepare phase (create shipping reservation, vote YES/NO)
- POST /commit: 2PC commit phase (confirm shipping booking)
- POST /abort: 2PC abort phase (release reservation)
- GET /shipping-options: View available shipping options
- GET /health: Service health check

The shipping service creates temporary shipping reservations during 2PC
transactions to ensure atomic shipping coordination across distributed services.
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

from shared.models import ShippingOption, PrepareRequest, PrepareResponse, CommitAbortRequest, CommitAbortResponse, HealthCheck
from shared.utils import setup_logging

# Import shipping service modules
from config import ShippingConfig
from shipping import ShippingManager
from participant import ShippingParticipant


# === Global Service Instances ===
# These are the core components of the shipping service

# Business logic layer - manages shipping options and reservations
shipping_manager = ShippingManager()

# 2PC protocol layer - handles coordinator interactions
participant = ShippingParticipant(shipping_manager)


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
    logger = setup_logging("shipping-app")
    logger.info("🚚 Shipping Service starting up...")
    
    # Validate configuration
    config_errors = ShippingConfig.validate_configuration()
    if config_errors:
        logger.error(f"Configuration validation failed: {config_errors}")
        raise RuntimeError(f"Invalid configuration: {config_errors}")
    
    logger.info(f"Shipping service configured as participant '{ShippingConfig.PARTICIPANT_ID}'")
    logger.info(f"Managing {len(shipping_manager.shipping_options)} shipping options with reservation timeout of {ShippingConfig.RESERVATION_TIMEOUT_MINUTES} minutes")
    
    # Start background cleanup task for expired reservations
    import asyncio
    cleanup_task = asyncio.create_task(_periodic_cleanup())
    
    logger.info("✅ Shipping service ready to participate in 2PC transactions")
    
    yield  # Application runs here
    
    # === SHUTDOWN ===
    logger.info("🛑 Shipping Service shutting down...")
    
    # Cancel cleanup task
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass
    
    # Clean up any remaining reservations (emergency cleanup)
    active_reservations = len(shipping_manager.reservations)
    if active_reservations > 0:
        logger.warning(f"Cleaning up {active_reservations} active reservations during shutdown")
        for transaction_id in list(shipping_manager.reservations.keys()):
            shipping_manager.release_reservation(transaction_id)
    
    logger.info("✅ Shipping service shutdown completed")


async def _periodic_cleanup():
    """
    Background task to periodically clean up expired shipping reservations.
    
    This prevents resource leaks from reservations that were never
    confirmed or released due to coordinator failures.
    """
    import asyncio
    logger = setup_logging("shipping-cleanup")
    
    while True:
        try:
            # Clean up expired reservations every 60 seconds
            await asyncio.sleep(60)
            
            cleaned_count = shipping_manager.cleanup_expired_reservations()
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
    title="Shipping Management Service",
    description="""
    Shipping Management Service with 2PC Transaction Support
    
    This service manages shipping logistics and participates in distributed transactions
    using the Two-Phase Commit (2PC) protocol. It provides atomic shipping operations
    across multiple services.
    
    **Key Features:**
    - Multiple shipping option management
    - Delivery capacity reservation system
    - 2PC transaction participation
    - Automatic reservation cleanup
    - Address validation and serviceability
    
    **2PC Protocol Support:**
    - PREPARE phase: Create shipping reservation and vote YES/NO
    - COMMIT phase: Confirm shipping booking (create delivery)
    - ABORT phase: Release shipping reservation (cancel hold)
    
    **Business Operations:**
    - View available shipping options with real-time capacity
    - Monitor active shipping reservations
    - Track delivery utilization and metrics
    - Address validation and delivery scheduling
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

@app.post("/prepare", response_model=PrepareResponse)
async def prepare_phase(request: PrepareRequest):
    """Handle the PREPARE phase of a 2PC transaction."""
    return await participant.handle_prepare(request)


@app.post("/commit", response_model=CommitAbortResponse)
async def commit_phase(request: CommitAbortRequest):
    """Handle the COMMIT phase of a 2PC transaction."""
    return await participant.handle_commit(request)


@app.post("/abort", response_model=CommitAbortResponse)
async def abort_phase(request: CommitAbortRequest):
    """Handle the ABORT phase of a 2PC transaction."""
    return await participant.handle_abort(request)


# === Business Logic Endpoints ===

@app.get("/shipping-options", response_model=List[ShippingOption])
async def get_shipping_options():
    """Get available shipping options."""
    return shipping_manager.get_available_shipping_options()


@app.get("/shipping-options/all", response_model=List[ShippingOption])
async def get_all_shipping_options():
    """Get all shipping options."""
    return shipping_manager.get_all_shipping_options()


@app.get("/shipping-options/{shipping_id}", response_model=ShippingOption)
async def get_shipping_option_details(shipping_id: str):
    """Get specific shipping option details."""
    shipping_option = shipping_manager.get_shipping_option(shipping_id)
    if not shipping_option:
        raise HTTPException(status_code=404, detail=f"Shipping option {shipping_id} not found")
    return shipping_option


@app.get("/reservations")
async def get_active_reservations():
    """Get active shipping reservations."""
    shipping_summary = shipping_manager.get_shipping_summary()
    return {
        "active_reservations": shipping_summary["active_reservations"],
        "summary": {
            "total_active_reservations": len(shipping_summary["active_reservations"]),
            "total_reserved_capacity": shipping_summary["service_status"]["total_reserved_capacity"],
            "reservation_timeout_minutes": ShippingConfig.RESERVATION_TIMEOUT_MINUTES
        }
    }


@app.get("/shipping-summary")
async def get_shipping_summary():
    """Get comprehensive shipping summary."""
    return shipping_manager.get_shipping_summary()


@app.get("/participant-status")
async def get_participant_status():
    """Get participant status information."""
    return participant.get_participant_status()


@app.get("/health", response_model=HealthCheck)
async def health_check():
    """Health check endpoint."""
    return HealthCheck(
        service="shipping",
        status="healthy",
        timestamp=datetime.now(),
        version="1.0.0"
    )


if __name__ == "__main__":
    import uvicorn
    
    print("🚚 Starting Shipping Management Service...")
    print(f"📡 Service will be available at http://localhost:{ShippingConfig.SERVICE_PORT}")
    print(f"📚 API documentation at http://localhost:{ShippingConfig.SERVICE_PORT}/docs")
    print(f"🔗 2PC Participant ID: {ShippingConfig.PARTICIPANT_ID}")
    
    uvicorn.run(
        app, 
        host="0.0.0.0", 
        port=ShippingConfig.SERVICE_PORT,
        log_level="info"
    )
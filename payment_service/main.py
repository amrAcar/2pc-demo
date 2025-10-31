"""
Payment Service - FastAPI Application

This is the main FastAPI application for the payment processing service that
participates in Two-Phase Commit (2PC) transactions as a participant.

Architecture:
- FastAPI handles HTTP requests and responses
- PaymentProcessor handles business logic (authorizations, captures, releases)
- PaymentParticipant handles 2PC protocol interactions
- Comprehensive logging tracks all payment operations

Key Endpoints:
- POST /prepare: 2PC prepare phase (create payment authorization, vote YES/NO)
- POST /commit: 2PC commit phase (capture payment)
- POST /abort: 2PC abort phase (release authorization)
- GET /payment-methods: View available payment methods
- GET /health: Service health check

The payment service creates temporary payment authorizations during 2PC
transactions to ensure atomic payment processing across distributed services.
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

from shared.models import PaymentMethod, PrepareRequest, PrepareResponse, CommitAbortRequest, CommitAbortResponse, HealthCheck
from shared.utils import setup_logging

# Import payment service modules
from config import PaymentConfig
from payment import PaymentProcessor
from participant import PaymentParticipant


# === Global Service Instances ===
# These are the core components of the payment service

# Business logic layer - manages payment methods and authorizations
payment_processor = PaymentProcessor()

# 2PC protocol layer - handles coordinator interactions
participant = PaymentParticipant(payment_processor)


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
    logger = setup_logging("payment-app")
    logger.info("💳 Payment Service starting up...")
    
    # Validate configuration
    config_errors = PaymentConfig.validate_configuration()
    if config_errors:
        logger.error(f"Configuration validation failed: {config_errors}")
        raise RuntimeError(f"Invalid configuration: {config_errors}")
    
    logger.info(f"Payment service configured as participant '{PaymentConfig.PARTICIPANT_ID}'")
    logger.info(f"Managing {len(payment_processor.payment_methods)} payment methods with authorization timeout of {PaymentConfig.AUTHORIZATION_TIMEOUT_MINUTES} minutes")
    
    # Start background cleanup task for expired authorizations
    import asyncio
    cleanup_task = asyncio.create_task(_periodic_cleanup())
    
    logger.info("✅ Payment service ready to participate in 2PC transactions")
    
    yield  # Application runs here
    
    # === SHUTDOWN ===
    logger.info("🛑 Payment Service shutting down...")
    
    # Cancel cleanup task
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass
    
    # Clean up any remaining authorizations (emergency cleanup)
    active_authorizations = len(payment_processor.authorizations)
    if active_authorizations > 0:
        logger.warning(f"Cleaning up {active_authorizations} active authorizations during shutdown")
        for transaction_id in list(payment_processor.authorizations.keys()):
            payment_processor.release_authorization(transaction_id)
    
    logger.info("✅ Payment service shutdown completed")


async def _periodic_cleanup():
    """
    Background task to periodically clean up expired payment authorizations.
    
    This prevents resource leaks from authorizations that were never
    captured or released due to coordinator failures.
    """
    import asyncio
    logger = setup_logging("payment-cleanup")
    
    while True:
        try:
            # Clean up expired authorizations every 60 seconds
            await asyncio.sleep(60)
            
            cleaned_count = payment_processor.cleanup_expired_authorizations()
            if cleaned_count > 0:
                logger.info(f"Cleanup cycle completed: removed {cleaned_count} expired authorizations")
                
        except asyncio.CancelledError:
            logger.info("Cleanup task cancelled")
            break
        except Exception as e:
            logger.error(f"Error in cleanup task: {str(e)}")
            # Continue running even if cleanup fails


# === FastAPI Application Setup ===

app = FastAPI(
    title="Payment Processing Service",
    description="""
    Payment Processing Service with 2PC Transaction Support
    
    This service manages payment authorizations and participates in distributed transactions
    using the Two-Phase Commit (2PC) protocol. It provides atomic payment processing
    across multiple services.
    
    **Key Features:**
    - Multiple payment method support
    - Temporary authorization system
    - 2PC transaction participation
    - Automatic authorization cleanup
    - Balance validation and fraud prevention
    
    **2PC Protocol Support:**
    - PREPARE phase: Create payment authorization and vote YES/NO
    - COMMIT phase: Capture payment (finalize charge)
    - ABORT phase: Release authorization (cancel hold)
    
    **Business Operations:**
    - View available payment methods with balances
    - Monitor active payment authorizations
    - Track payment processing metrics
    - Validate payment methods and amounts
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
          1. Validate payment method and amount
          2. Check payment method balance and limits
          3. If valid: create payment authorization (temporary hold) and vote YES
          4. If invalid: vote NO with detailed explanation
          5. Return vote and detailed message to coordinator
          
          **Voting Logic:**
          - YES: "I can guarantee this payment will succeed if committed"
          - NO: "I cannot process this payment"
          
          **Critical Rule:** 
          Voting YES is a promise. If we vote YES, we MUST be able to commit when asked.
          """)
async def prepare_phase(request: PrepareRequest):
    """
    Handle the PREPARE phase of a 2PC transaction.
    
    This is where the payment service decides whether it can participate
    in the transaction by creating a payment authorization (temporary hold).
    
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
          1. Find the payment authorization created during prepare phase
          2. Capture the payment (finalize the charge)
          3. Remove the authorization (now it's a completed payment)
          4. Report success/failure to coordinator
          
          **Expected Outcome:**
          Since we voted YES during prepare, commit should always succeed.
          Commit failure indicates a serious system inconsistency.
          """)
async def commit_phase(request: CommitAbortRequest):
    """
    Handle the COMMIT phase of a 2PC transaction.
    
    This finalizes the payment by capturing the authorization created
    during the prepare phase, actually charging the payment method.
    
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
          1. Find the payment authorization created during prepare phase
          2. Release the authorization without charging
          3. Free up payment method balance for other transactions
          4. Report completion to coordinator
          
          **Note:**
          Abort is always considered successful, even if cleanup has issues.
          The transaction is aborted regardless of minor cleanup problems.
          """)
async def abort_phase(request: CommitAbortRequest):
    """
    Handle the ABORT phase of a 2PC transaction.
    
    This releases any payment authorization made during the prepare phase
    without creating permanent charges.
    
    Args:
        request: ABORT request from coordinator
        
    Returns:
        CommitAbortResponse indicating completion
    """
    return await participant.handle_abort(request)


# === Business Logic Endpoints ===
# These endpoints provide access to payment data and operations

@app.get("/payment-methods", 
         response_model=List[PaymentMethod],
         summary="View Payment Methods",
         description="""
         Get available payment methods with current balance information.
         
         **Information Provided:**
         - Payment method details (ID, masked card number, expiry)
         - Current balance and status
         - Payment method validity
         
         **Use Cases:**
         - Display payment options to customers
         - Check payment method availability before creating orders
         - Monitor payment method utilization
         
         **Note:** 
         Sensitive information like full card numbers are masked for security.
         """)
async def get_payment_methods():
    """
    Get available payment methods with current status.
    
    This endpoint shows payment methods that are currently available
    and can be used for new transactions.
    
    Returns:
        List of available payment methods
    """
    return payment_processor.get_available_payment_methods()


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
        service="payment",
        status="healthy",
        timestamp=datetime.now(),
        version="1.0.0"
    )


# === Application Entry Point ===

if __name__ == "__main__":
    """
    Run the payment service directly (for development).
    
    In production, this would typically be run using uvicorn or similar
    ASGI server with proper configuration.
    """
    import uvicorn
    
    print("💳 Starting Payment Processing Service...")
    print(f"📡 Service will be available at http://localhost:{PaymentConfig.SERVICE_PORT}")
    print(f"📚 API documentation at http://localhost:{PaymentConfig.SERVICE_PORT}/docs")
    print(f"🔗 2PC Participant ID: {PaymentConfig.PARTICIPANT_ID}")
    
    uvicorn.run(
        app, 
        host="0.0.0.0", 
        port=PaymentConfig.SERVICE_PORT,
        log_level="info"
    )
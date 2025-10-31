"""
Transaction Coordinator Service - FastAPI Application

This is the main FastAPI application for the Two-Phase Commit coordinator service.
It provides REST API endpoints for clients to create transactions and check their status.

Architecture:
- FastAPI handles HTTP requests and responses
- TwoPhaseCommitCoordinator handles 2PC protocol logic
- Background tasks execute 2PC asynchronously
- Comprehensive logging tracks all operations

Key Endpoints:
- POST /transactions: Create new distributed transaction
- GET /transactions/{id}: Check transaction status
- GET /transactions: List all transactions
- GET /health: Service health check

The coordinator orchestrates distributed transactions across multiple participant
services (inventory, payment, shipping) using the classic 2PC protocol.
"""

from datetime import datetime
from typing import List
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware

# Import shared models
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import OrderRequest, TransactionRequest, TransactionSummary, HealthCheck
from shared.utils import setup_logging

# Import coordinator modules
from coordinator import TwoPhaseCommitCoordinator
from config import CoordinatorConfig


# === Global Coordinator Instance ===
# This is the main coordinator that handles all 2PC transactions
coordinator = TwoPhaseCommitCoordinator()



# === Application Lifecycle Management ===

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage application lifecycle events.
    
    This function handles startup and shutdown procedures:
    - Startup: Initialize coordinator and validate configuration
    - Shutdown: Cleanup resources and close connections
    """
    # === STARTUP ===
    logger = setup_logging("coordinator-app")
    logger.info("🚀 Transaction Coordinator Service starting up...")
    
    # Validate configuration
    config_errors = CoordinatorConfig.validate_configuration()
    if config_errors:
        logger.error(f"Configuration validation failed: {config_errors}")
        raise RuntimeError(f"Invalid configuration: {config_errors}")
    
    logger.info(f"Coordinator configured with {len(CoordinatorConfig.PARTICIPANTS)} participants:")
    for participant in CoordinatorConfig.PARTICIPANTS:
        logger.info(f"  - {participant.name} ({participant.id}) at {participant.url}")
    
    logger.info("✅ Coordinator service ready to handle transactions")
    
    yield  # Application runs here
    
    # === SHUTDOWN ===
    logger.info("🛑 Transaction Coordinator Service shutting down...")
    await coordinator.cleanup()
    logger.info("✅ Coordinator shutdown completed")


# === FastAPI Application Setup ===

app = FastAPI(
    title="2PC Transaction Coordinator",
    description="""
    Two-Phase Commit (2PC) Transaction Coordinator Service
    
    This service orchestrates distributed transactions across multiple participant services
    using the classic Two-Phase Commit protocol. It ensures atomicity across distributed
    operations by coordinating prepare and commit phases.
    
    **Key Features:**
    - Distributed transaction coordination
    - Atomic commit/abort decisions
    - Timeout and failure handling
    - Comprehensive transaction logging
    - REST API for transaction management
    
    **Supported Operations:**
    - Create new distributed transactions
    - Monitor transaction status and progress
    - List all transactions with their states
    - Health monitoring and service discovery
    """,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",  # Swagger UI
    redoc_url="/redoc"  # ReDoc documentation
)

# Add CORS middleware for development and testing
# In production, this should be more restrictive
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Should be restricted in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# === API Endpoints ===

@app.post("/transactions", 
          response_model=TransactionSummary,
          summary="Create Distributed Transaction",
          description="""
          Create and execute a new distributed transaction using the 2PC protocol.
          
          **Process:**
          1. Creates transaction record in INIT state
          2. Executes 2PC protocol asynchronously in background
          3. Returns transaction ID immediately for status tracking
          4. Client can poll transaction status to monitor progress
          
          **Business Logic:**
          The transaction represents an e-commerce order that requires:
          - Inventory reservation (product availability check)
          - Payment processing (funds authorization)
          - Shipping scheduling (delivery slot reservation)
          
          **2PC Guarantee:**
          Either ALL operations succeed (COMMITTED) or ALL are rolled back (ABORTED).
          No partial state is possible.
          """)
async def create_transaction(order_request: OrderRequest, background_tasks: BackgroundTasks):
    """
    Create and execute a new distributed transaction.
    
    This endpoint demonstrates the typical pattern for initiating distributed
    transactions in microservice architectures:
    
    1. **Immediate Response**: Return transaction ID immediately so client doesn't block
    2. **Asynchronous Execution**: Run 2PC protocol in background task
    3. **Status Polling**: Client polls status endpoint to track progress
    4. **Eventual Consistency**: Transaction eventually reaches COMMITTED or ABORTED state
    
    Args:
        order_request: Order details including product, payment, and shipping info
        background_tasks: FastAPI background task manager
        
    Returns:
        TransactionSummary with transaction ID and initial state
        
    Raises:
        HTTPException: If transaction creation fails
    """
    try:
        # Convert order request to internal transaction format
        transaction_data = TransactionRequest(
            transaction_id="",  # Will be generated by coordinator
            order_id=order_request.order_id,
            product_id=order_request.product_id,
            quantity=order_request.quantity,
            payment_amount=order_request.payment_amount,
            shipping_address=order_request.shipping_address
        )
        
        # Start the transaction (creates record in INIT state)
        transaction = await coordinator.start_transaction(order_request)
        
        # Execute 2PC protocol asynchronously
        # This allows the API to return immediately while 2PC runs in background
        background_tasks.add_task(
            coordinator.execute_2pc, 
            transaction.transaction_id
        )
        
        # Return transaction summary for immediate client response
        return TransactionSummary(
            transaction_id=transaction.transaction_id,
            order_id=transaction.order_id,
            state=transaction.state.value,
            participant_votes={},  # No votes yet
            created_at=transaction.created_at.isoformat(),
            updated_at=transaction.updated_at.isoformat(),
            error_message=transaction.error_message
        )
        
    except Exception as e:
        # Log error and return HTTP 500
        logger = setup_logging("coordinator-api")
        logger.error(f"Failed to create transaction: {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=f"Failed to create transaction: {str(e)}"
        )


@app.get("/transactions/{transaction_id}", 
         response_model=TransactionSummary,
         summary="Get Transaction Status",
         description="""
         Retrieve current status and details of a specific transaction.
         
         **Use Cases:**
         - Poll transaction progress after creation
         - Check final outcome (COMMITTED/ABORTED)
         - Debug transaction issues
         - Audit transaction history
         
         **Transaction States:**
         - `INIT`: Transaction created, not yet started
         - `PREPARING`: Sending PREPARE to participants
         - `PREPARED`: All participants voted, decision made
         - `COMMITTING`: Sending COMMIT/ABORT to participants
         - `COMMITTED`: Transaction completed successfully
         - `ABORTED`: Transaction failed and rolled back
         - `TIMEOUT`: Transaction timed out
         """)
async def get_transaction_status(transaction_id: str):
    """
    Get detailed status information for a specific transaction.
    
    This endpoint provides comprehensive information about a transaction's
    current state, participant votes, timing, and any error conditions.
    
    Args:
        transaction_id: Unique transaction identifier
        
    Returns:
        TransactionSummary with complete transaction details
        
    Raises:
        HTTPException: If transaction not found (404)
    """
    transaction = coordinator.get_transaction(transaction_id)
    if not transaction:
        raise HTTPException(
            status_code=404, 
            detail=f"Transaction {transaction_id} not found"
        )
    
    # Convert CoordinatorTransaction to API response format
    summary_dict = transaction.get_summary_dict()
    
    return TransactionSummary(
        transaction_id=summary_dict["transaction_id"],
        order_id=summary_dict["order_id"],
        state=summary_dict["state"],
        participant_votes=summary_dict["participant_votes"],
        created_at=summary_dict["created_at"],
        updated_at=summary_dict["updated_at"],
        error_message=summary_dict["error_message"]
    )


@app.get("/transactions", 
         response_model=List[TransactionSummary],
         summary="List All Transactions",
         description="""
         Retrieve a list of all transactions managed by this coordinator.
         
         **Use Cases:**
         - Monitor overall system activity
         - Debug multiple transaction issues
         - Generate transaction reports
         - System health monitoring
         
         **Note:** In production systems, this endpoint would typically
         include pagination and filtering options for large transaction volumes.
         """)
async def list_all_transactions():
    """
    List all transactions with their current status.
    
    This endpoint is useful for monitoring, debugging, and reporting purposes.
    It shows the complete transaction history managed by this coordinator instance.
    
    Returns:
        List of TransactionSummary objects for all transactions
    """
    transactions = coordinator.get_all_transactions()
    
    summaries = []
    for transaction in transactions:
        summary_dict = transaction.get_summary_dict()
        
        summary = TransactionSummary(
            transaction_id=summary_dict["transaction_id"],
            order_id=summary_dict["order_id"],
            state=summary_dict["state"],
            participant_votes=summary_dict["participant_votes"],
            created_at=summary_dict["created_at"],
            updated_at=summary_dict["updated_at"],
            error_message=summary_dict["error_message"]
        )
        summaries.append(summary)
    
    return summaries


@app.get("/health", 
         response_model=HealthCheck,
         summary="Health Check",
         description="""
         Service health check endpoint for monitoring and load balancing.
         
         **Health Indicators:**
         - Service is running and responding
         - Configuration is valid
         - Coordinator is ready to handle transactions
         
         **Use Cases:**
         - Load balancer health checks
         - Monitoring system integration
         - Service discovery registration
         - Deployment verification
         """)
async def health_check():
    """
    Perform health check and return service status.
    
    This endpoint is used by monitoring systems, load balancers, and
    service discovery mechanisms to determine if the coordinator is
    healthy and ready to handle requests.
    
    Returns:
        HealthCheck object with service status information
    """
    return HealthCheck(
        service="2pc-coordinator",
        status="healthy",
        timestamp=datetime.now(),
        version="1.0.0"
    )


@app.get("/participants",
         summary="List Participants",
         description="""
         List all registered participant services and their configuration.
         
         **Information Provided:**
         - Participant service names and IDs
         - Service URLs and endpoints
         - Timeout configurations
         - Current connectivity status
         """)
async def list_participants():
    """
    List all registered participant services.
    
    This endpoint provides information about all participant services
    that this coordinator can communicate with during 2PC execution.
    
    Returns:
        List of participant information
    """
    participants_info = []
    
    for participant_id, participant in coordinator.participants.items():
        # Try to ping participant to check connectivity
        try:
            async with coordinator.http_client:
                response = await coordinator.http_client.get(
                    f"{participant.url}/health", 
                    timeout=5.0
                )
                status = "healthy" if response.status_code == 200 else "unhealthy"
        except:
            status = "unreachable"
        
        participants_info.append({
            "id": participant.id,
            "name": participant.name,
            "url": participant.url,
            "timeout_seconds": participant.timeout_seconds,
            "status": status
        })
    
    return participants_info


# === Application Entry Point ===

if __name__ == "__main__":
    """
    Run the coordinator service directly (for development).
    
    In production, this would typically be run using a WSGI/ASGI server
    like uvicorn, gunicorn, or hypercorn with proper configuration.
    """
    import uvicorn
    
    print("🚀 Starting 2PC Transaction Coordinator Service...")
    print(f"📡 Service will be available at http://localhost:{CoordinatorConfig.COORDINATOR_PORT}")
    print(f"📚 API documentation at http://localhost:{CoordinatorConfig.COORDINATOR_PORT}/docs")
    
    uvicorn.run(
        app, 
        host="0.0.0.0", 
        port=CoordinatorConfig.COORDINATOR_PORT,
        log_level="info"
    )
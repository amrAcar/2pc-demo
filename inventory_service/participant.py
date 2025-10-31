"""
Inventory Service 2PC Participant Implementation

This module implements the participant side of the Two-Phase Commit protocol
for the inventory service. It handles PREPARE, COMMIT, and ABORT messages
from the coordinator.

Key Concepts:
- Participant must vote YES/NO during prepare phase based on business logic
- YES vote means "I can and will commit this operation"
- NO vote means "I cannot perform this operation"
- Once voted YES, participant MUST be able to commit
- Participant must honor coordinator's final decision (COMMIT/ABORT)

2PC Protocol from Participant Perspective:
1. Receive PREPARE → Check if operation is possible → Vote YES/NO
2. If voted YES → Wait for coordinator decision
3. Receive COMMIT → Execute operation permanently
4. Receive ABORT → Release any resources, undo preparations
"""

import asyncio
import random
from datetime import datetime
from typing import Tuple

from shared.models import (
    PrepareRequest, PrepareResponse, CommitAbortRequest, CommitAbortResponse, Vote
)
from shared.utils import TransactionLogger

from config import InventoryConfig
from inventory import InventoryManager


class InventoryParticipant:
    """
    2PC Participant implementation for the Inventory Service.
    
    This class handles all 2PC protocol interactions with the coordinator.
    It bridges between the 2PC protocol messages and the inventory business logic.
    
    Responsibilities:
    1. Handle PREPARE requests and vote YES/NO based on inventory availability
    2. Handle COMMIT requests to finalize inventory changes
    3. Handle ABORT requests to release inventory reservations
    4. Ensure proper error handling and logging for all operations
    """
    
    def __init__(self, inventory_manager: InventoryManager):
        """
        Initialize the inventory participant.
        
        Args:
            inventory_manager: The inventory business logic manager
        """
        self.inventory = inventory_manager
        self.participant_id = InventoryConfig.PARTICIPANT_ID
        
        # Validate configuration
        config_errors = InventoryConfig.validate_configuration()
        if config_errors:
            raise ValueError(f"Inventory participant configuration invalid: {config_errors}")
    
    async def handle_prepare(self, request: PrepareRequest) -> PrepareResponse:
        """
        Handle PREPARE phase of 2PC protocol.
        
        During the prepare phase, the participant must:
        1. Check if the requested operation can be performed
        2. If YES: Reserve resources and guarantee ability to commit
        3. If NO: Explain why the operation cannot be performed
        4. Respond with vote and explanation
        
        Critical 2PC Rule: If participant votes YES, it MUST be able to commit
        when asked. Voting YES is a promise to the coordinator.
        
        Args:
            request: PREPARE request from coordinator
            
        Returns:
            PrepareResponse with vote (YES/NO) and explanation
        """
        tx_logger = TransactionLogger("inventory", request.transaction_id)
        tx_data = request.transaction_data
        
        try:
            # Extract business data from transaction
            product_id = tx_data.product_id
            quantity = tx_data.quantity
            
            # Log the prepare request
            tx_logger.log_phase_start("PREPARE", [self.participant_id])
            
            # === Simulate Behaviors for Testing ===
            
            # Simulate slow responses if configured
            if InventoryConfig.SIMULATE_SLOW_RESPONSES:
                await asyncio.sleep(InventoryConfig.SLOW_RESPONSE_DELAY_SECONDS)
            
            # Simulate random failures if configured
            if (InventoryConfig.RANDOM_FAILURE_PROBABILITY > 0 and 
                random.random() < InventoryConfig.RANDOM_FAILURE_PROBABILITY):
                vote = Vote.NO
                message = "Simulated random failure for testing"
                tx_logger.log_phase_end("PREPARE", "VOTE_NO", {"reason": "simulated_failure"})
                
                return PrepareResponse(
                    transaction_id=request.transaction_id,
                    participant_id=self.participant_id,
                    vote=vote,
                    message=message,
                    timestamp=datetime.now()
                )
            
            # === Business Logic Validation ===
            
            # Step 1: Check if product exists
            product = self.inventory.get_product(product_id)
            if not product:
                vote = Vote.NO
                message = f"Product {product_id} not found in inventory catalog"
                tx_logger.log_phase_end("PREPARE", "VOTE_NO", {"reason": "product_not_found"})
                
                return PrepareResponse(
                    transaction_id=request.transaction_id,
                    participant_id=self.participant_id,
                    vote=vote,
                    message=message,
                    timestamp=datetime.now()
                )
            
            # Step 2: Check if we can reserve the requested quantity
            can_reserve, reason = self.inventory.can_reserve(product_id, quantity)
            
            if not can_reserve:
                # Cannot fulfill request - vote NO
                vote = Vote.NO
                message = reason
                tx_logger.log_phase_end("PREPARE", "VOTE_NO", {
                    "reason": "insufficient_inventory",
                    "product_id": product_id,
                    "requested_quantity": quantity,
                    "available_quantity": self.inventory.get_available_quantity(product_id)
                })
                
                return PrepareResponse(
                    transaction_id=request.transaction_id,
                    participant_id=self.participant_id,
                    vote=vote,
                    message=message,
                    timestamp=datetime.now()
                )
            
            # Step 3: Create reservation and vote YES
            # This is the critical step - we're making a commitment!
            success, reservation_message = self.inventory.create_reservation(
                request.transaction_id, 
                product_id, 
                quantity
            )
            
            if success:
                # Reservation successful - vote YES
                vote = Vote.YES
                message = f"Reserved {quantity} units of {product.name} - {reservation_message}"
                tx_logger.log_phase_end("PREPARE", "VOTE_YES", {
                    "product_id": product_id,
                    "product_name": product.name,
                    "quantity": quantity,
                    "available_after_reservation": self.inventory.get_available_quantity(product_id)
                })
                
                return PrepareResponse(
                    transaction_id=request.transaction_id,
                    participant_id=self.participant_id,
                    vote=vote,
                    message=message,
                    timestamp=datetime.now()
                )
            else:
                # Reservation failed - vote NO
                vote = Vote.NO
                message = f"Failed to create reservation: {reservation_message}"
                tx_logger.log_phase_end("PREPARE", "VOTE_NO", {"reason": "reservation_failed"})
                
                return PrepareResponse(
                    transaction_id=request.transaction_id,
                    participant_id=self.participant_id,
                    vote=vote,
                    message=message,
                    timestamp=datetime.now()
                )
                
        except Exception as e:
            # Any unexpected error during prepare phase → vote NO
            error_msg = f"Unexpected error during prepare phase: {str(e)}"
            tx_logger.log_error(error_msg, "PREPARE")
            
            return PrepareResponse(
                transaction_id=request.transaction_id,
                participant_id=self.participant_id,
                vote=Vote.NO,
                message=error_msg,
                timestamp=datetime.now()
            )
    
    async def handle_commit(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """
        Handle COMMIT phase of 2PC protocol.
        
        During the commit phase, the participant must:
        1. Execute the operation permanently (reduce actual inventory)
        2. Release the reservation (no longer needed)
        3. Report success/failure to coordinator
        
        Critical 2PC Rule: Since we voted YES during prepare, we MUST be able
        to commit successfully. If commit fails, it indicates a serious problem.
        
        Args:
            request: COMMIT request from coordinator
            
        Returns:
            CommitAbortResponse indicating success/failure
        """
        tx_logger = TransactionLogger("inventory", request.transaction_id)
        
        try:
            tx_logger.log_phase_start("COMMIT", [self.participant_id])
            
            # Commit the reservation (reduce actual stock)
            success, message = self.inventory.commit_reservation(request.transaction_id)
            
            if success:
                # Successful commit
                tx_logger.log_phase_end("COMMIT", "SUCCESS", {"message": message})
                
                return CommitAbortResponse(
                    transaction_id=request.transaction_id,
                    participant_id=self.participant_id,
                    success=True,
                    message=message,
                    timestamp=datetime.now()
                )
            else:
                # Commit failed - this is serious!
                # We voted YES during prepare, so we promised we could commit
                error_msg = f"CRITICAL: Commit failed after YES vote - {message}"
                tx_logger.log_error(error_msg, "COMMIT")
                
                return CommitAbortResponse(
                    transaction_id=request.transaction_id,
                    participant_id=self.participant_id,
                    success=False,
                    message=error_msg,
                    timestamp=datetime.now()
                )
                
        except Exception as e:
            # Unexpected error during commit
            error_msg = f"CRITICAL: Unexpected error during commit phase: {str(e)}"
            tx_logger.log_error(error_msg, "COMMIT")
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=self.participant_id,
                success=False,
                message=error_msg,
                timestamp=datetime.now()
            )
    
    async def handle_abort(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """
        Handle ABORT phase of 2PC protocol.
        
        During the abort phase, the participant must:
        1. Release any reservations made during prepare phase
        2. Undo any preparatory work
        3. Return resources to their original state
        4. Report completion to coordinator
        
        Abort is generally a best-effort operation. Even if abort fails,
        the transaction is still considered aborted.
        
        Args:
            request: ABORT request from coordinator
            
        Returns:
            CommitAbortResponse indicating completion
        """
        tx_logger = TransactionLogger("inventory", request.transaction_id)
        
        try:
            tx_logger.log_phase_start("ABORT", [self.participant_id])
            
            # Abort the reservation (release reserved items)
            success, message = self.inventory.abort_reservation(request.transaction_id)
            
            # For abort, we always report success to coordinator
            # Even if the abort operation had issues, the transaction is aborted
            tx_logger.log_phase_end("ABORT", "SUCCESS", {"message": message})
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=self.participant_id,
                success=True,  # Always report success for abort
                message=message,
                timestamp=datetime.now()
            )
            
        except Exception as e:
            # Even if abort fails, we report success to coordinator
            # The transaction is still aborted
            error_msg = f"Error during abort phase (transaction still aborted): {str(e)}"
            tx_logger.log_error(error_msg, "ABORT")
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=self.participant_id,
                success=True,  # Always report success for abort
                message=error_msg,
                timestamp=datetime.now()
            )
    
    def get_participant_status(self) -> dict:
        """
        Get current status of this participant.
        
        This is useful for monitoring, debugging, and health checks.
        
        Returns:
            Dictionary with participant status information
        """
        inventory_summary = self.inventory.get_inventory_summary()
        
        return {
            "participant_id": self.participant_id,
            "participant_name": InventoryConfig.PARTICIPANT_NAME,
            "service_type": "inventory",
            "status": "healthy",
            "configuration": {
                "reservation_timeout_minutes": InventoryConfig.RESERVATION_TIMEOUT_MINUTES,
                "max_concurrent_reservations": InventoryConfig.MAX_CONCURRENT_RESERVATIONS,
                "allow_overbooking": InventoryConfig.ALLOW_OVERBOOKING,
                "simulate_slow_responses": InventoryConfig.SIMULATE_SLOW_RESPONSES,
                "random_failure_probability": InventoryConfig.RANDOM_FAILURE_PROBABILITY
            },
            "inventory_summary": inventory_summary["summary"],
            "active_reservations_count": len(inventory_summary["active_reservations"]),
            "timestamp": datetime.now().isoformat()
        }
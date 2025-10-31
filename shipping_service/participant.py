"""
Shipping Service 2PC Participant

This module implements the Two-Phase Commit (2PC) protocol participant
for the shipping service. It handles all 2PC-related communication with
the transaction coordinator and manages the shipping reservation lifecycle.

Key Components:
- ShippingParticipant: Main 2PC protocol handler
- Shipping-specific 2PC logic
- Transaction state management
- Error handling and logging

2PC Protocol Implementation:
1. PREPARE Phase: Create shipping reservation (vote YES/NO)
2. COMMIT Phase: Confirm shipping reservation (create booking)
3. ABORT Phase: Release shipping reservation (cancel hold)

The participant ensures that shipping operations are atomic and consistent
across the distributed transaction, following the 2PC protocol rules.
"""

from datetime import datetime
from typing import Optional

# Import shared models
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import PrepareRequest, PrepareResponse, CommitAbortRequest, CommitAbortResponse, Vote
from shared.utils import setup_logging, TransactionLogger

from config import ShippingConfig
from shipping import ShippingManager


class ShippingParticipant:
    """
    Two-Phase Commit (2PC) participant implementation for shipping management.
    
    This class handles all 2PC protocol interactions for the shipping service:
    - Receives and responds to coordinator messages
    - Manages shipping reservation lifecycle within transactions
    - Ensures shipping operations follow 2PC atomicity rules
    - Provides detailed logging and error handling
    
    2PC Shipping Flow:
    1. PREPARE: Create shipping reservation (temporary hold on delivery capacity)
    2. COMMIT: Confirm reservation (create actual shipping booking)
    3. ABORT: Release reservation (cancel hold)
    
    Key 2PC Rules for Shipping:
    - Vote YES only if shipping can be guaranteed to succeed
    - Never create actual bookings until COMMIT phase
    - Always honor reservation if we voted YES
    - Clean up reservations on ABORT
    """
    
    def __init__(self, shipping_manager: ShippingManager):
        """
        Initialize the shipping participant.
        
        Args:
            shipping_manager: Business logic manager for shipping operations
        """
        self.shipping_manager = shipping_manager
        self.logger = setup_logging("shipping-2pc")
        
        # Track participant state for monitoring
        self.participant_stats = {
            "total_prepares": 0,
            "total_commits": 0,
            "total_aborts": 0,
            "successful_prepares": 0,
            "successful_commits": 0,
            "successful_aborts": 0,
            "last_activity": None
        }
        
        self.logger.info(f"Shipping 2PC participant initialized as '{ShippingConfig.PARTICIPANT_ID}'")
    
    async def handle_prepare(self, request: PrepareRequest) -> PrepareResponse:
        """
        Handle the PREPARE phase of the 2PC protocol.
        
        This is the critical decision point where we vote YES or NO:
        - YES means "I can guarantee this shipping will succeed if committed"
        - NO means "I cannot fulfill this shipping request"
        
        Shipping-Specific Prepare Logic:
        1. Validate transaction data (shipping option, address)
        2. Check shipping option availability and capacity
        3. Validate delivery address and serviceability
        4. Create shipping reservation (temporary hold) if possible
        5. Vote YES if reservation created, NO if not
        
        Args:
            request: PREPARE request from coordinator
            
        Returns:
            PrepareResponse with YES/NO vote and explanation
        """
        # Update statistics
        self.participant_stats["total_prepares"] += 1
        self.participant_stats["last_activity"] = datetime.now()
        
        # Create transaction logger for detailed tracking
        tx_logger = TransactionLogger("shipping", request.transaction_id)
        tx_data = request.transaction_data
        
        try:
            # Extract shipping details from transaction data
            shipping_id = getattr(tx_data, 'shipping_id', ShippingConfig.get_default_shipping_id())
            
            # Create a simple address from transaction data
            # In a real system, this would be a properly structured address object
            address = {
                "street": getattr(tx_data, 'customer_address', "123 Main St"),
                "city": "San Francisco",
                "state": "CA",
                "zip_code": "94102"
            }
            
            tx_logger.log_phase_start("PREPARE", {
                "shipping_id": shipping_id,
                "address": address
            })
            
            # Log the prepare request
            self.logger.info(
                f"🔄 PREPARE request: TXN-{request.transaction_id[-8:]} | "
                f"Shipping: {shipping_id} | "
                f"Address: {address.get('city', 'Unknown')}, {address.get('state', 'Unknown')}"
            )
            
            # Attempt to create shipping reservation
            success, message = self.shipping_manager.create_reservation(
                request.transaction_id,
                shipping_id,
                address
            )
            
            if success:
                # Vote YES - we have successfully reserved shipping capacity
                vote = Vote.YES
                response_message = f"Shipping reserved: {message}"
                
                # Update success statistics
                self.participant_stats["successful_prepares"] += 1
                
                # Log successful prepare
                tx_logger.log_phase_end("PREPARE", "VOTE_YES", {
                    "shipping_id": shipping_id,
                    "address": address,
                    "message": message
                })
                
                self.logger.info(
                    f"✅ PREPARE - Vote YES: TXN-{request.transaction_id[-8:]} | "
                    f"Reason: {message}"
                )
            else:
                # Vote NO - we cannot reserve shipping for this request
                vote = Vote.NO
                response_message = f"Shipping reservation failed: {message}"
                
                # Log failed prepare
                tx_logger.log_phase_end("PREPARE", "VOTE_NO", {
                    "shipping_id": shipping_id,
                    "address": address,
                    "reason": message
                })
                
                self.logger.warning(
                    f"❌ PREPARE - Vote NO: TXN-{request.transaction_id[-8:]} | "
                    f"Reason: {message}"
                )
            
            return PrepareResponse(
                transaction_id=request.transaction_id,
                participant_id=ShippingConfig.PARTICIPANT_ID,
                vote=vote,
                message=response_message,
                timestamp=datetime.now()
            )
            
        except Exception as e:
            # Handle unexpected errors during prepare
            error_msg = f"Unexpected error during shipping prepare: {str(e)}"
            
            tx_logger.log_error(error_msg, "PREPARE")
            self.logger.error(f"💥 PREPARE error: TXN-{request.transaction_id[-8:]}: {error_msg}")
            
            # Always vote NO on errors to ensure transaction safety
            return PrepareResponse(
                transaction_id=request.transaction_id,
                participant_id=ShippingConfig.PARTICIPANT_ID,
                vote=Vote.NO,
                message=error_msg,
                timestamp=datetime.now()
            )
    
    async def handle_commit(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """
        Handle the COMMIT phase of the 2PC protocol.
        
        This is where we actually create the shipping booking by confirming
        the shipping reservation we created during the prepare phase.
        
        Shipping-Specific Commit Logic:
        1. Find the shipping reservation for this transaction
        2. Confirm the reservation (create actual shipping booking)
        3. Remove the reservation (now it's a confirmed booking)
        4. Report success/failure to coordinator
        
        Critical 2PC Rule:
        If we voted YES during prepare, we MUST succeed during commit.
        Commit failure indicates a serious system inconsistency.
        
        Args:
            request: COMMIT request from coordinator
            
        Returns:
            CommitAbortResponse indicating success/failure
        """
        # Update statistics
        self.participant_stats["total_commits"] += 1
        self.participant_stats["last_activity"] = datetime.now()
        
        # Create transaction logger
        tx_logger = TransactionLogger("shipping", request.transaction_id)
        
        try:
            tx_logger.log_phase_start("COMMIT", {})
            
            self.logger.info(f"🔄 COMMIT request: TXN-{request.transaction_id[-8:]}")
            
            # Confirm the shipping reservation
            success, message = self.shipping_manager.confirm_reservation(request.transaction_id)
            
            if success:
                # Update success statistics
                self.participant_stats["successful_commits"] += 1
                
                # Log successful commit
                tx_logger.log_phase_end("COMMIT", "SUCCESS", {"message": message})
                
                self.logger.info(
                    f"✅ COMMIT success: TXN-{request.transaction_id[-8:]} | "
                    f"Result: {message}"
                )
                
                response_message = f"Shipping booking confirmed: {message}"
            else:
                # CRITICAL: Commit failure after voting YES is a serious issue
                tx_logger.log_phase_end("COMMIT", "FAILURE", {"error": message})
                
                self.logger.error(
                    f"❌ COMMIT failure: TXN-{request.transaction_id[-8:]} | "
                    f"Error: {message} | "
                    f"⚠️ This is critical - we voted YES but cannot commit!"
                )
                
                response_message = f"Shipping booking failed: {message}"
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=ShippingConfig.PARTICIPANT_ID,
                success=success,
                message=response_message,
                timestamp=datetime.now()
            )
            
        except Exception as e:
            # Handle unexpected errors during commit
            error_msg = f"Unexpected error during shipping commit: {str(e)}"
            
            tx_logger.log_error(error_msg, "COMMIT")
            self.logger.error(f"💥 COMMIT error: TXN-{request.transaction_id[-8:]}: {error_msg}")
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=ShippingConfig.PARTICIPANT_ID,
                success=False,
                message=error_msg,
                timestamp=datetime.now()
            )
    
    async def handle_abort(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """
        Handle the ABORT phase of the 2PC protocol.
        
        This is where we cancel the shipping by releasing the reservation
        we created during the prepare phase. No actual booking is created.
        
        Shipping-Specific Abort Logic:
        1. Find the shipping reservation for this transaction
        2. Release the reservation (cancel the hold)
        3. Free up the shipping capacity
        4. Report completion to coordinator
        
        Important Notes:
        - Abort is always considered successful, even if cleanup has issues
        - The transaction is aborted regardless of minor cleanup problems
        - This operation should be idempotent (safe to call multiple times)
        
        Args:
            request: ABORT request from coordinator
            
        Returns:
            CommitAbortResponse indicating completion
        """
        # Update statistics
        self.participant_stats["total_aborts"] += 1
        self.participant_stats["last_activity"] = datetime.now()
        
        # Create transaction logger
        tx_logger = TransactionLogger("shipping", request.transaction_id)
        
        try:
            tx_logger.log_phase_start("ABORT", {})
            
            self.logger.info(f"🔄 ABORT request: TXN-{request.transaction_id[-8:]}")
            
            # Release the shipping reservation
            success, message = self.shipping_manager.release_reservation(request.transaction_id)
            
            # Update success statistics (abort is always considered successful)
            self.participant_stats["successful_aborts"] += 1
            
            # Log the abort (always successful)
            tx_logger.log_phase_end("ABORT", "SUCCESS", {"message": message})
            
            self.logger.info(
                f"✅ ABORT completed: TXN-{request.transaction_id[-8:]} | "
                f"Result: {message}"
            )
            
            response_message = f"Shipping reservation released: {message}"
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=ShippingConfig.PARTICIPANT_ID,
                success=True,  # Abort is always successful
                message=response_message,
                timestamp=datetime.now()
            )
            
        except Exception as e:
            # Even on errors, abort is considered successful
            # We log the error but don't fail the abort
            error_msg = f"Error during shipping abort (continuing): {str(e)}"
            
            tx_logger.log_error(error_msg, "ABORT")
            self.logger.warning(f"⚠️ ABORT error (non-critical): TXN-{request.transaction_id[-8:]}: {error_msg}")
            
            # Still report success - the transaction is aborted regardless
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=ShippingConfig.PARTICIPANT_ID,
                success=True,
                message=f"Shipping abort completed with warnings: {error_msg}",
                timestamp=datetime.now()
            )
    
    def get_participant_status(self) -> dict:
        """
        Get comprehensive status information for this 2PC participant.
        
        This provides insight into the participant's configuration,
        performance, and current operational state.
        
        Returns:
            Detailed participant status information
        """
        shipping_summary = self.shipping_manager.get_shipping_summary()
        
        # Calculate success rates
        prepare_success_rate = (
            (self.participant_stats["successful_prepares"] / self.participant_stats["total_prepares"] * 100)
            if self.participant_stats["total_prepares"] > 0 else 100.0
        )
        
        commit_success_rate = (
            (self.participant_stats["successful_commits"] / self.participant_stats["total_commits"] * 100)
            if self.participant_stats["total_commits"] > 0 else 100.0
        )
        
        abort_success_rate = (
            (self.participant_stats["successful_aborts"] / self.participant_stats["total_aborts"] * 100)
            if self.participant_stats["total_aborts"] > 0 else 100.0
        )
        
        return {
            "participant_info": {
                "participant_id": ShippingConfig.PARTICIPANT_ID,
                "service_name": ShippingConfig.SERVICE_NAME,
                "service_port": ShippingConfig.SERVICE_PORT,
                "protocol_version": "2PC-1.0"
            },
            "participant_statistics": {
                **self.participant_stats,
                "success_rates": {
                    "prepare_success_rate": round(prepare_success_rate, 2),
                    "commit_success_rate": round(commit_success_rate, 2),
                    "abort_success_rate": round(abort_success_rate, 2)
                }
            },
            "shipping_system_status": shipping_summary,
            "configuration": {
                "reservation_timeout_minutes": ShippingConfig.RESERVATION_TIMEOUT_MINUTES,
                "max_daily_deliveries": ShippingConfig.MAX_DAILY_DELIVERIES,
                "min_delivery_lead_time_hours": ShippingConfig.MIN_DELIVERY_LEAD_TIME_HOURS,
                "allow_weekend_delivery": ShippingConfig.ALLOW_WEEKEND_DELIVERY,
                "allow_same_day_delivery": ShippingConfig.ALLOW_SAME_DAY_DELIVERY,
                "delivery_hours": {
                    "start": ShippingConfig.DELIVERY_START_HOUR,
                    "end": ShippingConfig.DELIVERY_END_HOUR,
                    "lunch_break": f"{ShippingConfig.LUNCH_BREAK_START}-{ShippingConfig.LUNCH_BREAK_END}"
                }
            },
            "health_indicators": {
                "has_available_shipping_options": len(shipping_summary["shipping_options"]) > 0,
                "has_expired_reservations": any(
                    reservation["is_expired"] for reservation in shipping_summary["active_reservations"]
                ),
                "low_capacity_utilization": shipping_summary["service_status"]["total_reserved_capacity"] < 10,
                "system_responsive": True  # If we can generate this status, system is responsive
            }
        }
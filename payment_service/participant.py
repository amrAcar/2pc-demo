"""
Payment Service 2PC Participant - Simple Demo Version
"""

from datetime import datetime

# Import shared models
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import PrepareRequest, PrepareResponse, CommitAbortRequest, CommitAbortResponse, Vote
from config import PaymentConfig
from payment import PaymentProcessor


class PaymentParticipant:
    """Simple 2PC participant for payment processing."""
    
    def __init__(self, payment_processor: PaymentProcessor):
        self.payment_processor = payment_processor
        
    async def handle_prepare(self, request: PrepareRequest) -> PrepareResponse:
        """PREPARE: Try to authorize payment, vote YES/NO"""
        tx_data = request.order_data
        
        # Try to authorize the payment
        success, message = self.payment_processor.create_authorization(
            request.transaction_id, 
            tx_data.total_amount,
            PaymentConfig.get_default_payment_id()
        )
        
        vote = Vote.YES if success else Vote.NO
        
        return PrepareResponse(
            vote=vote,
            message=message,
            participant_id=PaymentConfig.PARTICIPANT_ID
        )
    
    async def handle_commit(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """COMMIT: Capture the payment (charge customer)"""
        
        success, message = self.payment_processor.capture_payment(request.transaction_id)
        
        return CommitAbortResponse(
            success=success,
            message=message,
            participant_id=PaymentConfig.PARTICIPANT_ID
        )
    
    async def handle_abort(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """ABORT: Release the payment authorization"""
        
        success, message = self.payment_processor.release_authorization(request.transaction_id)
        
        return CommitAbortResponse(
            success=True,  # Abort always succeeds
            message=message,
            participant_id=PaymentConfig.PARTICIPANT_ID
        )
    
    def get_status(self) -> dict:
        """Simple status for demo"""
        return {
            "participant_id": PaymentConfig.PARTICIPANT_ID,
            "payment_methods": self.payment_processor.get_available_payment_methods(),
            "active_authorizations": len(self.payment_processor.authorizations)
        }

from datetime import datetime

# Import shared models
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import PrepareRequest, PrepareResponse, CommitAbortRequest, CommitAbortResponse, Vote
from config import PaymentConfig
from payment import PaymentProcessor


class PaymentParticipant:
    """Simple 2PC participant for payment processing."""
    
    def __init__(self, payment_processor: PaymentProcessor):
        self.payment_processor = payment_processor
        
    async def handle_prepare(self, request: PrepareRequest) -> PrepareResponse:
        """PREPARE: Try to authorize payment, vote YES/NO"""
        tx_data = request.order_data
        
        # Try to authorize the payment
        success, message = self.payment_processor.create_authorization(
            request.transaction_id, 
            tx_data.total_amount,
            PaymentConfig.get_default_payment_id()
        )
        
        vote = Vote.YES if success else Vote.NO
        
        return PrepareResponse(
            vote=vote,
            message=message,
            participant_id=PaymentConfig.PARTICIPANT_ID
        )
    
    async def handle_commit(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """COMMIT: Capture the payment (charge customer)"""
        
        success, message = self.payment_processor.capture_payment(request.transaction_id)
        
        return CommitAbortResponse(
            success=success,
            message=message,
            participant_id=PaymentConfig.PARTICIPANT_ID
        )
    
    async def handle_abort(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """ABORT: Release the payment authorization"""
        
        success, message = self.payment_processor.release_authorization(request.transaction_id)
        
        return CommitAbortResponse(
            success=True,  # Abort always succeeds
            message=message,
            participant_id=PaymentConfig.PARTICIPANT_ID
        )
    
    def get_status(self) -> dict:
        """Simple status for demo"""
        return {
            "participant_id": PaymentConfig.PARTICIPANT_ID,
            "payment_methods": self.payment_processor.get_available_payment_methods(),
            "active_authorizations": len(self.payment_processor.authorizations)
        }
        # Update statistics
        self.participant_stats["total_prepares"] += 1
        self.participant_stats["last_activity"] = datetime.now()
        
        # Create transaction logger for detailed tracking
        tx_logger = TransactionLogger("payment", request.transaction_id)
        tx_data = request.transaction_data
        
        try:
            tx_logger.log_phase_start("PREPARE", {
                "amount": tx_data.total_amount,
                "payment_id": getattr(tx_data, 'payment_id', PaymentConfig.get_default_payment_id())
            })
            
            # Extract payment details from transaction data
            amount = tx_data.total_amount
            payment_id = getattr(tx_data, 'payment_id', PaymentConfig.get_default_payment_id())
            
            # Log the prepare request
            self.logger.info(
                f"🔄 PREPARE request: TXN-{request.transaction_id[-8:]} | "
                f"Amount {PaymentConfig.format_currency(amount)} | "
                f"Payment ID: {payment_id}"
            )
            
            # Attempt to create payment authorization
            success, message = self.payment_processor.create_authorization(
                request.transaction_id, 
                amount, 
                payment_id
            )
            
            if success:
                # Vote YES - we have successfully authorized the payment
                vote = Vote.YES
                response_message = f"Payment authorized: {message}"
                
                # Update success statistics
                self.participant_stats["successful_prepares"] += 1
                
                # Log successful prepare
                tx_logger.log_phase_end("PREPARE", "VOTE_YES", {
                    "amount": amount,
                    "payment_id": payment_id,
                    "message": message
                })
                
                self.logger.info(
                    f"✅ PREPARE - Vote YES: TXN-{request.transaction_id[-8:]} | "
                    f"Reason: {message}"
                )
            else:
                # Vote NO - we cannot authorize this payment
                vote = Vote.NO
                response_message = f"Payment authorization failed: {message}"
                
                # Log failed prepare
                tx_logger.log_phase_end("PREPARE", "VOTE_NO", {
                    "amount": amount,
                    "payment_id": payment_id,
                    "reason": message
                })
                
                self.logger.warning(
                    f"❌ PREPARE - Vote NO: TXN-{request.transaction_id[-8:]} | "
                    f"Reason: {message}"
                )
            
            return PrepareResponse(
                transaction_id=request.transaction_id,
                participant_id=PaymentConfig.PARTICIPANT_ID,
                vote=vote,
                message=response_message,
                timestamp=datetime.now()
            )
            
        except Exception as e:
            # Handle unexpected errors during prepare
            error_msg = f"Unexpected error during payment prepare: {str(e)}"
            
            tx_logger.log_error(error_msg, "PREPARE")
            self.logger.error(f"💥 PREPARE error: TXN-{request.transaction_id[-8:]}: {error_msg}")
            
            # Always vote NO on errors to ensure transaction safety
            return PrepareResponse(
                transaction_id=request.transaction_id,
                participant_id=PaymentConfig.PARTICIPANT_ID,
                vote=Vote.NO,
                message=error_msg,
                timestamp=datetime.now()
            )
    
    async def handle_commit(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """
        Handle the COMMIT phase of the 2PC protocol.
        
        This is where we actually charge the customer by capturing
        the payment authorization we created during the prepare phase.
        
        Payment-Specific Commit Logic:
        1. Find the payment authorization for this transaction
        2. Capture the authorization (charge the customer)
        3. Remove the authorization (no longer needed)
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
        tx_logger = TransactionLogger("payment", request.transaction_id)
        
        try:
            tx_logger.log_phase_start("COMMIT", {})
            
            self.logger.info(f"🔄 COMMIT request: TXN-{request.transaction_id[-8:]}")
            
            # Capture the payment authorization
            success, message = self.payment_processor.capture_payment(request.transaction_id)
            
            if success:
                # Update success statistics
                self.participant_stats["successful_commits"] += 1
                
                # Log successful commit
                tx_logger.log_phase_end("COMMIT", "SUCCESS", {"message": message})
                
                self.logger.info(
                    f"✅ COMMIT success: TXN-{request.transaction_id[-8:]} | "
                    f"Result: {message}"
                )
                
                response_message = f"Payment committed successfully: {message}"
            else:
                # CRITICAL: Commit failure after voting YES is a serious issue
                tx_logger.log_phase_end("COMMIT", "FAILURE", {"error": message})
                
                self.logger.error(
                    f"❌ COMMIT failure: TXN-{request.transaction_id[-8:]} | "
                    f"Error: {message} | "
                    f"⚠️ This is critical - we voted YES but cannot commit!"
                )
                
                response_message = f"Payment commit failed: {message}"
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=PaymentConfig.PARTICIPANT_ID,
                success=success,
                message=response_message,
                timestamp=datetime.now()
            )
            
        except Exception as e:
            # Handle unexpected errors during commit
            error_msg = f"Unexpected error during payment commit: {str(e)}"
            
            tx_logger.log_error(error_msg, "COMMIT")
            self.logger.error(f"💥 COMMIT error: TXN-{request.transaction_id[-8:]}: {error_msg}")
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=PaymentConfig.PARTICIPANT_ID,
                success=False,
                message=error_msg,
                timestamp=datetime.now()
            )
    
    async def handle_abort(self, request: CommitAbortRequest) -> CommitAbortResponse:
        """
        Handle the ABORT phase of the 2PC protocol.
        
        This is where we cancel the payment by releasing the authorization
        we created during the prepare phase. The customer is not charged.
        
        Payment-Specific Abort Logic:
        1. Find the payment authorization for this transaction
        2. Release the authorization (cancel the hold)
        3. Free up the customer's funds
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
        tx_logger = TransactionLogger("payment", request.transaction_id)
        
        try:
            tx_logger.log_phase_start("ABORT", {})
            
            self.logger.info(f"🔄 ABORT request: TXN-{request.transaction_id[-8:]}")
            
            # Release the payment authorization
            success, message = self.payment_processor.release_authorization(request.transaction_id)
            
            # Update success statistics (abort is always considered successful)
            self.participant_stats["successful_aborts"] += 1
            
            # Log the abort (always successful)
            tx_logger.log_phase_end("ABORT", "SUCCESS", {"message": message})
            
            self.logger.info(
                f"✅ ABORT completed: TXN-{request.transaction_id[-8:]} | "
                f"Result: {message}"
            )
            
            response_message = f"Payment authorization released: {message}"
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=PaymentConfig.PARTICIPANT_ID,
                success=True,  # Abort is always successful
                message=response_message,
                timestamp=datetime.now()
            )
            
        except Exception as e:
            # Even on errors, abort is considered successful
            # We log the error but don't fail the abort
            error_msg = f"Error during payment abort (continuing): {str(e)}"
            
            tx_logger.log_error(error_msg, "ABORT")
            self.logger.warning(f"⚠️ ABORT error (non-critical): TXN-{request.transaction_id[-8:]}: {error_msg}")
            
            # Still report success - the transaction is aborted regardless
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=PaymentConfig.PARTICIPANT_ID,
                success=True,
                message=f"Payment abort completed with warnings: {error_msg}",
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
        payment_summary = self.payment_processor.get_payment_summary()
        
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
                "participant_id": PaymentConfig.PARTICIPANT_ID,
                "service_name": PaymentConfig.SERVICE_NAME,
                "service_port": PaymentConfig.SERVICE_PORT,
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
            "payment_system_status": payment_summary,
            "configuration": {
                "authorization_timeout_minutes": PaymentConfig.AUTHORIZATION_TIMEOUT_MINUTES,
                "max_authorization_amount": float(PaymentConfig.MAX_AUTHORIZATION_AMOUNT),
                "min_authorization_amount": float(PaymentConfig.MIN_AUTHORIZATION_AMOUNT),
                "fraud_detection_enabled": PaymentConfig.ENABLE_FRAUD_DETECTION,
                "cvv_validation_required": PaymentConfig.REQUIRE_CVV_VALIDATION
            },
            "health_indicators": {
                "has_active_payment_methods": len(payment_summary["payment_methods"]) > 0,
                "has_expired_authorizations": any(
                    auth["is_expired"] for auth in payment_summary["active_authorizations"]
                ),
                "authorization_utilization_low": payment_summary["service_status"]["total_authorized_amount"] < 1000.0,
                "system_responsive": True  # If we can generate this status, system is responsive
            }
        }
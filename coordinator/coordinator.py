"""
2PC Coordinator Protocol Implementation

This module contains the core logic for executing the Two-Phase Commit protocol
as a coordinator. It handles the complete transaction lifecycle from initiation
through final completion or abort.

Key Concepts:
1. Phase 1 (PREPARE): Send PREPARE to all participants, collect votes
2. Phase 2 (COMMIT/ABORT): Based on votes, send COMMIT or ABORT to all participants
3. Timeout Handling: Prevent indefinite blocking when participants fail
4. Error Recovery: Handle network failures and participant crashes
5. Atomicity: Ensure all-or-nothing semantics across distributed services

Protocol Rules:
- ALL participants must vote YES for transaction to commit
- ANY participant voting NO or timing out forces abort
- Coordinator makes unilateral decision in Phase 2
- Participants must honor coordinator's decision
"""

import asyncio
import httpx
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from contextlib import asynccontextmanager

from shared.models import (
    TransactionRequest, PrepareRequest, PrepareResponse,
    CommitAbortRequest, CommitAbortResponse, Vote, TransactionState
)
from shared.utils import TransactionLogger, generate_transaction_id

from config import CoordinatorConfig
from models import CoordinatorTransaction


class TwoPhaseCommitCoordinator:
    """
    Implementation of the Two-Phase Commit protocol coordinator.
    
    The coordinator is responsible for:
    1. Managing the complete 2PC protocol lifecycle
    2. Communicating with all participants
    3. Making commit/abort decisions based on participant votes
    4. Handling failures, timeouts, and recovery scenarios
    5. Ensuring transaction atomicity across all participants
    
    This implementation follows the textbook 2PC algorithm:
    
    Phase 1 (PREPARE):
    1. Send PREPARE message to all participants
    2. Wait for votes (YES/NO) from all participants (with timeout)
    3. If ALL vote YES → proceed to commit phase
    4. If ANY vote NO or timeout → proceed to abort phase
    
    Phase 2 (COMMIT/ABORT):
    1. Send COMMIT or ABORT message to all participants
    2. Wait for acknowledgments from all participants
    3. Mark transaction as COMMITTED or ABORTED
    """
    
    def __init__(self):
        """
        Initialize the 2PC coordinator.
        
        Sets up:
        - HTTP client for participant communication
        - Transaction storage
        - Participant registry
        - Logging infrastructure
        """
        # Active transactions (transaction_id -> CoordinatorTransaction)
        self.transactions: Dict[str, CoordinatorTransaction] = {}
        
        # HTTP client for communicating with participants
        # Using a persistent client improves performance for multiple requests
        self.http_client = httpx.AsyncClient(
            timeout=CoordinatorConfig.PARTICIPANT_REQUEST_TIMEOUT_SECONDS
        )
        
        # Participant registry (participant_id -> ParticipantInfo)
        self.participants = {p.id: p for p in CoordinatorConfig.PARTICIPANTS}
        
        # Validate configuration on startup
        config_errors = CoordinatorConfig.validate_configuration()
        if config_errors:
            raise ValueError(f"Coordinator configuration invalid: {config_errors}")
        
        print(f"2PC Coordinator initialized with {len(self.participants)} participants:")
        for participant in self.participants.values():
            print(f"  - {participant.name} ({participant.id}) at {participant.url}")
    
    async def start_transaction(self, transaction_data: TransactionRequest) -> CoordinatorTransaction:
        """
        Start a new distributed transaction.
        
        This creates a new transaction record and initializes it in the INIT state.
        The actual 2PC protocol execution happens separately via execute_2pc().
        
        Args:
            transaction_data: The transaction details and business data
            
        Returns:
            CoordinatorTransaction object representing the new transaction
        """
        # Generate unique transaction ID
        transaction_id = generate_transaction_id()
        
        # Create transaction object with all participants
        transaction = CoordinatorTransaction(
            transaction_id=transaction_id,
            order_id=transaction_data.order_id,
            transaction_data=transaction_data,
            participants=list(self.participants.values()),
            timeout_seconds=CoordinatorConfig.PREPARE_PHASE_TIMEOUT_SECONDS
        )
        
        # Store transaction for tracking
        self.transactions[transaction_id] = transaction
        
        # Log transaction creation
        tx_logger = TransactionLogger("coordinator", transaction_id)
        tx_logger.log_phase_start("INIT", list(self.participants.keys()))
        
        print(f"Started new transaction {transaction_id} for order {transaction_data.order_id}")
        
        return transaction
    
    async def execute_2pc(self, transaction_id: str) -> bool:
        """
        Execute the complete Two-Phase Commit protocol for a transaction.
        
        This is the main entry point for 2PC execution. It coordinates the
        entire protocol from start to finish, handling both success and failure cases.
        
        Args:
            transaction_id: ID of transaction to execute
            
        Returns:
            True if transaction committed successfully, False if aborted
            
        Raises:
            ValueError: If transaction not found
            RuntimeError: If transaction is in invalid state for 2PC execution
        """
        transaction = self.transactions.get(transaction_id)
        if not transaction:
            raise ValueError(f"Transaction {transaction_id} not found")
        
        if transaction.state != TransactionState.INIT:
            raise RuntimeError(f"Transaction {transaction_id} is in {transaction.state}, expected INIT")
        
        tx_logger = TransactionLogger("coordinator", transaction_id)
        
        try:
            # === PHASE 1: PREPARE ===
            tx_logger.log_phase_start("2PC_EXECUTION", list(self.participants.keys()))
            
            prepare_success = await self._execute_prepare_phase(transaction, tx_logger)
            
            if prepare_success:
                # All participants voted YES → proceed with commit
                transaction.set_coordinator_decision("COMMIT", "All participants voted YES")
                tx_logger.log_decision("COMMIT", "Unanimous YES votes received")
                
                # === PHASE 2: COMMIT ===
                commit_success = await self._execute_commit_phase(transaction, tx_logger)
                
                if commit_success:
                    print(f"✅ Transaction {transaction_id} COMMITTED successfully")
                    return True
                else:
                    # Commit phase failed - this is a serious issue in 2PC
                    # In production, this would require manual intervention
                    print(f"❌ Transaction {transaction_id} COMMIT phase failed - inconsistent state possible")
                    transaction.error_message = "COMMIT phase failed - manual recovery may be required"
                    return False
            else:
                # One or more participants voted NO or timed out → abort
                voting_summary = transaction.get_voting_summary()
                reason = f"Received {voting_summary['no_votes']} NO votes and {voting_summary['timeout_votes']} timeouts"
                
                transaction.set_coordinator_decision("ABORT", reason)
                tx_logger.log_decision("ABORT", reason)
                
                # === PHASE 2: ABORT ===
                await self._execute_abort_phase(transaction, tx_logger)
                
                print(f"❌ Transaction {transaction_id} ABORTED - {reason}")
                return False
                
        except Exception as e:
            # Any unexpected error during 2PC execution forces abort
            error_msg = f"Unexpected error during 2PC execution: {str(e)}"
            tx_logger.log_error(error_msg, "EXECUTION")
            
            transaction.error_message = error_msg
            transaction.set_coordinator_decision("ABORT", "Coordinator error during execution")
            
            # Attempt to notify participants to abort (best effort)
            await self._execute_abort_phase(transaction, tx_logger)
            
            print(f"❌ Transaction {transaction_id} ABORTED due to coordinator error: {str(e)}")
            return False
    
    async def _execute_prepare_phase(self, transaction: CoordinatorTransaction, 
                                   tx_logger: TransactionLogger) -> bool:
        """
        Execute Phase 1 of 2PC: PREPARE phase.
        
        This phase:
        1. Transitions transaction to PREPARING state
        2. Sends PREPARE message to all participants in parallel
        3. Collects votes from all participants (with timeout)
        4. Determines if transaction should commit or abort
        
        Args:
            transaction: Transaction to execute prepare phase for
            tx_logger: Logger for this transaction
            
        Returns:
            True if all participants voted YES, False otherwise
        """
        # Transition to PREPARING state
        transaction.transition_to_state(
            TransactionState.PREPARING, 
            f"Starting PREPARE phase with {len(transaction.participants)} participants"
        )
        
        tx_logger.log_phase_start("PREPARE", list(transaction.participants.keys()))
        
        # Create PREPARE request with transaction data
        prepare_request = PrepareRequest(
            transaction_id=transaction.transaction_id,
            transaction_data=transaction.transaction_data
        )
        
        print(f"📤 Sending PREPARE to {len(transaction.participants)} participants...")
        
        # Send PREPARE to all participants in parallel
        # This is more efficient than sequential requests
        prepare_tasks = []
        for participant_id in transaction.participants.keys():
            task = self._send_prepare_to_participant(participant_id, prepare_request, tx_logger)
            prepare_tasks.append(task)
        
        # Wait for all responses or timeout
        # Using asyncio.gather with return_exceptions=True ensures we get results
        # from all participants, even if some fail
        try:
            # Set a timeout for the entire prepare phase
            responses = await asyncio.wait_for(
                asyncio.gather(*prepare_tasks, return_exceptions=True),
                timeout=CoordinatorConfig.PREPARE_PHASE_TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError:
            # Global prepare phase timeout - mark remaining participants as timed out
            print(f"⏰ PREPARE phase timed out after {CoordinatorConfig.PREPARE_PHASE_TIMEOUT_SECONDS} seconds")
            responses = [None] * len(prepare_tasks)  # Will be handled as timeouts below
        
        # Process all participant responses
        participant_ids = list(transaction.participants.keys())
        all_voted_yes = True
        
        for i, response in enumerate(responses):
            participant_id = participant_ids[i]
            participant_name = transaction.participants[participant_id].name
            
            if isinstance(response, Exception):
                # Network error or other exception
                vote = Vote.TIMEOUT
                message = f"Network error: {str(response)}"
                tx_logger.log_participant_response(participant_id, vote.value, message)
                all_voted_yes = False
                
                # Create a timeout response for consistent handling
                response = PrepareResponse(
                    transaction_id=transaction.transaction_id,
                    participant_id=participant_id,
                    vote=vote,
                    message=message,
                    timestamp=datetime.now()
                )
            elif response is None:
                # Global timeout case
                vote = Vote.TIMEOUT
                message = "Prepare phase global timeout"
                tx_logger.log_participant_response(participant_id, vote.value, message)
                all_voted_yes = False
                
                response = PrepareResponse(
                    transaction_id=transaction.transaction_id,
                    participant_id=participant_id,
                    vote=vote,
                    message=message,
                    timestamp=datetime.now()
                )
            else:
                # Valid response received
                vote = response.vote
                message = response.message or ""
                tx_logger.log_participant_response(participant_id, vote.value, message)
                
                if vote != Vote.YES:
                    all_voted_yes = False
            
            # Record the response in transaction state
            transaction.record_participant_prepare_response(participant_id, response)
            
            # Log participant response for debugging
            status_emoji = "✅" if vote == Vote.YES else "❌" if vote == Vote.NO else "⏰"
            print(f"  {status_emoji} {participant_name}: {vote.value} - {message}")
        
        # Update transaction state to PREPARED
        transaction.transition_to_state(
            TransactionState.PREPARED,
            f"PREPARE phase completed - all_yes={all_voted_yes}"
        )
        
        # Log prepare phase results
        voting_summary = transaction.get_voting_summary()
        tx_logger.log_phase_end("PREPARE", "COMPLETED", {
            "all_voted_yes": all_voted_yes,
            "voting_summary": voting_summary
        })
        
        print(f"📊 PREPARE phase results: {voting_summary['yes_votes']} YES, "
              f"{voting_summary['no_votes']} NO, {voting_summary['timeout_votes']} TIMEOUT")
        
        return all_voted_yes
    
    async def _send_prepare_to_participant(self, participant_id: str, request: PrepareRequest,
                                         tx_logger: TransactionLogger) -> PrepareResponse:
        """
        Send PREPARE message to a single participant.
        
        This handles the HTTP communication with one participant, including
        error handling and timeout management.
        
        Args:
            participant_id: ID of participant to send to
            request: PREPARE request to send
            tx_logger: Logger for this transaction
            
        Returns:
            PrepareResponse from participant (or error response if failed)
        """
        participant = self.participants[participant_id]
        prepare_url = f"{participant.url}/prepare"
        
        try:
            print(f"  → Sending PREPARE to {participant.name} at {prepare_url}")
            
            # Send HTTP POST request to participant's prepare endpoint
            response = await self.http_client.post(
                prepare_url, 
                json=request.dict(),
                timeout=participant.timeout_seconds
            )
            
            # Check for HTTP errors (4xx, 5xx)
            response.raise_for_status()
            
            # Parse JSON response into PrepareResponse object
            response_data = response.json()
            prepare_response = PrepareResponse(**response_data)
            
            print(f"  ← Received {prepare_response.vote.value} from {participant.name}")
            
            return prepare_response
            
        except httpx.TimeoutException:
            # Participant took too long to respond
            error_msg = f"Timeout waiting for {participant.name} (>{participant.timeout_seconds}s)"
            print(f"  ⏰ {error_msg}")
            
            return PrepareResponse(
                transaction_id=request.transaction_id,
                participant_id=participant_id,
                vote=Vote.TIMEOUT,
                message=error_msg,
                timestamp=datetime.now()
            )
            
        except httpx.HTTPStatusError as e:
            # HTTP error response (4xx, 5xx)
            error_msg = f"HTTP error from {participant.name}: {e.response.status_code}"
            print(f"  ❌ {error_msg}")
            
            return PrepareResponse(
                transaction_id=request.transaction_id,
                participant_id=participant_id,
                vote=Vote.NO,
                message=error_msg,
                timestamp=datetime.now()
            )
            
        except Exception as e:
            # Any other error (network, parsing, etc.)
            error_msg = f"Error communicating with {participant.name}: {str(e)}"
            print(f"  ❌ {error_msg}")
            
            return PrepareResponse(
                transaction_id=request.transaction_id,
                participant_id=participant_id,
                vote=Vote.NO,
                message=error_msg,
                timestamp=datetime.now()
            )
    
    async def _execute_commit_phase(self, transaction: CoordinatorTransaction,
                                  tx_logger: TransactionLogger) -> bool:
        """
        Execute Phase 2 of 2PC: COMMIT phase.
        
        This phase:
        1. Transitions transaction to COMMITTING state
        2. Sends COMMIT message to all participants in parallel
        3. Waits for acknowledgments from all participants
        4. Marks transaction as COMMITTED
        
        Args:
            transaction: Transaction to execute commit phase for
            tx_logger: Logger for this transaction
            
        Returns:
            True if all participants acknowledged successfully
        """
        # Transition to COMMITTING state
        transaction.transition_to_state(
            TransactionState.COMMITTING,
            "Starting COMMIT phase - all participants voted YES"
        )
        
        tx_logger.log_phase_start("COMMIT", list(transaction.participants.keys()))
        
        print(f"📤 Sending COMMIT to {len(transaction.participants)} participants...")
        
        # Send COMMIT to all participants in parallel
        commit_success = await self._send_commit_abort_to_all_participants(
            transaction, "COMMIT", tx_logger
        )
        
        if commit_success:
            # All participants acknowledged successfully
            transaction.transition_to_state(
                TransactionState.COMMITTED,
                "All participants acknowledged COMMIT"
            )
            tx_logger.log_phase_end("COMMIT", "SUCCESS")
            print("✅ All participants confirmed COMMIT")
            return True
        else:
            # Some participants failed to acknowledge
            # This is a serious issue - we're in an inconsistent state
            transaction.transition_to_state(
                TransactionState.ABORTED,  # Mark as aborted due to partial failure
                "Some participants failed to acknowledge COMMIT"
            )
            tx_logger.log_phase_end("COMMIT", "PARTIAL_FAILURE")
            print("❌ Some participants failed to acknowledge COMMIT - inconsistent state!")
            return False
    
    async def _execute_abort_phase(self, transaction: CoordinatorTransaction,
                                 tx_logger: TransactionLogger):
        """
        Execute Phase 2 of 2PC: ABORT phase.
        
        This phase:
        1. Transitions transaction to ABORTED state
        2. Sends ABORT message to all participants in parallel
        3. Waits for acknowledgments from all participants (best effort)
        
        Args:
            transaction: Transaction to execute abort phase for
            tx_logger: Logger for this transaction
        """
        # Transition to ABORTED state
        transaction.transition_to_state(
            TransactionState.ABORTED,
            "Transaction aborted - releasing all reserved resources"
        )
        
        tx_logger.log_phase_start("ABORT", list(transaction.participants.keys()))
        
        print(f"📤 Sending ABORT to {len(transaction.participants)} participants...")
        
        # Send ABORT to all participants in parallel
        # For abort, we do best effort - even if some participants don't respond,
        # we still consider the transaction aborted
        await self._send_commit_abort_to_all_participants(
            transaction, "ABORT", tx_logger
        )
        
        tx_logger.log_phase_end("ABORT", "COMPLETED")
        print("✅ ABORT notifications sent to all participants")
    
    async def _send_commit_abort_to_all_participants(self, transaction: CoordinatorTransaction,
                                                   decision: str, tx_logger: TransactionLogger) -> bool:
        """
        Send COMMIT or ABORT message to all participants.
        
        Args:
            transaction: Transaction to send decision for
            decision: "COMMIT" or "ABORT"
            tx_logger: Logger for this transaction
            
        Returns:
            True if all participants acknowledged successfully
        """
        # Create request object
        request = CommitAbortRequest(transaction_id=transaction.transaction_id)
        
        # Send to all participants in parallel
        tasks = []
        for participant_id in transaction.participants.keys():
            task = self._send_commit_abort_to_participant(
                participant_id, request, decision, tx_logger
            )
            tasks.append(task)
        
        # Wait for all responses
        try:
            responses = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=CoordinatorConfig.COMMIT_PHASE_TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError:
            print(f"⏰ {decision} phase timed out after {CoordinatorConfig.COMMIT_PHASE_TIMEOUT_SECONDS} seconds")
            return False
        
        # Process responses
        all_acknowledged = True
        participant_ids = list(transaction.participants.keys())
        
        for i, response in enumerate(responses):
            participant_id = participant_ids[i]
            participant_name = transaction.participants[participant_id].name
            
            if isinstance(response, Exception):
                print(f"  ❌ {participant_name}: Error - {str(response)}")
                all_acknowledged = False
            elif isinstance(response, CommitAbortResponse):
                if response.success:
                    print(f"  ✅ {participant_name}: Acknowledged {decision}")
                    transaction.record_participant_commit_abort_response(participant_id, response)
                else:
                    print(f"  ❌ {participant_name}: Failed to {decision} - {response.message}")
                    all_acknowledged = False
            else:
                print(f"  ❌ {participant_name}: Invalid response")
                all_acknowledged = False
        
        return all_acknowledged
    
    async def _send_commit_abort_to_participant(self, participant_id: str, request: CommitAbortRequest,
                                              decision: str, tx_logger: TransactionLogger) -> CommitAbortResponse:
        """
        Send COMMIT or ABORT message to a single participant.
        
        Args:
            participant_id: ID of participant to send to
            request: Request object to send
            decision: "COMMIT" or "ABORT"
            tx_logger: Logger for this transaction
            
        Returns:
            CommitAbortResponse from participant
        """
        participant = self.participants[participant_id]
        
        # Determine endpoint based on decision
        endpoint = "commit" if decision == "COMMIT" else "abort"
        url = f"{participant.url}/{endpoint}"
        
        try:
            print(f"  → Sending {decision} to {participant.name}")
            
            response = await self.http_client.post(
                url,
                json=request.dict(),
                timeout=participant.timeout_seconds
            )
            
            response.raise_for_status()
            response_data = response.json()
            
            return CommitAbortResponse(**response_data)
            
        except Exception as e:
            error_msg = f"Error sending {decision} to {participant.name}: {str(e)}"
            
            return CommitAbortResponse(
                transaction_id=request.transaction_id,
                participant_id=participant_id,
                success=False,
                message=error_msg,
                timestamp=datetime.now()
            )
    
    def get_transaction(self, transaction_id: str) -> Optional[CoordinatorTransaction]:
        """
        Get transaction by ID.
        
        Args:
            transaction_id: Transaction ID to look up
            
        Returns:
            CoordinatorTransaction object or None if not found
        """
        return self.transactions.get(transaction_id)
    
    def get_all_transactions(self) -> List[CoordinatorTransaction]:
        """
        Get all transactions.
        
        Returns:
            List of all CoordinatorTransaction objects
        """
        return list(self.transactions.values())
    
    async def cleanup(self):
        """
        Cleanup coordinator resources.
        
        Should be called when shutting down the coordinator.
        """
        await self.http_client.aclose()
        print("Coordinator cleanup completed")
"""
Transaction Data Models for Coordinator Service

This module defines the data structures used by the coordinator to manage
transaction state throughout the 2PC protocol lifecycle.

Key Concepts:
- Transaction lifecycle: INIT → PREPARING → PREPARED → COMMITTING → COMMITTED/ABORTED
- Participant voting: Each participant votes YES/NO during prepare phase
- State transitions: Only certain state transitions are valid in 2PC
- Persistence: In production, this state would be persisted for crash recovery
"""

from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, Optional, List
from pydantic import BaseModel, Field

from shared.models import (
    TransactionState, Vote, TransactionRequest, 
    ParticipantInfo, PrepareResponse, CommitAbortResponse
)


class TransactionStateTransition:
    """
    Defines valid state transitions for 2PC transactions.
    
    This ensures we never violate the 2PC protocol by making
    invalid state transitions (e.g., going from COMMITTED back to PREPARING).
    """
    
    # Valid transitions: current_state -> [list of valid next states]
    VALID_TRANSITIONS = {
        TransactionState.INIT: [TransactionState.PREPARING, TransactionState.ABORTED],
        TransactionState.PREPARING: [TransactionState.PREPARED, TransactionState.ABORTED, TransactionState.TIMEOUT],
        TransactionState.PREPARED: [TransactionState.COMMITTING, TransactionState.ABORTED],
        TransactionState.COMMITTING: [TransactionState.COMMITTED, TransactionState.ABORTED],
        TransactionState.COMMITTED: [],  # Terminal state
        TransactionState.ABORTED: [],   # Terminal state
        TransactionState.TIMEOUT: [],   # Terminal state
    }
    
    @classmethod
    def is_valid_transition(cls, from_state: TransactionState, to_state: TransactionState) -> bool:
        """
        Check if a state transition is valid according to 2PC protocol rules.
        
        Args:
            from_state: Current transaction state
            to_state: Desired next state
            
        Returns:
            True if transition is valid, False otherwise
        """
        return to_state in cls.VALID_TRANSITIONS.get(from_state, [])
    
    @classmethod
    def is_terminal_state(cls, state: TransactionState) -> bool:
        """
        Check if a state is terminal (no further transitions possible).
        
        Args:
            state: Transaction state to check
            
        Returns:
            True if state is terminal
        """
        return not cls.VALID_TRANSITIONS.get(state, [])


class ParticipantResponse:
    """
    Tracks a participant's response during 2PC phases.
    
    This is used internally by the coordinator to track what each
    participant has responded during PREPARE and COMMIT/ABORT phases.
    """
    
    def __init__(self, participant_id: str):
        self.participant_id = participant_id
        self.prepare_response: Optional[PrepareResponse] = None
        self.commit_abort_response: Optional[CommitAbortResponse] = None
        self.prepare_received_at: Optional[datetime] = None
        self.commit_abort_received_at: Optional[datetime] = None
    
    def record_prepare_response(self, response: PrepareResponse):
        """Record the participant's PREPARE phase response."""
        self.prepare_response = response
        self.prepare_received_at = datetime.now()
    
    def record_commit_abort_response(self, response: CommitAbortResponse):
        """Record the participant's COMMIT/ABORT phase response."""
        self.commit_abort_response = response
        self.commit_abort_received_at = datetime.now()
    
    def get_vote(self) -> Optional[Vote]:
        """Get the participant's vote from PREPARE phase."""
        return self.prepare_response.vote if self.prepare_response else None
    
    def has_voted(self) -> bool:
        """Check if participant has responded to PREPARE phase."""
        return self.prepare_response is not None
    
    def has_acknowledged(self) -> bool:
        """Check if participant has responded to COMMIT/ABORT phase."""
        return self.commit_abort_response is not None


class TransactionMetrics:
    """
    Tracks timing and performance metrics for a transaction.
    
    This is useful for monitoring, debugging, and understanding
    the performance characteristics of the 2PC protocol.
    """
    
    def __init__(self):
        self.created_at = datetime.now()
        self.prepare_started_at: Optional[datetime] = None
        self.prepare_completed_at: Optional[datetime] = None
        self.commit_abort_started_at: Optional[datetime] = None
        self.commit_abort_completed_at: Optional[datetime] = None
        self.final_state_reached_at: Optional[datetime] = None
    
    def mark_prepare_started(self):
        """Mark when PREPARE phase started."""
        self.prepare_started_at = datetime.now()
    
    def mark_prepare_completed(self):
        """Mark when PREPARE phase completed (all votes received)."""
        self.prepare_completed_at = datetime.now()
    
    def mark_commit_abort_started(self):
        """Mark when COMMIT/ABORT phase started."""
        self.commit_abort_started_at = datetime.now()
    
    def mark_commit_abort_completed(self):
        """Mark when COMMIT/ABORT phase completed (all ACKs received)."""
        self.commit_abort_completed_at = datetime.now()
    
    def mark_final_state_reached(self):
        """Mark when transaction reached final state."""
        self.final_state_reached_at = datetime.now()
    
    def get_total_duration(self) -> Optional[timedelta]:
        """Get total transaction duration."""
        if self.final_state_reached_at:
            return self.final_state_reached_at - self.created_at
        return None
    
    def get_prepare_duration(self) -> Optional[timedelta]:
        """Get PREPARE phase duration."""
        if self.prepare_started_at and self.prepare_completed_at:
            return self.prepare_completed_at - self.prepare_started_at
        return None
    
    def get_commit_abort_duration(self) -> Optional[timedelta]:
        """Get COMMIT/ABORT phase duration."""
        if self.commit_abort_started_at and self.commit_abort_completed_at:
            return self.commit_abort_completed_at - self.commit_abort_started_at
        return None


class CoordinatorTransaction:
    """
    Complete transaction state managed by the coordinator.
    
    This is the central data structure that tracks everything about
    a distributed transaction during its 2PC lifecycle.
    
    Key Responsibilities:
    1. Track transaction state and valid transitions
    2. Manage participant responses and voting
    3. Handle timeouts and error conditions
    4. Provide metrics and debugging information
    """
    
    def __init__(self, transaction_id: str, order_id: str, transaction_data: TransactionRequest, 
                 participants: List[ParticipantInfo], timeout_seconds: int = 30):
        # === Core Transaction Information ===
        self.transaction_id = transaction_id
        self.order_id = order_id
        self.transaction_data = transaction_data
        self.participants = {p.id: p for p in participants}
        
        # === State Management ===
        self.state = TransactionState.INIT
        self.created_at = datetime.now()
        self.updated_at = datetime.now()
        self.timeout_at = datetime.now() + timedelta(seconds=timeout_seconds)
        
        # === Participant Response Tracking ===
        self.participant_responses: Dict[str, ParticipantResponse] = {
            p.id: ParticipantResponse(p.id) for p in participants
        }
        
        # === Error and Status Information ===
        self.error_message: Optional[str] = None
        self.coordinator_decision: Optional[str] = None  # "COMMIT" or "ABORT"
        self.decision_reason: Optional[str] = None
        
        # === Metrics and Debugging ===
        self.metrics = TransactionMetrics()
        self.phase_history: List[Dict[str, any]] = []
        
        # Log initial creation
        self._log_phase_change(TransactionState.INIT, "Transaction created")
    
    def transition_to_state(self, new_state: TransactionState, reason: str = "") -> bool:
        """
        Transition transaction to a new state with validation.
        
        Args:
            new_state: Desired new state
            reason: Human-readable reason for transition
            
        Returns:
            True if transition was successful, False if invalid
        """
        if not TransactionStateTransition.is_valid_transition(self.state, new_state):
            self.error_message = f"Invalid state transition: {self.state} -> {new_state}"
            return False
        
        old_state = self.state
        self.state = new_state
        self.updated_at = datetime.now()
        
        # Update metrics based on state
        if new_state == TransactionState.PREPARING:
            self.metrics.mark_prepare_started()
        elif new_state == TransactionState.PREPARED:
            self.metrics.mark_prepare_completed()
        elif new_state == TransactionState.COMMITTING:
            self.metrics.mark_commit_abort_started()
        elif new_state in [TransactionState.COMMITTED, TransactionState.ABORTED, TransactionState.TIMEOUT]:
            self.metrics.mark_commit_abort_completed()
            self.metrics.mark_final_state_reached()
        
        self._log_phase_change(new_state, reason, old_state)
        return True
    
    def record_participant_prepare_response(self, participant_id: str, response: PrepareResponse):
        """
        Record a participant's PREPARE phase response.
        
        Args:
            participant_id: ID of the responding participant
            response: The participant's prepare response
        """
        if participant_id in self.participant_responses:
            self.participant_responses[participant_id].record_prepare_response(response)
            self.updated_at = datetime.now()
    
    def record_participant_commit_abort_response(self, participant_id: str, response: CommitAbortResponse):
        """
        Record a participant's COMMIT/ABORT phase response.
        
        Args:
            participant_id: ID of the responding participant
            response: The participant's commit/abort response
        """
        if participant_id in self.participant_responses:
            self.participant_responses[participant_id].record_commit_abort_response(response)
            self.updated_at = datetime.now()
    
    def get_participant_votes(self) -> Dict[str, Vote]:
        """
        Get all participant votes from PREPARE phase.
        
        Returns:
            Dictionary mapping participant_id to their vote
        """
        votes = {}
        for participant_id, response_tracker in self.participant_responses.items():
            vote = response_tracker.get_vote()
            if vote:
                votes[participant_id] = vote
        return votes
    
    def all_participants_voted(self) -> bool:
        """
        Check if all participants have responded to PREPARE phase.
        
        Returns:
            True if all participants have voted
        """
        return all(tracker.has_voted() for tracker in self.participant_responses.values())
    
    def all_participants_acknowledged(self) -> bool:
        """
        Check if all participants have responded to COMMIT/ABORT phase.
        
        Returns:
            True if all participants have acknowledged
        """
        return all(tracker.has_acknowledged() for tracker in self.participant_responses.values())
    
    def get_voting_summary(self) -> Dict[str, any]:
        """
        Get a summary of the voting process.
        
        Returns:
            Dictionary with voting statistics and details
        """
        votes = self.get_participant_votes()
        
        return {
            "total_participants": len(self.participants),
            "votes_received": len(votes),
            "votes_pending": len(self.participants) - len(votes),
            "yes_votes": sum(1 for v in votes.values() if v == Vote.YES),
            "no_votes": sum(1 for v in votes.values() if v == Vote.NO),
            "timeout_votes": sum(1 for v in votes.values() if v == Vote.TIMEOUT),
            "unanimous_yes": len(votes) == len(self.participants) and all(v == Vote.YES for v in votes.values()),
            "any_no_or_timeout": any(v in [Vote.NO, Vote.TIMEOUT] for v in votes.values())
        }
    
    def should_commit(self) -> bool:
        """
        Determine if transaction should commit based on participant votes.
        
        According to 2PC rules:
        - ALL participants must vote YES to commit
        - ANY participant voting NO or timing out forces abort
        
        Returns:
            True if transaction should commit, False if it should abort
        """
        if not self.all_participants_voted():
            return False  # Can't decide until all votes are in
        
        votes = self.get_participant_votes()
        return all(vote == Vote.YES for vote in votes.values())
    
    def is_expired(self) -> bool:
        """
        Check if transaction has exceeded its timeout.
        
        Returns:
            True if transaction has timed out
        """
        return datetime.now() > self.timeout_at
    
    def is_terminal_state(self) -> bool:
        """
        Check if transaction is in a terminal state.
        
        Returns:
            True if no further state transitions are possible
        """
        return TransactionStateTransition.is_terminal_state(self.state)
    
    def set_coordinator_decision(self, decision: str, reason: str):
        """
        Record the coordinator's decision and reasoning.
        
        Args:
            decision: "COMMIT" or "ABORT"
            reason: Human-readable explanation for the decision
        """
        self.coordinator_decision = decision
        self.decision_reason = reason
        self.updated_at = datetime.now()
    
    def _log_phase_change(self, new_state: TransactionState, reason: str, old_state: TransactionState = None):
        """
        Log a phase change for debugging and audit purposes.
        
        Args:
            new_state: The new state
            reason: Reason for the change
            old_state: Previous state (if applicable)
        """
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "new_state": new_state.value,
            "reason": reason,
            "transaction_id": self.transaction_id
        }
        
        if old_state:
            log_entry["old_state"] = old_state.value
        
        self.phase_history.append(log_entry)
    
    def get_summary_dict(self) -> Dict[str, any]:
        """
        Get a dictionary representation suitable for API responses.
        
        Returns:
            Dictionary with transaction summary information
        """
        voting_summary = self.get_voting_summary()
        
        return {
            "transaction_id": self.transaction_id,
            "order_id": self.order_id,
            "state": self.state.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "timeout_at": self.timeout_at.isoformat(),
            "is_expired": self.is_expired(),
            "is_terminal": self.is_terminal_state(),
            "participant_votes": {pid: vote.value for pid, vote in self.get_participant_votes().items()},
            "voting_summary": voting_summary,
            "coordinator_decision": self.coordinator_decision,
            "decision_reason": self.decision_reason,
            "error_message": self.error_message,
            "metrics": {
                "total_duration_seconds": self.metrics.get_total_duration().total_seconds() if self.metrics.get_total_duration() else None,
                "prepare_duration_seconds": self.metrics.get_prepare_duration().total_seconds() if self.metrics.get_prepare_duration() else None,
                "commit_abort_duration_seconds": self.metrics.get_commit_abort_duration().total_seconds() if self.metrics.get_commit_abort_duration() else None,
            }
        }
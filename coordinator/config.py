"""
Transaction Coordinator Configuration

This module contains configuration settings for the 2PC coordinator service.
It defines timeouts, participant information, and other system parameters.

Key Concepts:
- Coordinator needs to know about all participants
- Timeout values are critical for preventing indefinite blocking
- Service discovery could be implemented here in production systems
"""

from typing import List
from shared.models import ParticipantInfo, Config as SharedConfig


class CoordinatorConfig:
    """
    Configuration settings for the Transaction Coordinator.
    
    This class centralizes all configuration parameters that affect
    how the coordinator behaves during 2PC protocol execution.
    """
    
    # === Timeout Configuration ===
    # These timeouts are critical for 2PC correctness:
    # - Too short: Valid operations might timeout unnecessarily
    # - Too long: Failed participants block the system too long
    
    # How long to wait for all participants to respond during PREPARE phase
    PREPARE_PHASE_TIMEOUT_SECONDS = 30
    
    # How long to wait for all participants to ACK during COMMIT/ABORT phase
    COMMIT_PHASE_TIMEOUT_SECONDS = 15
    
    # How long to wait for individual participant HTTP requests
    PARTICIPANT_REQUEST_TIMEOUT_SECONDS = 10
    
    # === Service Configuration ===
    
    # Port this coordinator will listen on
    COORDINATOR_PORT = SharedConfig.COORDINATOR_PORT
    
    # Maximum number of concurrent transactions to handle
    MAX_CONCURRENT_TRANSACTIONS = 100
    
    # === Participant Registry ===
    # In production, this would likely come from service discovery
    # For demo purposes, we hardcode the participant information
    
    PARTICIPANTS: List[ParticipantInfo] = [
        ParticipantInfo(
            id="inventory",
            name="Inventory Management Service", 
            url=SharedConfig.INVENTORY_URL,
            timeout_seconds=PARTICIPANT_REQUEST_TIMEOUT_SECONDS
        ),
        ParticipantInfo(
            id="payment",
            name="Payment Processing Service",
            url=SharedConfig.PAYMENT_URL,
            timeout_seconds=PARTICIPANT_REQUEST_TIMEOUT_SECONDS
        ),
        ParticipantInfo(
            id="shipping", 
            name="Shipping Management Service",
            url=SharedConfig.SHIPPING_URL,
            timeout_seconds=PARTICIPANT_REQUEST_TIMEOUT_SECONDS
        ),
    ]
    
    # === Logging Configuration ===
    
    # Log level for coordinator operations
    LOG_LEVEL = "INFO"
    
    # Whether to log detailed 2PC phase information
    ENABLE_DETAILED_2PC_LOGGING = True
    
    # Whether to log participant request/response details
    ENABLE_PARTICIPANT_COMMUNICATION_LOGGING = True
    
    # === Recovery Configuration ===
    # In production, these would be used for crash recovery
    
    # Whether to persist transaction logs to disk
    ENABLE_TRANSACTION_PERSISTENCE = False
    
    # Directory for transaction log files
    TRANSACTION_LOG_DIRECTORY = "/tmp/2pc_coordinator_logs"
    
    # How often to checkpoint transaction state (seconds)
    CHECKPOINT_INTERVAL_SECONDS = 60
    
    @classmethod
    def get_participant_by_id(cls, participant_id: str) -> ParticipantInfo:
        """
        Get participant information by ID.
        
        Args:
            participant_id: The unique identifier for the participant
            
        Returns:
            ParticipantInfo object for the requested participant
            
        Raises:
            ValueError: If participant_id is not found
        """
        for participant in cls.PARTICIPANTS:
            if participant.id == participant_id:
                return participant
        
        raise ValueError(f"Participant '{participant_id}' not found in registry")
    
    @classmethod
    def get_all_participant_ids(cls) -> List[str]:
        """
        Get list of all registered participant IDs.
        
        Returns:
            List of participant ID strings
        """
        return [p.id for p in cls.PARTICIPANTS]
    
    @classmethod
    def validate_configuration(cls) -> List[str]:
        """
        Validate the coordinator configuration.
        
        Returns:
            List of validation error messages (empty if valid)
        """
        errors = []
        
        # Check that we have at least one participant
        if not cls.PARTICIPANTS:
            errors.append("No participants configured")
        
        # Check for duplicate participant IDs
        participant_ids = [p.id for p in cls.PARTICIPANTS]
        if len(participant_ids) != len(set(participant_ids)):
            errors.append("Duplicate participant IDs found")
        
        # Check timeout values are reasonable
        if cls.PREPARE_PHASE_TIMEOUT_SECONDS <= 0:
            errors.append("PREPARE_PHASE_TIMEOUT_SECONDS must be positive")
        
        if cls.COMMIT_PHASE_TIMEOUT_SECONDS <= 0:
            errors.append("COMMIT_PHASE_TIMEOUT_SECONDS must be positive")
        
        if cls.PARTICIPANT_REQUEST_TIMEOUT_SECONDS <= 0:
            errors.append("PARTICIPANT_REQUEST_TIMEOUT_SECONDS must be positive")
        
        # Logical checks
        if cls.PARTICIPANT_REQUEST_TIMEOUT_SECONDS >= cls.PREPARE_PHASE_TIMEOUT_SECONDS:
            errors.append("Participant timeout should be less than prepare phase timeout")
        
        return errors
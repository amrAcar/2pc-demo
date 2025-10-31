# 2PC Demo Project Structure

## Directory Layout
```
2pc_demo/
├── 2PC_LEARNING_GUIDE.md           # Educational content (created)
├── PROJECT_STRUCTURE.md            # This file
├── README.md                       # Setup and run instructions
├── docker-compose.yml              # Multi-service orchestration
├── requirements.txt                # Shared Python dependencies
├── coordinator/                    # Transaction Coordinator Service
│   ├── main.py                     # FastAPI app
│   ├── models.py                   # Data models
│   ├── coordinator.py              # 2PC coordinator logic
│   └── config.py                   # Configuration
├── inventory_service/              # Inventory Management Service
│   ├── main.py                     # FastAPI app
│   ├── models.py                   # Data models
│   ├── participant.py              # 2PC participant logic
│   ├── inventory.py                # Business logic
│   └── config.py                   # Configuration
├── payment_service/                # Payment Processing Service
│   ├── main.py                     # FastAPI app
│   ├── models.py                   # Data models
│   ├── participant.py              # 2PC participant logic
│   ├── payment.py                  # Business logic
│   └── config.py                   # Configuration
├── shipping_service/               # Shipping Management Service
│   ├── main.py                     # FastAPI app
│   ├── models.py                   # Data models
│   ├── participant.py              # 2PC participant logic
│   ├── shipping.py                 # Business logic
│   └── config.py                   # Configuration
├── shared/                         # Common utilities
│   ├── __init__.py
│   ├── models.py                   # Shared data models
│   ├── enums.py                    # 2PC state enums
│   └── utils.py                    # Utility functions
└── tests/                          # Test scenarios
    ├── test_2pc_success.py         # Happy path tests
    ├── test_2pc_failures.py        # Failure scenario tests
    └── integration_tests.py        # End-to-end tests
```

## Service Responsibilities

### 1. Transaction Coordinator (Port 8000)
**Role**: Orchestrates the 2PC protocol across all participants

**Key Responsibilities**:
- Receive transaction requests from clients
- Manage transaction state (INIT → PREPARING → PREPARED → COMMITTING → COMMITTED/ABORTED)
- Send PREPARE messages to all participants
- Collect votes from participants
- Make commit/abort decision
- Send COMMIT/ABORT messages
- Handle timeouts and recovery
- Maintain transaction logs for crash recovery

**API Endpoints**:
```
POST /transactions          # Start new transaction
GET  /transactions/{id}     # Get transaction status
POST /transactions/{id}/prepare   # Internal: start prepare phase
POST /transactions/{id}/commit    # Internal: commit transaction
POST /transactions/{id}/abort     # Internal: abort transaction
GET  /health               # Health check
```

### 2. Inventory Service (Port 8001)
**Role**: Manages product inventory and stock reservations

**Business Logic**:
- Track product quantities
- Reserve items during prepare phase
- Commit reservations (reduce stock)
- Rollback reservations (restore stock)

**2PC Participant Logic**:
- Vote YES if sufficient stock available
- Vote NO if insufficient stock
- Lock reserved items until commit/abort
- Handle coordinator timeouts

**API Endpoints**:
```
GET  /inventory            # List all products
GET  /inventory/{product_id}  # Get product details
POST /prepare             # 2PC prepare endpoint
POST /commit              # 2PC commit endpoint
POST /abort               # 2PC abort endpoint
GET  /health              # Health check
```

### 3. Payment Service (Port 8002)
**Role**: Processes payments and manages financial transactions

**Business Logic**:
- Validate payment methods
- Pre-authorize charges during prepare
- Capture charges on commit
- Release pre-authorizations on abort

**2PC Participant Logic**:
- Vote YES if payment can be authorized
- Vote NO if payment fails (insufficient funds, invalid card, etc.)
- Hold pre-authorization until commit/abort

**API Endpoints**:
```
GET  /payments            # List payment methods
POST /prepare             # 2PC prepare endpoint
POST /commit              # 2PC commit endpoint
POST /abort               # 2PC abort endpoint
GET  /health              # Health check
```

### 4. Shipping Service (Port 8003)
**Role**: Manages shipping schedules and delivery reservations

**Business Logic**:
- Check shipping availability
- Reserve delivery slots during prepare
- Confirm bookings on commit
- Release reservations on abort

**2PC Participant Logic**:
- Vote YES if shipping slot available
- Vote NO if no delivery capacity
- Hold shipping reservations until commit/abort

**API Endpoints**:
```
GET  /shipping            # List delivery options
POST /prepare             # 2PC prepare endpoint
POST /commit              # 2PC commit endpoint
POST /abort               # 2PC abort endpoint
GET  /health              # Health check
```

## Data Flow Example

### Successful Transaction
```
1. Client → Coordinator: POST /transactions
   {
     "order_id": "ORD-001",
     "product_id": 123,
     "quantity": 2,
     "payment_amount": 50.0,
     "shipping_address": "123 Main St"
   }

2. Coordinator → All Participants: POST /prepare
   {
     "transaction_id": "TXN-001",
     "order_id": "ORD-001",
     "product_id": 123,
     "quantity": 2,
     "payment_amount": 50.0,
     "shipping_address": "123 Main St"
   }

3. Inventory Service:
   - Check stock for product 123
   - Reserve 2 units
   - Vote YES

4. Payment Service:
   - Pre-authorize $50 charge
   - Vote YES

5. Shipping Service:
   - Reserve delivery slot
   - Vote YES

6. Coordinator (all YES votes):
   - Decision: COMMIT
   - Send COMMIT to all participants

7. All Participants:
   - Execute final commit
   - Send ACK to coordinator

8. Coordinator:
   - Mark transaction COMMITTED
   - Return success to client
```

### Failed Transaction (Insufficient Stock)
```
1-2. Same as above

3. Inventory Service:
   - Check stock for product 123
   - Only 1 unit available (need 2)
   - Vote NO

4-5. Other services vote YES

6. Coordinator (one NO vote):
   - Decision: ABORT
   - Send ABORT to all participants

7. All Participants:
   - Release reservations
   - Send ACK to coordinator

8. Coordinator:
   - Mark transaction ABORTED
   - Return failure to client
```

## Key Implementation Details

### Transaction State Management
```python
class TransactionState(Enum):
    INIT = "INIT"
    PREPARING = "PREPARING"
    PREPARED = "PREPARED"
    COMMITTING = "COMMITTING"
    COMMITTED = "COMMITTED"
    ABORTED = "ABORTED"
    TIMEOUT = "TIMEOUT"
```

### Participant Vote Types
```python
class Vote(Enum):
    YES = "YES"
    NO = "NO"
    TIMEOUT = "TIMEOUT"
```

### Timeout Configurations
- **Prepare Phase Timeout**: 30 seconds
- **Commit Phase Timeout**: 15 seconds
- **Participant Response Timeout**: 10 seconds

### Logging Strategy
Each service will log:
- Transaction ID
- Current phase
- Participant responses
- Decision rationale
- Timestamp for each action

This enables complete transaction tracing and debugging.

## Development Phases

### Phase 1: Basic Services (Next)
Create the four FastAPI services with basic business logic but no 2PC yet.

### Phase 2: 2PC Protocol
Add the coordinator and participant 2PC logic.

### Phase 3: Error Handling
Implement timeouts, retries, and recovery mechanisms.

### Phase 4: Testing & Monitoring
Create comprehensive tests and add observability features.

Ready to start implementing the services!
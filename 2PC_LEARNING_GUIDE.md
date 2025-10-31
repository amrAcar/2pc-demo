# Two-Phase Commit (2PC) Protocol - Learning Guide

## What is Two-Phase Commit (2PC)?

Two-Phase Commit is a distributed algorithm that coordinates all participants in a distributed atomic transaction on whether to commit or abort (roll back) the transaction. It ensures atomicity across multiple services/databases.

## Why Do We Need 2PC?

In distributed systems, we often need to perform operations across multiple services that must either all succeed or all fail together. Examples:
- **E-commerce order**: Deduct inventory, charge payment, schedule shipping
- **Banking transfer**: Debit from account A, credit to account B
- **Booking system**: Reserve hotel room, book flight, charge customer

Without 2PC, we might end up in inconsistent states (e.g., payment charged but inventory not deducted).

## The Two Phases Explained

### Phase 1: Prepare (Voting Phase)
1. **Coordinator** sends `PREPARE` message to all participants
2. Each **Participant** either:
   - Votes `YES` (ready to commit) and locks resources
   - Votes `NO` (cannot commit) and aborts locally
3. Coordinator waits for all votes (with timeout)

### Phase 2: Commit/Abort (Decision Phase)
1. **Coordinator** decides based on votes:
   - If ALL voted `YES` → send `COMMIT` to all
   - If ANY voted `NO` or timeout → send `ABORT` to all
2. **Participants** execute the decision and send acknowledgment
3. **Coordinator** completes the transaction

## Key Rules and Properties

### ACID Properties Maintained
- **Atomicity**: All or nothing across all participants
- **Consistency**: System moves from one valid state to another
- **Isolation**: Concurrent transactions don't interfere
- **Durability**: Committed changes survive failures

### Critical Rules
1. **Unanimous Consent**: ALL participants must vote YES to commit
2. **Coordinator Authority**: Only coordinator makes final decision
3. **Resource Locking**: Participants must lock resources during prepare phase
4. **Timeout Handling**: Prevent indefinite blocking
5. **Recovery**: Handle coordinator/participant failures

## Message Flow Diagram

```
Coordinator                 Participant 1              Participant 2
     |                           |                           |
     |---- PREPARE ------------->|                           |
     |---- PREPARE ------------------------------>|          |
     |                           |                           |
     |<--- YES ------------------|                           |
     |<--- YES ------------------------------|               |
     |                           |                           |
     |---- COMMIT -------------->|                           |
     |---- COMMIT ------------------------------->|          |
     |                           |                           |
     |<--- ACK ------------------|                           |
     |<--- ACK -----------------------------------|          |
```

## Common Failure Scenarios

### 1. Participant Failure During Prepare
- **Scenario**: Participant crashes before voting
- **Result**: Coordinator times out, aborts transaction
- **Learning**: Timeout prevents indefinite waiting

### 2. Coordinator Failure After Prepare
- **Scenario**: Coordinator crashes after receiving all YES votes
- **Problem**: Participants are blocked with locked resources
- **Solution**: Participant timeout + coordinator recovery from logs

### 3. Network Partition
- **Scenario**: Some participants can't reach coordinator
- **Result**: Transaction aborts for unreachable participants
- **Learning**: 2PC prioritizes consistency over availability

### 4. Participant Votes NO
- **Scenario**: One participant cannot commit (e.g., insufficient funds)
- **Result**: Entire transaction aborts
- **Learning**: Any single failure causes global abort

## Our Demo Application Architecture

### Services Overview
We'll build a realistic e-commerce order processing system:

1. **Transaction Coordinator Service** (Port 8000)
   - Manages 2PC protocol
   - Handles prepare/commit phases
   - Implements timeout and recovery logic

2. **Inventory Service** (Port 8001)
   - Manages product stock
   - Reserves items during prepare
   - Commits/rolls back reservations

3. **Payment Service** (Port 8002)
   - Processes payments
   - Pre-authorizes during prepare
   - Captures/releases funds

4. **Shipping Service** (Port 8003)
   - Schedules deliveries
   - Reserves shipping slots
   - Confirms/cancels bookings

### Transaction Flow Example
```python
# User places order for product_id=123, quantity=2, amount=$50
POST /orders
{
    "product_id": 123,
    "quantity": 2,
    "payment_amount": 50.0,
    "shipping_address": "123 Main St"
}

# Behind the scenes:
# 1. Coordinator starts 2PC
# 2. PREPARE → Inventory: Reserve 2 units of product 123
# 3. PREPARE → Payment: Pre-authorize $50 charge
# 4. PREPARE → Shipping: Reserve delivery slot
# 5. All vote YES → Coordinator sends COMMIT to all
# 6. All participants commit their changes
```

## Implementation Plan

### Phase 1: Basic Services
- Create FastAPI applications for each service
- Implement basic business logic (inventory tracking, payment processing, etc.)
- Add health check endpoints

### Phase 2: 2PC Protocol
- Add prepare/commit/abort endpoints to each participant
- Implement coordinator logic for managing phases
- Add transaction state management

### Phase 3: Error Handling
- Implement timeout mechanisms
- Add retry logic for network failures
- Create recovery procedures

### Phase 4: Observability
- Add comprehensive logging for each phase
- Implement transaction tracing
- Create monitoring endpoints

## Key Learning Outcomes

After completing this demo, you'll understand:
1. **When to use 2PC** vs other patterns (Saga, eventual consistency)
2. **Trade-offs**: Strong consistency vs availability/performance
3. **Failure modes** and how 2PC handles them
4. **Implementation challenges** in real distributed systems
5. **Alternative patterns** and when they're better suited

## Real-World Considerations

### When 2PC is Good
- Financial transactions requiring strict consistency
- Critical operations where partial failure is unacceptable
- Smaller number of participants (2-5 services)

### When 2PC is Problematic
- High-scale systems (blocking protocol doesn't scale)
- Cross-datacenter transactions (network latency/failures)
- Long-running transactions (resource locking issues)

### Alternatives to Consider
- **Saga Pattern**: Choreographed compensating transactions
- **Event Sourcing**: Eventual consistency with event replay
- **Outbox Pattern**: Reliable message publishing
- **TCC (Try-Confirm-Cancel)**: Variant of 2PC with explicit try phase

## Next Steps

1. **Study the code**: Each service will have detailed comments explaining 2PC logic
2. **Run scenarios**: Test success, failure, and timeout cases
3. **Monitor logs**: Watch the protocol phases in action
4. **Break things**: Intentionally cause failures to see recovery
5. **Extend**: Add more participants or implement optimizations

Ready to start building! The next files will contain the actual implementation.
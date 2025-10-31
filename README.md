# 2PC Demo Application

A comprehensive Two-Phase Commit (2PC) protocol implementation using Python FastAPI microservices. This educational project demonstrates distributed transaction coordination across multiple services.

## 🎯 Purpose

This application is designed to help you understand the Two-Phase Commit protocol through a practical, hands-on implementation. It simulates a real-world e-commerce order processing system where multiple services must coordinate to ensure transaction atomicity.

## 📚 What You'll Learn

- **2PC Protocol Fundamentals**: How coordinators and participants interact
- **Distributed Transactions**: Ensuring atomicity across multiple services
- **Failure Handling**: How 2PC deals with network failures, timeouts, and service crashes
- **Trade-offs**: Understanding when to use 2PC vs alternatives (Saga pattern, eventual consistency)
- **Implementation Challenges**: Real-world considerations for distributed systems

## 🏗️ Architecture

### Services Overview

1. **Transaction Coordinator** (Port 8000)
   - Orchestrates the 2PC protocol
   - Manages transaction lifecycle
   - Handles participant voting and timeouts

2. **Inventory Service** (Port 8001)
   - Manages product stock
   - Reserves items during prepare phase
   - Commits/rolls back inventory changes

3. **Payment Service** (Port 8002)
   - Processes payments
   - Pre-authorizes charges during prepare
   - Captures/releases payment authorizations

4. **Shipping Service** (Port 8003)
   - Manages delivery schedules
   - Reserves shipping slots during prepare
   - Confirms/cancels shipping bookings

### 2PC Flow Example

```
Client → Coordinator: Create Order
         ↓
Coordinator → All Participants: PREPARE
         ↓
Participants → Coordinator: YES/NO votes
         ↓
Coordinator: Make decision (COMMIT/ABORT)
         ↓
Coordinator → All Participants: COMMIT/ABORT
         ↓
Participants → Coordinator: ACK
         ↓
Coordinator → Client: Success/Failure
```

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Docker and Docker Compose (recommended)
- OR manual Python environment setup

### Option 1: Docker Compose (Recommended)

1. **Clone and navigate to the project:**
```bash
cd /home/amr/2pc_demo
```

2. **Build and start all services:**
```bash
docker-compose up --build
```

3. **Wait for services to start** (about 30 seconds), then run the demo:
```bash
python tests/demo_scenarios.py
```

### Option 2: Manual Setup

1. **Install dependencies:**
```bash
pip install -r requirements.txt
```

2. **Start each service in separate terminals:**

Terminal 1 - Coordinator:
```bash
cd /home/amr/2pc_demo
python coordinator/main.py
```

Terminal 2 - Inventory Service:
```bash
cd /home/amr/2pc_demo
python inventory_service/main.py
```

Terminal 3 - Payment Service:
```bash
cd /home/amr/2pc_demo
python payment_service/main.py
```

Terminal 4 - Shipping Service:
```bash
cd /home/amr/2pc_demo
python shipping_service/main.py
```

3. **Run the demo scenarios:**
```bash
python tests/demo_scenarios.py
```

## 🧪 Demo Scenarios

The test suite includes several scenarios that demonstrate different 2PC outcomes:

### 1. Successful Transaction
- All participants vote YES
- Transaction commits successfully
- Resources are permanently allocated

### 2. Insufficient Inventory
- Inventory service votes NO (not enough stock)
- Transaction aborts
- All reservations are rolled back

### 3. Insufficient Funds
- Payment service votes NO (card declined)
- Transaction aborts
- No charges are made

### 4. Out of Stock Product
- Inventory service votes NO (product unavailable)
- Transaction aborts
- Demonstrates business logic validation

### 5. Parallel Transactions
- Multiple transactions execute simultaneously
- Tests concurrency and resource contention
- Shows transaction isolation

## 🔍 Monitoring and Debugging

### Service Logs

Each service provides detailed logs showing:
- 2PC phase transitions
- Participant votes and reasoning
- Resource reservations and commits
- Error conditions and timeouts

Watch the logs to understand the protocol flow:
```bash
# If using Docker Compose
docker-compose logs -f coordinator
docker-compose logs -f inventory
```

### API Documentation

Each service exposes Swagger/OpenAPI documentation:

- Coordinator: http://localhost:8000/docs
- Inventory: http://localhost:8001/docs
- Payment: http://localhost:8002/docs
- Shipping: http://localhost:8003/docs

### Health Checks

Verify all services are running:
```bash
curl http://localhost:8000/health  # Coordinator
curl http://localhost:8001/health  # Inventory
curl http://localhost:8002/health  # Payment
curl http://localhost:8003/health  # Shipping
```

## 🛠️ Manual Testing

### Create a Transaction

```bash
curl -X POST "http://localhost:8000/transactions" \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "ORD-MANUAL-001",
    "product_id": 123,
    "quantity": 2,
    "payment_amount": 50.0,
    "shipping_address": "123 Main St, City, State"
  }'
```

### Check Transaction Status

```bash
curl http://localhost:8000/transactions/{transaction_id}
```

### View Service States

```bash
# Check inventory
curl http://localhost:8001/inventory

# Check payment methods
curl http://localhost:8002/payments

# Check shipping options
curl http://localhost:8003/shipping

# View active reservations
curl http://localhost:8001/reservations
curl http://localhost:8002/authorizations
curl http://localhost:8003/reservations
```

## 📖 Educational Features

### 1. Detailed Logging

Every 2PC phase is logged with:
- Transaction ID
- Phase name (PREPARE, COMMIT, ABORT)
- Participant responses
- Decision rationale
- Timestamps

### 2. State Visualization

Transaction states clearly show:
- INIT → PREPARING → PREPARED → COMMITTING → COMMITTED/ABORTED
- Participant votes (YES/NO/TIMEOUT)
- Error messages and reasons

### 3. Failure Simulation

Easy ways to trigger failures:
- Modify inventory quantities
- Adjust payment balances
- Change shipping slot availability
- Introduce network delays (for timeout testing)

### 4. Resource Management

See how 2PC handles resources:
- Inventory reservations vs committed stock
- Payment pre-authorizations vs captured charges
- Shipping slot reservations vs confirmed bookings

## 🔧 Configuration

### Timeouts

Adjust timeout values in `shared/models.py`:
```python
PREPARE_TIMEOUT = 30    # Prepare phase timeout
COMMIT_TIMEOUT = 15     # Commit phase timeout
PARTICIPANT_TIMEOUT = 10 # Individual participant timeout
```

### Sample Data

Modify initial data in each service:
- Products in `inventory_service/main.py`
- Payment methods in `payment_service/main.py`
- Shipping options in `shipping_service/main.py`

### Service Ports

Change service ports in `shared/models.py`:
```python
COORDINATOR_PORT = 8000
INVENTORY_PORT = 8001
PAYMENT_PORT = 8002
SHIPPING_PORT = 8003
```

## 🎓 Learning Exercises

### Beginner Exercises

1. **Trace a Successful Transaction**
   - Run a simple order
   - Follow the logs step by step
   - Identify each 2PC phase

2. **Force Different Failures**
   - Try ordering out-of-stock items
   - Use large payment amounts
   - Observe how each service votes

3. **Understand Resource Locking**
   - Check reservations during prepare phase
   - See how they're released on abort
   - Watch stock changes on commit

### Intermediate Exercises

1. **Add a New Participant**
   - Create a "Notification Service"
   - Implement the 2PC participant interface
   - Handle prepare/commit/abort phases

2. **Implement Timeout Recovery**
   - Add participant failure simulation
   - Test coordinator timeout handling
   - Implement participant recovery procedures

3. **Add Transaction Logging**
   - Persist transaction history
   - Implement recovery from logs
   - Add transaction replay capability

### Advanced Exercises

1. **Optimize Performance**
   - Implement parallel prepare requests
   - Add connection pooling
   - Benchmark transaction throughput

2. **Add Security**
   - Implement authentication between services
   - Add transaction authorization
   - Secure sensitive data in logs

3. **Compare with Alternatives**
   - Implement a Saga pattern version
   - Compare consistency guarantees
   - Analyze performance trade-offs

## 🚨 Common Issues and Solutions

### Services Won't Start

```bash
# Check if ports are in use
netstat -tulpn | grep :800

# Kill existing processes
pkill -f "python.*main.py"

# Use different ports if needed
```

### Connection Refused Errors

```bash
# Wait for services to fully start
sleep 10

# Check service health
curl http://localhost:8000/health
```

### Import Errors

```bash
# Set PYTHONPATH
export PYTHONPATH=/home/amr/2pc_demo

# Or run from project root
cd /home/amr/2pc_demo
python tests/demo_scenarios.py
```

## 📚 Additional Resources

### Key Files to Study

1. **`2PC_LEARNING_GUIDE.md`** - Comprehensive 2PC theory
2. **`PROJECT_STRUCTURE.md`** - Architecture details
3. **`coordinator/main.py`** - 2PC coordinator implementation
4. **`*_service/main.py`** - Participant implementations
5. **`shared/models.py`** - Data models and state enums
6. **`tests/demo_scenarios.py`** - Test scenarios and examples

### Real-World Considerations

1. **When to Use 2PC**
   - Financial transactions requiring strict consistency
   - Small number of participants (2-5 services)
   - Operations where partial failure is unacceptable

2. **When NOT to Use 2PC**
   - High-scale systems (blocking protocol)
   - Cross-datacenter transactions
   - Long-running operations
   - Systems prioritizing availability over consistency

3. **Alternatives to Consider**
   - **Saga Pattern**: Compensating transactions
   - **Event Sourcing**: Eventual consistency
   - **Outbox Pattern**: Reliable message delivery
   - **TCC Pattern**: Try-Confirm-Cancel

## 🤝 Contributing

This is an educational project. Suggestions for improvements:

1. Add more participant services
2. Implement additional failure scenarios
3. Add monitoring dashboards
4. Create interactive tutorials
5. Add performance benchmarks

## 📄 License

This project is for educational purposes. Feel free to use and modify for learning about distributed systems and the 2PC protocol.

---

**Happy Learning! 🎉**

Start with the demo scenarios, then dive into the code to understand how each component works. The logs will be your best friend for understanding the 2PC protocol flow.
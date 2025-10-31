"""
Test scenarios for 2PC demo application.

This module contains test functions that demonstrate various 2PC outcomes:
1. Successful transactions (all participants vote YES)
2. Failed transactions (one participant votes NO)
3. Error handling and timeout scenarios
"""

import asyncio
import httpx
import json
from datetime import datetime
from typing import Dict, Any

# Test configuration
COORDINATOR_URL = "http://localhost:8000"
INVENTORY_URL = "http://localhost:8001"
PAYMENT_URL = "http://localhost:8002"
SHIPPING_URL = "http://localhost:8003"


async def wait_for_services():
    """Wait for all services to be ready."""
    services = [
        ("Coordinator", COORDINATOR_URL),
        ("Inventory", INVENTORY_URL),
        ("Payment", PAYMENT_URL),
        ("Shipping", SHIPPING_URL),
    ]
    
    print("🔄 Waiting for services to start...")
    
    for name, url in services:
        while True:
            try:
                async with httpx.AsyncClient() as client:
                    response = await client.get(f"{url}/health", timeout=5.0)
                    if response.status_code == 200:
                        print(f"✅ {name} service is ready")
                        break
            except:
                print(f"⏳ Waiting for {name} service...")
                await asyncio.sleep(2)
    
    print("🚀 All services are ready!\n")


async def check_initial_state():
    """Check the initial state of all services."""
    print("📊 Initial Service State:")
    print("-" * 50)
    
    async with httpx.AsyncClient() as client:
        # Check inventory
        response = await client.get(f"{INVENTORY_URL}/inventory")
        inventory = response.json()
        print("🏪 Inventory:")
        for product in inventory:
            print(f"   Product {product['product_id']}: {product['name']} - {product['stock_quantity']} units")
        
        # Check payment methods
        response = await client.get(f"{PAYMENT_URL}/payments")
        payments = response.json()
        print("\n💳 Payment Methods:")
        for payment in payments:
            print(f"   Card {payment['card_number']}: ${payment['balance']:.2f}")
        
        # Check shipping options
        response = await client.get(f"{SHIPPING_URL}/shipping")
        shipping = response.json()
        print("\n🚚 Shipping Options:")
        for option in shipping:
            print(f"   {option['service_type']}: {option['available_slots']} slots, ${option['cost']:.2f}")
    
    print("\n")


async def create_transaction(order_data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a new transaction and return the response."""
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(f"{COORDINATOR_URL}/transactions", json=order_data)
        return response.json()


async def get_transaction_status(transaction_id: str) -> Dict[str, Any]:
    """Get transaction status."""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{COORDINATOR_URL}/transactions/{transaction_id}")
        return response.json()


async def wait_for_transaction_completion(transaction_id: str, timeout_seconds: int = 30):
    """Wait for transaction to reach final state."""
    print(f"⏳ Waiting for transaction {transaction_id[-8:]} to complete...")
    
    start_time = datetime.now()
    while True:
        status = await get_transaction_status(transaction_id)
        state = status['state']
        
        if state in ['COMMITTED', 'ABORTED', 'TIMEOUT']:
            print(f"✅ Transaction completed with state: {state}")
            return status
        
        # Check timeout
        elapsed = (datetime.now() - start_time).total_seconds()
        if elapsed > timeout_seconds:
            print(f"⏰ Timeout waiting for transaction completion")
            return status
        
        await asyncio.sleep(1)


async def print_transaction_summary(status: Dict[str, Any]):
    """Print a formatted transaction summary."""
    print(f"\n📋 Transaction Summary:")
    print(f"   Transaction ID: {status['transaction_id']}")
    print(f"   Order ID: {status['order_id']}")
    print(f"   Final State: {status['state']}")
    print(f"   Created: {status['created_at']}")
    print(f"   Updated: {status['updated_at']}")
    
    if status.get('participant_votes'):
        print(f"   Participant Votes:")
        for participant, vote in status['participant_votes'].items():
            print(f"     {participant}: {vote}")
    
    if status.get('error_message'):
        print(f"   Error: {status['error_message']}")


# === Test Scenarios ===

async def test_successful_transaction():
    """Test Scenario 1: Successful transaction (all participants vote YES)."""
    print("🧪 TEST 1: Successful Transaction")
    print("=" * 60)
    
    order_data = {
        "order_id": "ORD-SUCCESS-001",
        "product_id": 123,
        "quantity": 2,
        "payment_amount": 50.0,
        "shipping_address": "123 Success Street, Happy Valley, CA 90210"
    }
    
    print(f"📦 Creating order: {order_data['order_id']}")
    print(f"   Product: {order_data['product_id']} (quantity: {order_data['quantity']})")
    print(f"   Amount: ${order_data['payment_amount']:.2f}")
    print(f"   Address: {order_data['shipping_address']}")
    
    # Create transaction
    result = await create_transaction(order_data)
    transaction_id = result['transaction_id']
    
    # Wait for completion
    final_status = await wait_for_transaction_completion(transaction_id)
    
    # Print results
    await print_transaction_summary(final_status)
    
    expected_state = "COMMITTED"
    actual_state = final_status['state']
    
    if actual_state == expected_state:
        print(f"✅ TEST PASSED: Transaction {expected_state}")
    else:
        print(f"❌ TEST FAILED: Expected {expected_state}, got {actual_state}")
    
    print("\n")


async def test_insufficient_inventory():
    """Test Scenario 2: Transaction failure due to insufficient inventory."""
    print("🧪 TEST 2: Insufficient Inventory")
    print("=" * 60)
    
    order_data = {
        "order_id": "ORD-INVENTORY-FAIL",
        "product_id": 123,
        "quantity": 999,  # Way more than available
        "payment_amount": 50.0,
        "shipping_address": "456 Failure Lane, Sad Town, CA 90211"
    }
    
    print(f"📦 Creating order: {order_data['order_id']}")
    print(f"   Product: {order_data['product_id']} (quantity: {order_data['quantity']} - too many!)")
    print(f"   Amount: ${order_data['payment_amount']:.2f}")
    
    # Create transaction
    result = await create_transaction(order_data)
    transaction_id = result['transaction_id']
    
    # Wait for completion
    final_status = await wait_for_transaction_completion(transaction_id)
    
    # Print results
    await print_transaction_summary(final_status)
    
    expected_state = "ABORTED"
    actual_state = final_status['state']
    
    if actual_state == expected_state:
        print(f"✅ TEST PASSED: Transaction {expected_state} due to insufficient inventory")
    else:
        print(f"❌ TEST FAILED: Expected {expected_state}, got {actual_state}")
    
    print("\n")


async def test_insufficient_funds():
    """Test Scenario 3: Transaction failure due to insufficient payment funds."""
    print("🧪 TEST 3: Insufficient Payment Funds")
    print("=" * 60)
    
    order_data = {
        "order_id": "ORD-PAYMENT-FAIL",
        "product_id": 124,
        "quantity": 1,
        "payment_amount": 9999.99,  # More than any card balance
        "shipping_address": "789 Broke Street, No Money, CA 90212"
    }
    
    print(f"📦 Creating order: {order_data['order_id']}")
    print(f"   Product: {order_data['product_id']} (quantity: {order_data['quantity']})")
    print(f"   Amount: ${order_data['payment_amount']:.2f} - too expensive!")
    
    # Create transaction
    result = await create_transaction(order_data)
    transaction_id = result['transaction_id']
    
    # Wait for completion
    final_status = await wait_for_transaction_completion(transaction_id)
    
    # Print results
    await print_transaction_summary(final_status)
    
    expected_state = "ABORTED"
    actual_state = final_status['state']
    
    if actual_state == expected_state:
        print(f"✅ TEST PASSED: Transaction {expected_state} due to insufficient funds")
    else:
        print(f"❌ TEST FAILED: Expected {expected_state}, got {actual_state}")
    
    print("\n")


async def test_out_of_stock_product():
    """Test Scenario 4: Transaction failure due to out of stock product."""
    print("🧪 TEST 4: Out of Stock Product")
    print("=" * 60)
    
    order_data = {
        "order_id": "ORD-OUT-OF-STOCK",
        "product_id": 127,  # External Hard Drive with 0 stock
        "quantity": 1,
        "payment_amount": 149.99,
        "shipping_address": "999 Empty Shelf Ave, No Stock, CA 90213"
    }
    
    print(f"📦 Creating order: {order_data['order_id']}")
    print(f"   Product: {order_data['product_id']} (quantity: {order_data['quantity']} - out of stock!)")
    print(f"   Amount: ${order_data['payment_amount']:.2f}")
    
    # Create transaction
    result = await create_transaction(order_data)
    transaction_id = result['transaction_id']
    
    # Wait for completion
    final_status = await wait_for_transaction_completion(transaction_id)
    
    # Print results
    await print_transaction_summary(final_status)
    
    expected_state = "ABORTED"
    actual_state = final_status['state']
    
    if actual_state == expected_state:
        print(f"✅ TEST PASSED: Transaction {expected_state} due to out of stock product")
    else:
        print(f"❌ TEST FAILED: Expected {expected_state}, got {actual_state}")
    
    print("\n")


async def test_multiple_successful_transactions():
    """Test Scenario 5: Multiple successful transactions in parallel."""
    print("🧪 TEST 5: Multiple Parallel Transactions")
    print("=" * 60)
    
    orders = [
        {
            "order_id": "ORD-PARALLEL-001",
            "product_id": 124,
            "quantity": 1,
            "payment_amount": 29.99,
            "shipping_address": "111 Parallel St, Concurrent City, CA 90214"
        },
        {
            "order_id": "ORD-PARALLEL-002",
            "product_id": 125,
            "quantity": 2,
            "payment_amount": 159.98,
            "shipping_address": "222 Parallel St, Concurrent City, CA 90214"
        },
        {
            "order_id": "ORD-PARALLEL-003",
            "product_id": 126,
            "quantity": 1,
            "payment_amount": 299.99,
            "shipping_address": "333 Parallel St, Concurrent City, CA 90214"
        }
    ]
    
    print(f"📦 Creating {len(orders)} parallel orders...")
    
    # Create all transactions in parallel
    tasks = [create_transaction(order) for order in orders]
    results = await asyncio.gather(*tasks)
    
    transaction_ids = [result['transaction_id'] for result in results]
    print(f"✅ Created transactions: {[tid[-8:] for tid in transaction_ids]}")
    
    # Wait for all to complete
    tasks = [wait_for_transaction_completion(tid, 45) for tid in transaction_ids]
    final_statuses = await asyncio.gather(*tasks)
    
    # Print results
    success_count = 0
    for i, status in enumerate(final_statuses):
        print(f"\n📋 Transaction {i+1}:")
        await print_transaction_summary(status)
        if status['state'] == 'COMMITTED':
            success_count += 1
    
    print(f"\n✅ TEST SUMMARY: {success_count}/{len(orders)} transactions succeeded")
    print("\n")


async def run_all_tests():
    """Run all test scenarios."""
    print("🎯 2PC Demo Test Suite")
    print("=" * 80)
    print("This test suite demonstrates various 2PC transaction outcomes:")
    print("1. Successful transactions (all participants vote YES)")
    print("2. Failed transactions (participants vote NO)")
    print("3. Different failure reasons (inventory, payment, etc.)")
    print("4. Parallel transaction handling")
    print("=" * 80)
    print()
    
    # Wait for services
    await wait_for_services()
    
    # Check initial state
    await check_initial_state()
    
    # Run test scenarios
    await test_successful_transaction()
    await test_insufficient_inventory()
    await test_insufficient_funds()
    await test_out_of_stock_product()
    await test_multiple_successful_transactions()
    
    print("🎉 All tests completed!")
    print("\nYou can also:")
    print("1. Check service logs to see detailed 2PC protocol execution")
    print("2. Visit http://localhost:8000/docs for API documentation")
    print("3. Manually create transactions via the API endpoints")


if __name__ == "__main__":
    asyncio.run(run_all_tests())
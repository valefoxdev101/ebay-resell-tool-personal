#!/usr/bin/env python
"""
Check for new eBay orders and display them
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import PersonalDropshippingBot
from datetime import datetime
import click


@click.command()
@click.option('--days', default=7, help='Check orders from last N days')
@click.option('--export', is_flag=True, help='Export orders to CSV')
def check_orders(days, export):
    """Check recent eBay orders"""
    
    bot = PersonalDropshippingBot()
    
    print(f"Checking orders from last {days} days...\n")
    
    # Get orders from eBay
    orders = bot.ebay_client.get_orders(days_back=days)
    
    if not orders:
        print("No orders found.")
        return
    
    print(f"Found {len(orders)} orders:\n")
    
    order_details = []
    
    for order in orders:
        order_id = order.get('OrderID')
        buyer = order.get('BuyerUserID')
        created = order.get('CreatedTime', '')
        status = order.get('OrderStatus')
        total = order.get('Total', {}).get('value', 0)
        
        print(f"Order ID: {order_id}")
        print(f"Buyer: {buyer}")
        print(f"Date: {created}")
        print(f"Status: {status}")
        print(f"Total: ${total}")
        
        # Get transactions
        transactions = order.get('TransactionArray', {}).get('Transaction', [])
        if not isinstance(transactions, list):
            transactions = [transactions]
        
        print("Items:")
        for trans in transactions:
            item = trans.get('Item', {})
            title = item.get('Title', 'Unknown')
            quantity = trans.get('QuantityPurchased', 1)
            price = trans.get('TransactionPrice', {}).get('value', 0)
            
            print(f"  - {title} (Qty: {quantity}) - ${price}")
            
            order_details.append({
                'order_id': order_id,
                'buyer': buyer,
                'date': created,
                'item_title': title,
                'quantity': quantity,
                'price': price,
                'total': total,
                'status': status
            })
        
        print("-" * 50)
    
    # Check database for fulfillment status
    print("\nChecking fulfillment status...")
    
    from src.database.models import Order as DBOrder
    
    pending_orders = bot.session.query(DBOrder).filter_by(status='pending').all()
    if pending_orders:
        print(f"\n{len(pending_orders)} orders pending fulfillment:")
        for order in pending_orders:
            print(f"  - Order {order.ebay_order_id}: {order.buyer_username}")
    
    # Export if requested
    if export:
        import pandas as pd
        df = pd.DataFrame(order_details)
        filename = f"orders_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        df.to_csv(filename, index=False)
        print(f"\nOrders exported to {filename}")


if __name__ == "__main__":
    check_orders()
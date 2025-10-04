#!/usr/bin/env python
"""
Update prices for all active eBay listings based on AliExpress changes
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import PersonalDropshippingBot
import click


@click.command()
@click.option('--dry-run', is_flag=True, help='Check prices without updating eBay')
@click.option('--force', is_flag=True, help='Force update all prices regardless of change')
def update_prices(dry_run, force):
    """Update eBay prices based on AliExpress changes"""
    
    bot = PersonalDropshippingBot()
    
    print("Checking prices for all active listings...\n")
    
    from src.database.models import Product
    active_products = bot.session.query(Product).filter_by(active=True).all()
    
    if not active_products:
        print("No active products found.")
        return
    
    print(f"Found {len(active_products)} active products\n")
    
    updates_needed = []
    
    for product in active_products:
        print(f"Checking: {product.title}")
        print(f"  AliExpress URL: {product.aliexpress_url}")
        print(f"  Current price: ${product.aliexpress_price}")
        
        try:
            # Scrape current price
            product_data = bot.scraper.get_product_details(product.aliexpress_url)
            
            if not product_data:
                print("  ✗ Failed to scrape product")
                continue
            
            new_price = product_data['price']['current']
            price_change = new_price - product.aliexpress_price
            percent_change = (abs(price_change) / product.aliexpress_price) * 100
            
            print(f"  New price: ${new_price} ({'+' if price_change > 0 else ''}{price_change:.2f}, {percent_change:.1f}%)")
            
            if force or percent_change > 5:
                new_ebay_price = round(new_price * 2.0, 2)
                updates_needed.append({
                    'product': product,
                    'old_price': product.aliexpress_price,
                    'new_price': new_price,
                    'new_ebay_price': new_ebay_price
                })
                print(f"  → eBay price would be: ${new_ebay_price}")
            else:
                print("  ✓ No significant change")
                
        except Exception as e:
            print(f"  ✗ Error: {str(e)}")
        
        print()
    
    # Show summary
    if updates_needed:
        print(f"\n{len(updates_needed)} products need price updates:")
        for update in updates_needed:
            product = update['product']
            print(f"\n{product.title}")
            print(f"  AliExpress: ${update['old_price']} → ${update['new_price']}")
            print(f"  eBay: ${product.ebay_price} → ${update['new_ebay_price']}")
        
        if not dry_run:
            confirm = input("\nProceed with updates? (y/n): ").strip().lower()
            if confirm == 'y':
                print("\nUpdating prices...")
                for update in updates_needed:
                    product = update['product']
                    success = bot.ebay_client.revise_listing(
                        product.ebay_item_id,
                        {'StartPrice': str(update['new_ebay_price'])}
                    )
                    
                    if success:
                        product.aliexpress_price = update['new_price']
                        product.ebay_price = update['new_ebay_price']
                        bot.session.commit()
                        print(f"✓ Updated {product.title}")
                    else:
                        print(f"✗ Failed to update {product.title}")
        else:
            print("\n(Dry run - no changes made)")
    else:
        print("\nNo price updates needed.")
    
    # Cleanup
    if bot.scraper and bot.scraper.driver:
        bot.scraper.close()


if __name__ == "__main__":
    update_prices()
#!/usr/bin/env python
"""
Quick script to list a single product from AliExpress to eBay
Usage: python list_product.py <aliexpress_url>
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import PersonalDropshippingBot
import click


@click.command()
@click.argument('url')
@click.option('--dry-run', is_flag=True, help='Test scraping without listing on eBay')
def list_product(url, dry_run):
    """List a product from AliExpress URL to eBay"""
    
    bot = PersonalDropshippingBot()
    
    if dry_run:
        # Just test scraping
        print(f"Testing scrape for: {url}")
        scraper = bot.scraper
        product_data = scraper.get_product_details(url)
        
        if product_data:
            print("\nProduct Details:")
            print(f"Title: {product_data.get('title')}")
            print(f"Price: ${product_data.get('price', {}).get('current', 0)}")
            print(f"Images: {len(product_data.get('images', []))} found")
            print(f"Variations: {len(product_data.get('variations', []))}")
            print(f"Shipping: {product_data.get('shipping')}")
            
            # Calculate eBay price
            aliexpress_price = product_data['price']['current']
            ebay_price = round(aliexpress_price * 2.0, 2)
            profit = ebay_price - aliexpress_price
            margin = (profit / ebay_price) * 100
            
            print(f"\nPricing:")
            print(f"AliExpress: ${aliexpress_price}")
            print(f"eBay Price: ${ebay_price}")
            print(f"Profit: ${profit:.2f} ({margin:.1f}%)")
        else:
            print("Failed to scrape product!")
    else:
        # Actually list the product
        success = bot.find_and_list_product(url)
        if success:
            print("✓ Product listed successfully!")
        else:
            print("✗ Failed to list product")
    
    # Cleanup
    if bot.scraper and bot.scraper.driver:
        bot.scraper.close()


if __name__ == "__main__":
    list_product()
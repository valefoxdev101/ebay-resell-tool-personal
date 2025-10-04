#!/usr/bin/env python
"""
Search for products on AliExpress and analyze profit potential
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.scrapers.aliexpress_scraper import PersonalAliExpressScraper
from config.personal_config import PRICE_MULTIPLIER, MINIMUM_PROFIT_MARGIN, MAXIMUM_ITEM_COST
import click


@click.command()
@click.argument('keyword')
@click.option('--max-results', default=10, help='Maximum number of results')
@click.option('--min-profit', default=MINIMUM_PROFIT_MARGIN, help='Minimum profit margin %')
@click.option('--max-cost', default=MAXIMUM_ITEM_COST, help='Maximum item cost')
def search_products(keyword, max_results, min_profit, max_cost):
    """Search AliExpress for profitable products"""
    
    print(f"Searching for '{keyword}'...")
    print(f"Filters: Max cost ${max_cost}, Min profit {min_profit}%\n")
    
    scraper = PersonalAliExpressScraper(headless=True)
    
    try:
        products = scraper.search_products(keyword, max_results)
        
        if not products:
            print("No products found.")
            return
        
        print(f"Found {len(products)} products:\n")
        
        profitable_products = []
        
        for i, product in enumerate(products, 1):
            price = product.get('price', 0)
            
            if price > max_cost:
                continue
            
            ebay_price = round(price * PRICE_MULTIPLIER, 2)
            profit = ebay_price - price
            margin = (profit / ebay_price) * 100
            
            if margin < min_profit:
                continue
            
            print(f"{i}. {product.get('title', 'Unknown')[:60]}...")
            print(f"   AliExpress: ${price}")
            print(f"   eBay Price: ${ebay_price}")
            print(f"   Profit: ${profit:.2f} ({margin:.1f}%)")
            print(f"   URL: {product.get('url', '')}")
            print()
            
            profitable_products.append({
                **product,
                'ebay_price': ebay_price,
                'profit': profit,
                'margin': margin
            })
        
        if profitable_products:
            print(f"\nFound {len(profitable_products)} profitable products!")
            
            # Option to list products
            if click.confirm("\nWould you like to see URLs for quick listing?"):
                print("\nQuick listing commands:")
                for p in profitable_products[:5]:  # Top 5
                    print(f"python scripts/list_product.py \"{p['url']}\"")
        else:
            print("\nNo profitable products found with current criteria.")
            print("Try adjusting filters or searching different keywords.")
    
    finally:
        scraper.close()


if __name__ == "__main__":
    search_products()
"""
Personal AliExpress to eBay Dropshipping Tool
Main orchestrator for automated listing and order management
"""

import logging
import time
from datetime import datetime, timedelta
import schedule
import sys
import os

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

from config.personal_config import *
from sqlalchemy import func
from src.scrapers.aliexpress_scraper import PersonalAliExpressScraper
from src.ebay_api.ebay_client import PersonalEbayClient
from src.database.models import (
    init_database, get_session, Product, Order, PriceHistory, 
    log_activity, get_or_create_setting
)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class PersonalDropshippingBot:
    """Main bot for personal dropshipping automation"""
    
    def __init__(self):
        logger.info("Initializing Personal Dropshipping Bot...")
        
        # Initialize database
        self.engine = init_database(DATABASE_PATH)
        self.session = get_session(self.engine)
        
        # Initialize clients
        self.ebay_client = PersonalEbayClient(
            app_id=EBAY_APP_ID,
            cert_id=EBAY_CERT_ID,
            dev_id=EBAY_DEV_ID,
            token=EBAY_TOKEN,
            site_id="0"  # US site
        )
        
        self.scraper = PersonalAliExpressScraper(headless=USE_HEADLESS)
        
        # Verify eBay token on startup
        if not self.ebay_client.verify_token():
            logger.error("eBay token is invalid! Please update your token.")
            raise Exception("Invalid eBay token")
            
        logger.info("Bot initialized successfully!")
    
    def find_and_list_product(self, aliexpress_url: str) -> bool:
        """
        Find a product on AliExpress and list it on eBay
        
        Args:
            aliexpress_url: URL of the AliExpress product
            
        Returns:
            True if successfully listed
        """
        try:
            logger.info(f"Processing product: {aliexpress_url}")
            
            # Check if already listed
            existing = self.session.query(Product).filter_by(
                aliexpress_url=aliexpress_url
            ).first()
            
            if existing and existing.active:
                logger.info(f"Product already listed with eBay ID: {existing.ebay_item_id}")
                return False
            
            # Scrape product details
            product_data = self.scraper.get_product_details(aliexpress_url)
            if not product_data:
                logger.error("Failed to scrape product details")
                return False
            
            # Check if product meets criteria
            aliexpress_price = product_data['price']['current']
            if aliexpress_price > MAXIMUM_ITEM_COST:
                logger.info(f"Product too expensive: ${aliexpress_price}")
                return False
            
            # Calculate eBay price
            ebay_price = round(aliexpress_price * PRICE_MULTIPLIER, 2)
            profit_margin = ((ebay_price - aliexpress_price) / ebay_price) * 100
            
            if profit_margin < MINIMUM_PROFIT_MARGIN:
                logger.info(f"Profit margin too low: {profit_margin:.1f}%")
                return False
            
            # Adjust shipping time
            if product_data.get('shipping'):
                product_data['shipping']['estimated_days_max'] += SHIPPING_BUFFER_DAYS
            
            # List on eBay
            logger.info(f"Listing on eBay at ${ebay_price} ({profit_margin:.1f}% margin)")
            item_id = self.ebay_client.create_listing(product_data)
            
            if item_id:
                # Save to database
                product = Product(
                    aliexpress_id=product_data['product_id'],
                    aliexpress_url=aliexpress_url,
                    ebay_item_id=item_id,
                    title=product_data['title'],
                    aliexpress_price=aliexpress_price,
                    ebay_price=ebay_price,
                    images=product_data.get('images', []),
                    variations=product_data.get('variations'),
                    specifications=product_data.get('specifics')
                )
                self.session.add(product)
                self.session.commit()
                
                # Log activity
                log_activity(
                    self.session,
                    'listing_created',
                    f"Listed {product_data['title']} for ${ebay_price}",
                    {
                        'aliexpress_id': product_data['product_id'],
                        'ebay_item_id': item_id,
                        'profit_margin': profit_margin
                    }
                )
                
                logger.info(f"Successfully listed! eBay Item ID: {item_id}")
                return True
            else:
                logger.error("Failed to create eBay listing")
                return False
                
        except Exception as e:
            logger.error(f"Error listing product: {str(e)}")
            log_activity(
                self.session,
                'listing_error',
                f"Failed to list product from {aliexpress_url}",
                success=False,
                error=str(e)
            )
            return False
    
    def check_and_update_prices(self):
        """Check and update prices for all active listings"""
        logger.info("Checking prices for active listings...")
        
        active_products = self.session.query(Product).filter_by(active=True).all()
        
        for product in active_products:
            try:
                # Skip if checked recently
                if product.last_checked and \
                   product.last_checked > datetime.utcnow() - timedelta(hours=6):
                    continue
                
                # Get current price from AliExpress
                product_data = self.scraper.get_product_details(product.aliexpress_url)
                if not product_data:
                    logger.warning(f"Could not check price for {product.title}")
                    continue
                
                current_price = product_data['price']['current']
                
                # Record price history
                price_history = PriceHistory(
                    aliexpress_id=product.aliexpress_id,
                    price=current_price
                )
                self.session.add(price_history)
                
                # Update if price changed significantly (>5%)
                if abs(current_price - product.aliexpress_price) / product.aliexpress_price > 0.05:
                    old_price = product.aliexpress_price
                    new_ebay_price = round(current_price * PRICE_MULTIPLIER, 2)
                    
                    # Update eBay listing
                    success = self.ebay_client.revise_listing(
                        product.ebay_item_id,
                        {'StartPrice': str(new_ebay_price)}
                    )
                    
                    if success:
                        product.aliexpress_price = current_price
                        product.ebay_price = new_ebay_price
                        
                        log_activity(
                            self.session,
                            'price_updated',
                            f"Updated price for {product.title}",
                            {
                                'old_price': old_price,
                                'new_price': current_price,
                                'ebay_price': new_ebay_price
                            }
                        )
                
                product.last_checked = datetime.utcnow()
                self.session.commit()
                
            except Exception as e:
                logger.error(f"Error updating price for {product.title}: {str(e)}")
    
    def check_new_orders(self):
        """Check for new eBay orders"""
        logger.info("Checking for new orders...")
        
        try:
            orders = self.ebay_client.get_orders(days_back=2)
            
            for order_data in orders:
                try:
                    order_id = order_data.get('OrderID')
                    
                    # Skip if already processed
                    existing = self.session.query(Order).filter_by(
                        ebay_order_id=order_id
                    ).first()
                    if existing:
                        continue
                    
                    # Process each transaction in the order
                    transactions = order_data.get('TransactionArray', {}).get('Transaction', [])
                    if not isinstance(transactions, list):
                        transactions = [transactions]
                    
                    for transaction in transactions:
                        item_id = transaction.get('Item', {}).get('ItemID')
                        
                        # Find product in database
                        product = self.session.query(Product).filter_by(
                            ebay_item_id=item_id
                        ).first()
                        
                        if not product:
                            logger.warning(f"Product not found for item {item_id}")
                            continue
                        
                        # Create order record
                        order = Order(
                            ebay_order_id=order_id,
                            ebay_item_id=item_id,
                            aliexpress_id=product.aliexpress_id,
                            buyer_username=order_data.get('BuyerUserID'),
                            quantity=int(transaction.get('QuantityPurchased', 1)),
                            sale_price=float(transaction.get('TransactionPrice', {}).get('value', 0)),
                            order_date=datetime.fromisoformat(
                                order_data.get('CreatedTime', '').replace('Z', '+00:00')
                            ),
                            paid_date=datetime.fromisoformat(
                                order_data.get('PaidTime', '').replace('Z', '+00:00')
                            ) if order_data.get('PaidTime') else None,
                            status='pending'
                        )
                        
                        # Add shipping address
                        shipping = order_data.get('ShippingAddress', {})
                        order.ship_to_name = shipping.get('Name')
                        order.ship_to_address = f"{shipping.get('Street1', '')} {shipping.get('Street2', '')}".strip()
                        order.ship_to_city = shipping.get('CityName')
                        order.ship_to_state = shipping.get('StateOrProvince')
                        order.ship_to_zip = shipping.get('PostalCode')
                        order.ship_to_country = shipping.get('Country')
                        
                        self.session.add(order)
                        
                        # Update product metrics
                        product.sold_quantity += order.quantity
                        
                        log_activity(
                            self.session,
                            'order_received',
                            f"New order for {product.title}",
                            {
                                'order_id': order_id,
                                'quantity': order.quantity,
                                'buyer': order.buyer_username
                            }
                        )
                        
                        logger.info(f"New order received: {order_id} for {product.title}")
                        
                        # If auto-ordering is enabled, create a task
                        if ENABLE_AUTO_ORDERING:
                            # This would need implementation of AliExpress ordering
                            logger.info("Auto-ordering is not yet implemented")
                    
                    self.session.commit()
                    
                except Exception as e:
                    logger.error(f"Error processing order {order_data.get('OrderID')}: {str(e)}")
                    
        except Exception as e:
            logger.error(f"Error checking orders: {str(e)}")
    
    def cleanup_ended_listings(self):
        """Remove ended eBay listings from tracking"""
        logger.info("Checking for ended listings...")
        
        try:
            # Get active listings from eBay
            ebay_response = self.ebay_client.get_my_ebay_selling()
            active_items = ebay_response.get('ActiveList', {}).get('ItemArray', {}).get('Item', [])
            
            if not isinstance(active_items, list):
                active_items = [active_items] if active_items else []
            
            active_item_ids = {item.get('ItemID') for item in active_items}
            
            # Check database products
            db_products = self.session.query(Product).filter_by(active=True).all()
            
            for product in db_products:
                if product.ebay_item_id not in active_item_ids:
                    logger.info(f"Listing ended for: {product.title}")
                    product.active = False
                    
                    log_activity(
                        self.session,
                        'listing_ended',
                        f"Listing ended for {product.title}",
                        {'ebay_item_id': product.ebay_item_id}
                    )
            
            self.session.commit()
            
        except Exception as e:
            logger.error(f"Error cleaning up listings: {str(e)}")
    
    def generate_report(self):
        """Generate performance report"""
        logger.info("Generating performance report...")
        
        # Get metrics
        total_products = self.session.query(Product).count()
        active_products = self.session.query(Product).filter_by(active=True).count()
        total_orders = self.session.query(Order).count()
        pending_orders = self.session.query(Order).filter_by(status='pending').count()
        
        # Calculate totals
        total_revenue = self.session.query(
            func.sum(Order.sale_price * Order.quantity)
        ).scalar() or 0
        
        report = f"""
        === Dropshipping Performance Report ===
        Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}
        
        Products:
        - Total Listed: {total_products}
        - Currently Active: {active_products}
        
        Orders:
        - Total Orders: {total_orders}
        - Pending Fulfillment: {pending_orders}
        
        Revenue:
        - Total Sales: ${total_revenue:.2f}
        
        =====================================
        """
        
        logger.info(report)
        return report
    
    def run_scheduled_tasks(self):
        """Setup and run scheduled tasks"""
        # Schedule tasks
        schedule.every(CHECK_INVENTORY_HOURS).hours.do(self.check_and_update_prices)
        schedule.every(CHECK_ORDERS_MINUTES).minutes.do(self.check_new_orders)
        schedule.every(12).hours.do(self.cleanup_ended_listings)
        schedule.every().day.at("09:00").do(self.generate_report)
        
        logger.info("Scheduler started. Press Ctrl+C to stop.")
        
        while True:
            try:
                schedule.run_pending()
                time.sleep(60)  # Check every minute
            except KeyboardInterrupt:
                logger.info("Stopping scheduler...")
                break
            except Exception as e:
                logger.error(f"Scheduler error: {str(e)}")
                time.sleep(60)


def main():
    """Main entry point"""
    bot = PersonalDropshippingBot()
    
    # Example: List a single product
    # bot.find_and_list_product("https://www.aliexpress.com/item/1005001234567890.html")
    
    # Run scheduled tasks
    bot.run_scheduled_tasks()


if __name__ == "__main__":
    main()
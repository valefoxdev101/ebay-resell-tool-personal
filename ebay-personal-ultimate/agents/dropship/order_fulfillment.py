"""Order fulfillment agent for automated shipping."""
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
import json
from loguru import logger

from .base_agent import BaseAgent, AgentMessage, MessagePriority
from ..api import EbayAPI
from ..scraping import AliExpressScraper
from ..models import get_database, Order, Product
from ..utils import CredentialManager


class OrderFulfillmentAgent(BaseAgent):
    """Handles order fulfillment and shipping automation."""
    
    def __init__(self):
        super().__init__("order_fulfillment", "Order Fulfillment")
        self.ebay_api = None
        self.db_session = None
        self.tracking_updates = asyncio.Queue()
        
    def _register_handlers(self):
        """Register message handlers."""
        self.register_handler("new_ebay_order", self._handle_new_order)
        self.register_handler("tracking_update", self._handle_tracking_update)
        self.register_handler("order_status", self._handle_order_status)
        
    async def initialize(self):
        """Initialize the fulfillment agent."""
        cm = CredentialManager()
        credentials = cm.load_credentials()
        
        self.ebay_api = EbayAPI(credentials['ebay'])
        self.ali_credentials = credentials['aliexpress']
        
        # Initialize database
        _, Session = get_database()
        self.db_session = Session()
        
        # Start background tasks
        asyncio.create_task(self._check_ebay_orders())
        asyncio.create_task(self._update_tracking_numbers())
        
        self.logger.info("Order fulfillment agent initialized")
        
    async def process_message(self, message: AgentMessage):
        """Process incoming messages."""
        handler = self.message_handlers.get(message.message_type)
        if handler:
            response = await handler(message)
            if response and message.correlation_id:
                await self.send_message(
                    message.sender,
                    f"{message.message_type}_response",
                    response,
                    MessagePriority.MEDIUM,
                    message.correlation_id
                )
                
    async def _check_ebay_orders(self):
        """Periodically check for new eBay orders."""
        while self.running:
            try:
                # Check every 5 minutes
                await asyncio.sleep(300)
                
                self.logger.info("Checking for new eBay orders...")
                
                async with self.ebay_api:
                    orders = await asyncio.to_thread(
                        self.ebay_api.get_orders,
                        days_back=1
                    )
                    
                for order in orders:
                    # Check if already processed
                    existing = self.db_session.query(Order).filter_by(
                        ebay_order_id=order['orderId']
                    ).first()
                    
                    if not existing:
                        await self._process_new_order(order)
                        
            except Exception as e:
                self.logger.error(f"Error checking orders: {e}")
                
    async def _process_new_order(self, ebay_order: Dict[str, Any]):
        """Process a new eBay order."""
        self.logger.info(f"Processing new order: {ebay_order['orderId']}")
        
        for line_item in ebay_order.get('lineItems', []):
            # Get product by SKU (which is our product ID)
            sku = line_item.get('sku')
            if not sku:
                continue
                
            product = self.db_session.query(Product).filter_by(id=sku).first()
            if not product:
                self.logger.error(f"Product not found for SKU: {sku}")
                continue
                
            # Extract shipping address
            shipping_address = self._extract_shipping_address(
                ebay_order['fulfillmentStartInstructions'][0]['shippingStep']['shipTo']
            )
            
            # Create order record
            order = Order(
                ebay_order_id=ebay_order['orderId'],
                product_id=product.id,
                customer_name=shipping_address['name'],
                customer_address=shipping_address,
                ebay_price=float(line_item['total']['value']),
                ebay_order_date=datetime.fromisoformat(ebay_order['creationDate'].rstrip('Z')),
                status='pending'
            )
            self.db_session.add(order)
            self.db_session.commit()
            
            # Place order on AliExpress
            await self._place_aliexpress_order(order, product, shipping_address)
            
    async def _place_aliexpress_order(self, order: Order, product: Product, 
                                     shipping_address: Dict[str, Any]):
        """Place order on AliExpress with customer's address."""
        try:
            async with AliExpressScraper(self.ali_credentials) as scraper:
                # Login if needed
                if not scraper.logged_in:
                    login_success = await asyncio.to_thread(scraper.login)
                    if not login_success:
                        self.logger.error("Failed to login to AliExpress")
                        return
                        
                # Place order
                success, ali_order_id = await asyncio.to_thread(
                    scraper.place_order,
                    product.aliexpress_url,
                    shipping_address,
                    quantity=1
                )
                
                if success:
                    # Update order record
                    order.aliexpress_order_id = ali_order_id
                    order.aliexpress_order_date = datetime.utcnow()
                    order.aliexpress_cost = product.aliexpress_price + product.aliexpress_shipping
                    order.profit = order.ebay_price - order.aliexpress_cost
                    order.status = 'ordered'
                    self.db_session.commit()
                    
                    # Send notification
                    await self.send_message(
                        "BROADCAST",
                        "order_placed",
                        {
                            'ebay_order_id': order.ebay_order_id,
                            'aliexpress_order_id': ali_order_id,
                            'customer': order.customer_name,
                            'profit': order.profit
                        }
                    )
                    
                    self.logger.info(f"Successfully placed AliExpress order: {ali_order_id}")
                else:
                    order.status = 'failed'
                    self.db_session.commit()
                    self.logger.error(f"Failed to place AliExpress order for {order.ebay_order_id}")
                    
        except Exception as e:
            self.logger.error(f"Error placing AliExpress order: {e}")
            order.status = 'error'
            self.db_session.commit()
            
    async def _update_tracking_numbers(self):
        """Check for tracking numbers and update eBay."""
        while self.running:
            try:
                # Check every hour
                await asyncio.sleep(3600)
                
                # Get orders awaiting tracking
                pending_tracking = self.db_session.query(Order).filter(
                    Order.status == 'ordered',
                    Order.tracking_number.is_(None),
                    Order.aliexpress_order_date > datetime.utcnow() - timedelta(days=7)
                ).all()
                
                for order in pending_tracking:
                    tracking = await self._get_tracking_number(order.aliexpress_order_id)
                    
                    if tracking:
                        # Update order
                        order.tracking_number = tracking['tracking_number']
                        order.status = 'shipped'
                        self.db_session.commit()
                        
                        # Update eBay
                        await self._update_ebay_tracking(
                            order.ebay_order_id,
                            tracking['tracking_number'],
                            tracking.get('carrier', 'Other')
                        )
                        
            except Exception as e:
                self.logger.error(f"Error updating tracking: {e}")
                
    async def _get_tracking_number(self, ali_order_id: str) -> Optional[Dict[str, Any]]:
        """Get tracking number from AliExpress."""
        try:
            async with AliExpressScraper(self.ali_credentials) as scraper:
                if not scraper.logged_in:
                    await asyncio.to_thread(scraper.login)
                    
                tracking_info = await asyncio.to_thread(
                    scraper.track_order,
                    ali_order_id
                )
                
                if tracking_info.get('tracking_number'):
                    return tracking_info
                    
        except Exception as e:
            self.logger.error(f"Error getting tracking: {e}")
            
        return None
        
    async def _update_ebay_tracking(self, order_id: str, tracking_number: str, carrier: str):
        """Update tracking on eBay."""
        try:
            async with self.ebay_api:
                success = await asyncio.to_thread(
                    self.ebay_api.update_tracking,
                    order_id,
                    tracking_number,
                    carrier
                )
                
                if success:
                    self.logger.info(f"Updated eBay tracking for order {order_id}")
                    
                    # Send notification
                    await self.send_message(
                        "BROADCAST",
                        "tracking_updated",
                        {
                            'order_id': order_id,
                            'tracking_number': tracking_number,
                            'carrier': carrier
                        }
                    )
                else:
                    self.logger.error(f"Failed to update eBay tracking for {order_id}")
                    
        except Exception as e:
            self.logger.error(f"Error updating eBay tracking: {e}")
            
    def _extract_shipping_address(self, ebay_address: Dict[str, Any]) -> Dict[str, str]:
        """Extract and format shipping address."""
        contact = ebay_address.get('contactAddress', {})
        
        return {
            'name': contact.get('fullName', ''),
            'address1': contact.get('addressLine1', ''),
            'address2': contact.get('addressLine2', ''),
            'city': contact.get('city', ''),
            'state': contact.get('stateOrProvince', ''),
            'zip': contact.get('postalCode', ''),
            'country': contact.get('countryCode', 'US'),
            'phone': ebay_address.get('primaryPhone', {}).get('phoneNumber', '')
        }
        
    async def _handle_new_order(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle notification of new order."""
        order_data = message.content
        
        # Process the order
        await self._process_new_order(order_data)
        
        return {
            'success': True,
            'order_id': order_data.get('orderId')
        }
        
    async def _handle_tracking_update(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle tracking update request."""
        order_id = message.content.get('order_id')
        tracking_number = message.content.get('tracking_number')
        carrier = message.content.get('carrier', 'Other')
        
        # Update eBay
        await self._update_ebay_tracking(order_id, tracking_number, carrier)
        
        return {
            'success': True,
            'updated': True
        }
        
    async def _handle_order_status(self, message: AgentMessage) -> Dict[str, Any]:
        """Get status of orders."""
        status_filter = message.content.get('status', 'all')
        
        if status_filter == 'all':
            orders = self.db_session.query(Order).all()
        else:
            orders = self.db_session.query(Order).filter_by(status=status_filter).all()
            
        return {
            'orders': [
                {
                    'ebay_order_id': o.ebay_order_id,
                    'status': o.status,
                    'customer': o.customer_name,
                    'profit': o.profit,
                    'tracking': o.tracking_number
                }
                for o in orders[-20:]  # Last 20 orders
            ],
            'total_count': len(orders)
        }
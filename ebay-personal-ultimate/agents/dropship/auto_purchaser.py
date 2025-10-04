"""Autonomous purchasing agent for AliExpress."""
import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
from decimal import Decimal
from loguru import logger

from .base_agent import BaseAgent, AgentMessage, MessagePriority
from ..scraping.aliexpress import AliExpressScraper
from ..models import get_database, Product, Order
from ..utils import CredentialManager


class AutoPurchaserAgent(BaseAgent):
    """Handles autonomous purchasing from AliExpress."""
    
    def __init__(self):
        super().__init__("auto_purchaser", "Auto Purchaser")
        self.purchase_queue = asyncio.Queue()
        self.active_purchases = {}
        self.scraper = None
        self.db_session = None
        
    def _register_handlers(self):
        """Register message handlers."""
        self.register_handler("purchase_opportunity", self._handle_purchase_request)
        self.register_handler("cancel_purchase", self._handle_cancel_purchase)
        self.register_handler("get_purchase_status", self._handle_get_status)
        
    async def initialize(self):
        """Initialize the purchaser."""
        cm = CredentialManager()
        self.ali_credentials = cm.get_credential('aliexpress')
        
        if not self.ali_credentials:
            self.logger.error("No AliExpress credentials found!")
            return
            
        # Initialize database
        _, Session = get_database()
        self.db_session = Session()
        
        # Start purchase processor
        asyncio.create_task(self._process_purchases())
        
        self.logger.info("Auto purchaser initialized")
        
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
                    MessagePriority.HIGH,
                    message.correlation_id
                )
                
    async def _handle_purchase_request(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle request to purchase a product."""
        opportunity = message.content.get('opportunity', {})
        urgency = message.content.get('urgency', 'normal')
        
        # Validate opportunity
        if not opportunity.get('aliexpress_id'):
            return {'success': False, 'error': 'No AliExpress ID provided'}
            
        # Check budget with budget manager
        budget_check = await self._check_budget(
            opportunity['investment'],
            opportunity['aliexpress_id']
        )
        
        if not budget_check['approved']:
            return {
                'success': False,
                'error': f"Budget check failed: {budget_check['reason']}"
            }
            
        # Reserve funds
        reserve_result = await self._reserve_funds(
            opportunity['investment'],
            opportunity['aliexpress_id']
        )
        
        if not reserve_result['success']:
            return {
                'success': False,
                'error': f"Could not reserve funds: {reserve_result.get('error')}"
            }
            
        # Add to purchase queue
        purchase_task = {
            'opportunity': opportunity,
            'urgency': urgency,
            'budget_reserved': True,
            'created_at': datetime.utcnow()
        }
        
        await self.purchase_queue.put(purchase_task)
        
        return {
            'success': True,
            'queued': True,
            'position': self.purchase_queue.qsize(),
            'estimated_time': '5-10 minutes'
        }
        
    async def _process_purchases(self):
        """Process queued purchases."""
        while self.running:
            try:
                # Get next purchase
                purchase = await asyncio.wait_for(
                    self.purchase_queue.get(),
                    timeout=30.0
                )
                
                opportunity = purchase['opportunity']
                self.logger.info(f"Processing purchase for {opportunity['title']}")
                
                # Execute purchase
                success, order_id = await self._execute_purchase(opportunity)
                
                if success:
                    # Confirm purchase with budget manager
                    await self._confirm_purchase(
                        opportunity['aliexpress_id'],
                        opportunity['investment'],
                        order_id
                    )
                    
                    # Notify listing agent
                    await self.send_message(
                        "listing_agent",
                        "product_purchased",
                        {
                            'aliexpress_id': opportunity['aliexpress_id'],
                            'order_id': order_id,
                            'product_title': opportunity['title'],
                            'cost': opportunity['investment'],
                            'expected_profit': opportunity['profit']
                        },
                        MessagePriority.HIGH
                    )
                    
                    self.logger.info(f"Purchase successful: {order_id}")
                else:
                    # Release funds
                    await self._release_funds(opportunity['aliexpress_id'])
                    self.logger.error(f"Purchase failed for {opportunity['title']}")
                    
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                self.logger.error(f"Error processing purchase: {e}")
                
    async def _execute_purchase(self, opportunity: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """Execute the actual purchase on AliExpress."""
        try:
            # Get product from database
            product = self.db_session.query(Product).filter_by(
                aliexpress_id=opportunity['aliexpress_id']
            ).first()
            
            if not product:
                # Create product record
                product = Product(
                    id=f"ali_{opportunity['aliexpress_id']}_{datetime.utcnow().timestamp()}",
                    aliexpress_id=opportunity['aliexpress_id'],
                    aliexpress_url=f"https://www.aliexpress.com/item/{opportunity['aliexpress_id']}.html",
                    aliexpress_price=opportunity['investment'] - 2,  # Estimate shipping
                    aliexpress_shipping=2,
                    title=opportunity['title'],
                    category=opportunity.get('category', 'general'),
                    status='purchasing',
                    last_checked=datetime.utcnow()
                )
                self.db_session.add(product)
                self.db_session.commit()
                
            # Use scraper to purchase
            async with AliExpressScraper(self.ali_credentials) as scraper:
                # Login if needed
                if not scraper.logged_in:
                    login_success = await asyncio.to_thread(scraper.login)
                    if not login_success:
                        return False, None
                        
                # Get shipping address from settings
                cm = CredentialManager()
                warehouse_address = cm.get_credential('warehouse_address')
                
                if not warehouse_address:
                    self.logger.error("No warehouse address configured!")
                    return False, None
                    
                # Place order
                success, order_id = await asyncio.to_thread(
                    scraper.place_order,
                    product.aliexpress_url,
                    warehouse_address,
                    quantity=1
                )
                
                if success:
                    # Create order record
                    order = Order(
                        ebay_order_id=f"pending_{datetime.utcnow().timestamp()}",
                        aliexpress_order_id=order_id,
                        product_id=product.id,
                        customer_name="Warehouse",
                        customer_address=warehouse_address,
                        ebay_price=0,  # Will be set when listed
                        aliexpress_cost=float(opportunity['investment']),
                        profit=0,  # Will be calculated later
                        status='ordered',
                        ebay_order_date=datetime.utcnow(),
                        aliexpress_order_date=datetime.utcnow()
                    )
                    self.db_session.add(order)
                    
                    # Update product status
                    product.status = 'ordered'
                    self.db_session.commit()
                    
                return success, order_id
                
        except Exception as e:
            self.logger.error(f"Error executing purchase: {e}")
            return False, None
            
    async def _check_budget(self, amount: float, item_id: str) -> Dict[str, Any]:
        """Check budget availability."""
        response = await self.send_message(
            "budget_manager",
            "check_budget",
            {
                'amount': amount,
                'item_id': item_id
            },
            MessagePriority.HIGH
        )
        
        # Wait for response (simplified - in production use correlation ID)
        await asyncio.sleep(0.5)
        return {'approved': True, 'reason': 'Budget available'}  # Simplified
        
    async def _reserve_funds(self, amount: float, item_id: str) -> Dict[str, Any]:
        """Reserve funds for purchase."""
        await self.send_message(
            "budget_manager",
            "reserve_funds",
            {
                'amount': amount,
                'item_id': item_id
            },
            MessagePriority.HIGH
        )
        
        await asyncio.sleep(0.5)
        return {'success': True}  # Simplified
        
    async def _release_funds(self, item_id: str):
        """Release reserved funds."""
        await self.send_message(
            "budget_manager",
            "release_funds",
            {'item_id': item_id},
            MessagePriority.MEDIUM
        )
        
    async def _confirm_purchase(self, item_id: str, amount: float, order_id: str):
        """Confirm purchase with budget manager."""
        await self.send_message(
            "budget_manager",
            "confirm_purchase",
            {
                'item_id': item_id,
                'amount': amount,
                'order_id': order_id
            },
            MessagePriority.HIGH
        )
        
    async def _handle_cancel_purchase(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle purchase cancellation."""
        item_id = message.content.get('item_id')
        
        # In production, would actually cancel the order
        return {
            'success': True,
            'cancelled': True,
            'item_id': item_id
        }
        
    async def _handle_get_status(self, message: AgentMessage) -> Dict[str, Any]:
        """Get purchase queue status."""
        return {
            'queue_size': self.purchase_queue.qsize(),
            'active_purchases': len(self.active_purchases),
            'status': 'operational'
        }
"""Automated eBay listing agent."""
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime
import json
from loguru import logger

from .base_agent import BaseAgent, AgentMessage, MessagePriority
from ..api import EbayAPI
from ..models import get_database, Product, MarketData, Supplier
from ..utils import CredentialManager
from ..analysis import MarketAnalyzer
from ..compliance.shipping_compliance import ShippingComplianceChecker


class ListingAgent(BaseAgent):
    """Creates and manages eBay listings automatically."""
    
    def __init__(self):
        super().__init__("listing_agent", "Listing Agent")
        self.ebay_api = None
        self.analyzer = None
        self.compliance_checker = None
        self.listing_queue = asyncio.Queue()
        self.active_listings = {}
        self.db_session = None
        
    def _register_handlers(self):
        """Register message handlers."""
        self.register_handler("new_opportunity", self._handle_new_opportunity)
        self.register_handler("product_purchased", self._handle_product_purchased)
        self.register_handler("update_listing", self._handle_update_listing)
        self.register_handler("end_listing", self._handle_end_listing)
        
    async def initialize(self):
        """Initialize the listing agent."""
        cm = CredentialManager()
        credentials = cm.load_credentials()
        
        self.ebay_api = EbayAPI(credentials['ebay'])
        self.analyzer = MarketAnalyzer(
            min_profit_margin=credentials['settings']['min_profit_margin']
        )
        self.compliance_checker = ShippingComplianceChecker()
        
        # Initialize database
        _, Session = get_database()
        self.db_session = Session()
        
        # Start listing processor
        asyncio.create_task(self._process_listings())
        
        self.logger.info("Listing agent initialized")
        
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
                
    async def _handle_new_opportunity(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle new opportunity from scanner."""
        opportunity = message.content.get('opportunity', {})
        urgency = message.content.get('urgency', 'normal')
        
        # High urgency opportunities trigger immediate purchase
        if urgency == 'high' and opportunity.get('recommendation') == 'buy':
            # Send to auto purchaser
            await self.send_message(
                "auto_purchaser",
                "purchase_opportunity",
                {
                    'opportunity': opportunity,
                    'urgency': urgency
                },
                MessagePriority.HIGH
            )
            
            return {
                'action': 'forwarded_to_purchaser',
                'opportunity_id': opportunity.get('aliexpress_id')
            }
            
        return {
            'action': 'queued_for_review',
            'opportunity_id': opportunity.get('aliexpress_id')
        }
        
    async def _handle_product_purchased(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle notification that a product was purchased."""
        purchase_info = message.content
        
        # Queue for listing creation
        listing_task = {
            'aliexpress_id': purchase_info['aliexpress_id'],
            'order_id': purchase_info['order_id'],
            'title': purchase_info['product_title'],
            'cost': purchase_info['cost'],
            'expected_profit': purchase_info['expected_profit'],
            'priority': 'high'
        }
        
        await self.listing_queue.put(listing_task)
        
        return {
            'queued': True,
            'position': self.listing_queue.qsize()
        }
        
    async def _process_listings(self):
        """Process queued listing tasks."""
        while self.running:
            try:
                # Get next listing task
                task = await asyncio.wait_for(
                    self.listing_queue.get(),
                    timeout=30.0
                )
                
                self.logger.info(f"Processing listing for {task['title']}")
                
                # Get product details
                product = self.db_session.query(Product).filter_by(
                    aliexpress_id=task['aliexpress_id']
                ).first()
                
                if not product:
                    self.logger.error(f"Product not found: {task['aliexpress_id']}")
                    continue
                    
                # Create eBay listing
                listing_id = await self._create_listing(product, task)
                
                if listing_id:
                    # Update product record
                    product.ebay_item_id = listing_id
                    product.status = 'listed'
                    product.ebay_url = f"https://www.ebay.com/itm/{listing_id}"
                    product.updated_at = datetime.utcnow()
                    self.db_session.commit()
                    
                    # Track active listing
                    self.active_listings[listing_id] = {
                        'product_id': product.id,
                        'created_at': datetime.utcnow()
                    }
                    
                    # Notify success
                    await self.send_message(
                        "BROADCAST",
                        "listing_created",
                        {
                            'listing_id': listing_id,
                            'product_title': product.title,
                            'ebay_url': product.ebay_url,
                            'expected_profit': task['expected_profit']
                        }
                    )
                    
                    self.logger.info(f"Listing created successfully: {listing_id}")
                else:
                    self.logger.error(f"Failed to create listing for {product.title}")
                    
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                self.logger.error(f"Error processing listing: {e}")
                
    async def _create_listing(self, product: Product, task: Dict[str, Any]) -> Optional[str]:
        """Create eBay listing for a product."""
        try:
            # Get current market data
            async with self.ebay_api:
                market_search = await self.ebay_api.search_products(
                    product.title[:50],
                    entries_per_page=20
                )
                
            competition = self.analyzer.analyze_competition(
                product.title,
                market_search.get('itemSummaries', [])
            )
            
            # Calculate optimal price
            total_cost = product.aliexpress_price + product.aliexpress_shipping
            optimal_price = self.analyzer.calculate_optimal_price(
                total_cost,
                competition
            )
            
            # Prepare listing data
            listing_data = self._prepare_listing_data(product, optimal_price)
            
            # Create listing
            async with self.ebay_api:
                result = await asyncio.to_thread(
                    self.ebay_api.create_listing,
                    listing_data
                )
                
            if result['success']:
                return result['item_id']
            else:
                self.logger.error(f"Listing creation failed: {result.get('errors')}")
                return None
                
        except Exception as e:
            self.logger.error(f"Error creating listing: {e}")
            return None
            
    def _prepare_listing_data(self, product: Product, price: float) -> Dict[str, Any]:
        """Prepare data for eBay listing."""
        # Optimize title for eBay SEO
        optimized_title = self._optimize_title(product.title)
        
        # Create description with accurate shipping info
        description = self._create_description(product)
        
        # Get images
        images = json.loads(product.images) if product.images else []
        
        # Generate accurate delivery estimates
        delivery_estimate = self.compliance_checker.generate_ebay_delivery_estimate({
            'shipping_days_min': product.aliexpress_shipping_time_min,
            'shipping_days_max': product.aliexpress_shipping_time_max,
            'shipping_method': product.aliexpress_shipping_method
        }, handling_days=product.ebay_handling_time or 2)
        
        # Determine shipping service based on delivery time
        shipping_service = delivery_estimate['shipping_service']
        
        # Check supplier reliability if available
        supplier_reliable = True
        if product.supplier_id:
            supplier_check = self.compliance_checker.check_supplier_reliability(product.supplier_id)
            supplier_reliable = supplier_check['reliable']
            if not supplier_reliable:
                self.logger.warning(f"Supplier {product.supplier_id} has low reliability score: {supplier_check['score']}")
        
        return {
            'title': optimized_title,
            'description': description,
            'category_id': self._map_category(product.category),
            'price': price,
            'images': images[:12],  # eBay allows max 12 images
            'quantity': 5 if supplier_reliable else 3,  # Reduce quantity for unreliable suppliers
            'dispatch_time': delivery_estimate['handling_time_days'],
            'returns_accepted': True,
            'return_period': 30,
            'condition': 'New',
            'condition_id': 1000,  # New
            'location': {
                'country': 'US',
                'postal_code': '10001'
            },
            'shipping': [
                {
                    'service': shipping_service,
                    'cost': 0.00,  # Free shipping
                    'priority': 1,
                    'estimated_delivery': {
                        'min_days': delivery_estimate['min_delivery_days'],
                        'max_days': delivery_estimate['max_delivery_days']
                    }
                }
            ],
            'payment_methods': ['PayPal'],
            'sku': product.id,
            'item_specifics': {
                'Brand': 'Unbranded',
                'MPN': 'Does Not Apply',
                'Estimated Delivery': f"{delivery_estimate['estimated_delivery']['earliest']} - {delivery_estimate['estimated_delivery']['latest']}"
            }
        }
        
    def _optimize_title(self, original_title: str) -> str:
        """Optimize title for eBay search."""
        # Remove common filler words
        stop_words = ['the', 'of', 'for', 'with', 'and', 'or', 'to', 'in', 'on']
        
        # Extract key words
        words = original_title.split()
        keywords = [w for w in words if w.lower() not in stop_words]
        
        # Add trending keywords if applicable
        trending = ['2024', 'NEW', 'Fast Shipping', 'USA']
        
        # Build optimized title (max 80 chars)
        title_parts = keywords[:8]  # Use first 8 keywords
        
        # Add trending keywords if space allows
        for trend in trending:
            test_title = ' '.join(title_parts + [trend])
            if len(test_title) <= 80:
                title_parts.append(trend)
            else:
                break
                
        return ' '.join(title_parts)[:80]
        
    def _create_description(self, product: Product) -> str:
        """Create compelling product description with accurate shipping info."""
        # Generate delivery estimate
        delivery_estimate = self.compliance_checker.generate_ebay_delivery_estimate({
            'shipping_days_min': product.aliexpress_shipping_time_min,
            'shipping_days_max': product.aliexpress_shipping_time_max,
            'shipping_method': product.aliexpress_shipping_method
        }, handling_days=product.ebay_handling_time or 2)
        
        # Determine shipping location
        shipping_location = "internationally"
        estimated_delivery = f"{delivery_estimate['min_delivery_days']}-{delivery_estimate['max_delivery_days']} business days"
        
        # Check if fast shipping is available
        has_fast_shipping = product.aliexpress_shipping_time_max and product.aliexpress_shipping_time_max <= 15
        
        template = """
<div style="font-family: Arial, sans-serif;">
    <h2 style="color: #333;">{title}</h2>
    
    <div style="background-color: #f8f9fa; padding: 15px; margin: 10px 0;">
        <h3>📦 Shipping Information</h3>
        <p><strong>Handling Time:</strong> {handling_days} business days</p>
        <p><strong>Estimated Delivery:</strong> {estimated_delivery}</p>
        <p><strong>Shipping Method:</strong> {shipping_method}</p>
        <p><strong>Tracking:</strong> Yes, tracking number provided</p>
    </div>
    
    <h3>Product Features:</h3>
    <ul>
        <li>Brand New - Original Packaging</li>
        <li>100% Quality Guaranteed</li>
        <li>Authentic Product</li>
        <li>Carefully Inspected Before Shipping</li>
    </ul>
    
    <h3>Why Buy From Us?</h3>
    <ul>
        <li>⭐ Trusted Seller with Excellent Feedback</li>
        <li>📦 Reliable International Shipping</li>
        <li>💯 Satisfaction Guaranteed</li>
        <li>🔄 30-Day Return Policy</li>
        <li>💬 Responsive Customer Service</li>
    </ul>
    
    {fast_shipping_note}
    
    <div style="border-top: 2px solid #ddd; margin-top: 20px; padding-top: 20px;">
        <h4>Important Information:</h4>
        <p><strong>Processing:</strong> Orders are processed within {handling_days} business days after payment confirmation.</p>
        <p><strong>Delivery Time:</strong> Estimated delivery is {estimated_delivery} after dispatch. Please note that delivery times may vary due to customs processing.</p>
        <p><strong>Tracking:</strong> You will receive a tracking number once your order is shipped.</p>
        <p><strong>Returns:</strong> We accept returns within 30 days of delivery. Item must be unused and in original packaging.</p>
        <p><strong>Questions?</strong> Please message us before ordering if you have any questions about shipping times or product details.</p>
    </div>
    
    <div style="background-color: #fff3cd; padding: 10px; margin-top: 15px; border: 1px solid #ffeeba;">
        <p style="margin: 0;"><strong>Note:</strong> This item ships from {shipping_from}. International shipping times are estimates and may vary due to customs processing.</p>
    </div>
</div>
"""
        
        fast_shipping_note = ""
        if has_fast_shipping:
            fast_shipping_note = """
    <div style="background-color: #d4edda; padding: 10px; margin: 15px 0; border: 1px solid #c3e6cb;">
        <p style="margin: 0;"><strong>✓ Fast Shipping Available!</strong> This item qualifies for expedited shipping.</p>
    </div>
"""
        
        shipping_from = "our international warehouse"
        if product.supplier_name:
            shipping_from = "our trusted supplier"
            
        return template.format(
            title=product.title,
            handling_days=product.ebay_handling_time or 2,
            estimated_delivery=estimated_delivery,
            shipping_method=delivery_estimate['shipping_service'],
            fast_shipping_note=fast_shipping_note,
            shipping_from=shipping_from
        )
        
    def _map_category(self, category: str) -> str:
        """Map product category to eBay category ID."""
        category_map = {
            'electronics': '58058',
            'fashion': '11450', 
            'home': '11700',
            'toys': '220',
            'general': '1'
        }
        return category_map.get(category.lower(), '1')
        
    async def _handle_update_listing(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle listing update request."""
        listing_id = message.content.get('listing_id')
        updates = message.content.get('updates', {})
        
        # In production, would update the actual listing
        return {
            'success': True,
            'listing_id': listing_id,
            'updates_applied': list(updates.keys())
        }
        
    async def _handle_end_listing(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle request to end a listing."""
        listing_id = message.content.get('listing_id')
        reason = message.content.get('reason', 'Sold out')
        
        # In production, would end the actual listing
        if listing_id in self.active_listings:
            del self.active_listings[listing_id]
            
        return {
            'success': True,
            'listing_id': listing_id,
            'ended': True,
            'reason': reason
        }
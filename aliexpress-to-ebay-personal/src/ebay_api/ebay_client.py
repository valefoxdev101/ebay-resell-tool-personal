"""
Simplified eBay API client for personal use
Direct integration with eBay Trading API
"""

import logging
from typing import Dict, List, Optional
from ebaysdk.trading import Connection as Trading
from ebaysdk.finding import Connection as Finding
from ebaysdk.exception import ConnectionError
import json
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class PersonalEbayClient:
    """Simplified eBay client for personal dropshipping"""
    
    def __init__(self, app_id: str, cert_id: str, dev_id: str, token: str, 
                 site_id: str = "0", sandbox: bool = False):
        """
        Initialize eBay client with personal credentials
        
        Args:
            app_id: eBay App ID
            cert_id: eBay Cert ID
            dev_id: eBay Dev ID
            token: eBay User Token
            site_id: eBay site ID (0 = US, 101 = Italy, 3 = UK)
            sandbox: Use sandbox environment
        """
        self.config = {
            'appid': app_id,
            'certid': cert_id,
            'devid': dev_id,
            'token': token,
            'siteid': site_id,
            'domain': 'api.sandbox.ebay.com' if sandbox else 'api.ebay.com'
        }
        
        self.trading_api = Trading(**self.config)
        
        # For searching (Finding API uses different config)
        self.finding_config = {
            'appid': app_id,
            'siteid': site_id,
            'domain': 'svcs.sandbox.ebay.com' if sandbox else 'svcs.ebay.com'
        }
        self.finding_api = Finding(**self.finding_config)
        
    def verify_token(self) -> bool:
        """Verify that the eBay token is valid"""
        try:
            response = self.trading_api.execute('GetUser', {})
            user = response.dict()
            logger.info(f"Token valid for user: {user.get('User', {}).get('UserID')}")
            return True
        except ConnectionError as e:
            logger.error(f"Token verification failed: {e}")
            return False
    
    def create_listing(self, product_data: Dict) -> Optional[str]:
        """
        Create a new eBay listing from product data
        
        Args:
            product_data: Product information from AliExpress
            
        Returns:
            Item ID if successful, None otherwise
        """
        try:
            # Build the item dict for eBay
            item = self._build_ebay_item(product_data)
            
            # Add the item
            response = self.trading_api.execute('AddItem', item)
            result = response.dict()
            
            if result.get('Ack') in ['Success', 'Warning']:
                item_id = result.get('ItemID')
                logger.info(f"Successfully created listing: {item_id}")
                
                # Handle warnings
                if result.get('Ack') == 'Warning':
                    warnings = result.get('Errors', [])
                    if not isinstance(warnings, list):
                        warnings = [warnings]
                    for warning in warnings:
                        logger.warning(f"eBay Warning: {warning.get('LongMessage')}")
                
                return item_id
            else:
                errors = result.get('Errors', [])
                if not isinstance(errors, list):
                    errors = [errors]
                for error in errors:
                    logger.error(f"eBay Error: {error.get('LongMessage')}")
                return None
                
        except ConnectionError as e:
            logger.error(f"Failed to create listing: {e}")
            return None
    
    def _build_ebay_item(self, product_data: Dict) -> Dict:
        """Build eBay item structure from product data"""
        
        # Calculate eBay price with profit margin
        aliexpress_price = product_data.get('price', {}).get('current', 0)
        ebay_price = round(aliexpress_price * 2.0, 2)  # 100% markup by default
        
        # Prepare item
        item = {
            'Item': {
                'Title': self._prepare_title(product_data.get('title', '')),
                'Description': self._prepare_description(product_data),
                'PrimaryCategory': {'CategoryID': '293'},  # Default to test category
                'StartPrice': str(ebay_price),
                'CategoryMappingAllowed': 'true',
                'Country': 'US',
                'Currency': 'USD',
                'DispatchTimeMax': '3',  # Days to ship
                'ListingDuration': 'GTC',  # Good Till Cancelled
                'ListingType': 'FixedPriceItem',
                'PaymentMethods': ['PayPal'],
                'PayPalEmailAddress': 'your-paypal@email.com',  # Update this
                'PictureDetails': {
                    'PictureURL': product_data.get('images', [])[:12]  # Max 12 images
                },
                'PostalCode': '10001',  # Update with your postal code
                'Quantity': '10',  # Default quantity
                'ReturnPolicy': {
                    'ReturnsAcceptedOption': 'ReturnsAccepted',
                    'RefundOption': 'MoneyBack',
                    'ReturnsWithinOption': 'Days_30',
                    'ShippingCostPaidByOption': 'Buyer'
                },
                'ShippingDetails': self._build_shipping_details(product_data),
                'Site': 'US',  # eBay site
                'SKU': f"ALI-{product_data.get('product_id', 'UNKNOWN')}",
                'ConditionID': '1000',  # New
            }
        }
        
        # Add item specifics if available
        if product_data.get('specifics'):
            item['Item']['ItemSpecifics'] = self._build_item_specifics(product_data['specifics'])
        
        # Add variations if available
        if product_data.get('variations'):
            item['Item']['Variations'] = self._build_variations(
                product_data['variations'], 
                aliexpress_price
            )
            # Remove Quantity and StartPrice from main item when using variations
            item['Item'].pop('Quantity', None)
            item['Item'].pop('StartPrice', None)
        
        return item
    
    def _prepare_title(self, title: str) -> str:
        """Prepare title for eBay (max 80 chars)"""
        # Remove common AliExpress spam words
        spam_words = ['hot sale', 'free shipping', 'new arrival', 'promotion', 
                      'wholesale', 'dropshipping', 'aliexpress']
        
        title_lower = title.lower()
        for word in spam_words:
            title_lower = title_lower.replace(word, '')
        
        # Clean up and truncate
        title = ' '.join(title_lower.split())
        if len(title) > 80:
            title = title[:77] + '...'
            
        return title.title()
    
    def _prepare_description(self, product_data: Dict) -> str:
        """Create eBay listing description"""
        description = f"""
        <div style="font-family: Arial, sans-serif;">
            <h2>{product_data.get('title', 'Product')}</h2>
            
            <div style="margin: 20px 0;">
                {product_data.get('description', 'High quality product shipped directly from our warehouse.')}
            </div>
            
            <h3>Product Features:</h3>
            <ul>
        """
        
        # Add specifications as features
        for key, value in product_data.get('specifics', {}).items():
            description += f"<li><strong>{key}:</strong> {value}</li>"
        
        description += """
            </ul>
            
            <h3>Shipping Information:</h3>
            <p>Item will be shipped within 1-3 business days after payment.</p>
            <p>Estimated delivery time: 15-30 business days depending on location.</p>
            
            <h3>Return Policy:</h3>
            <p>We accept returns within 30 days of delivery. Buyer pays return shipping.</p>
            
            <hr>
            <p style="font-size: 12px; color: #666;">
                Please note: Colors may vary slightly due to monitor settings. 
                Actual product may differ slightly from images shown.
            </p>
        </div>
        """
        
        return description
    
    def _build_shipping_details(self, product_data: Dict) -> Dict:
        """Build shipping details for eBay"""
        shipping_info = product_data.get('shipping', {})
        
        return {
            'ShippingType': 'Flat',
            'ShippingServiceOptions': {
                'ShippingServicePriority': '1',
                'ShippingService': 'USPSFirstClass',
                'ShippingServiceCost': '0.00' if shipping_info.get('free_shipping') else '4.99',
                'ShippingServiceAdditionalCost': '0.00'
            },
            'InternationalShippingServiceOption': {
                'ShippingServicePriority': '1',
                'ShippingService': 'USPSFirstClassMailInternational',
                'ShippingServiceCost': '9.99',
                'ShippingServiceAdditionalCost': '4.99',
                'ShipToLocation': 'Worldwide'
            }
        }
    
    def _build_item_specifics(self, specifics: Dict) -> Dict:
        """Build item specifics for eBay"""
        name_value_list = []
        
        for name, value in specifics.items():
            if value and str(value).strip():  # Only add non-empty values
                name_value_list.append({
                    'Name': str(name)[:65],  # eBay limit
                    'Value': str(value)[:65]  # eBay limit
                })
        
        return {'NameValueList': name_value_list}
    
    def _build_variations(self, variations: List[Dict], base_price: float) -> Dict:
        """Build variations structure for eBay"""
        variation_specifics_set = []
        variation_list = []
        
        # Build the variation specifics set (e.g., Color, Size options)
        for var in variations:
            name_value_list = []
            for option in var['options']:
                name_value_list.append({
                    'Value': option['name']
                })
            
            variation_specifics_set.append({
                'Name': var['name'],
                'NameValueList': name_value_list
            })
        
        # Build individual variations
        # For simplicity, we'll create basic combinations
        # In a real scenario, you'd need to handle complex multi-variation products
        if len(variations) == 1:
            # Single variation type (e.g., just color)
            for option in variations[0]['options']:
                variation_list.append({
                    'Quantity': '5',
                    'StartPrice': str(round(base_price * 2.0, 2)),
                    'VariationSpecifics': {
                        'NameValueList': {
                            'Name': variations[0]['name'],
                            'Value': option['name']
                        }
                    }
                })
        
        return {
            'VariationSpecificsSet': {'NameValueList': variation_specifics_set},
            'Variation': variation_list
        }
    
    def revise_listing(self, item_id: str, updates: Dict) -> bool:
        """
        Revise an existing eBay listing
        
        Args:
            item_id: eBay item ID
            updates: Dictionary of fields to update
            
        Returns:
            True if successful
        """
        try:
            item = {'Item': {'ItemID': item_id}}
            item['Item'].update(updates)
            
            response = self.trading_api.execute('ReviseItem', item)
            result = response.dict()
            
            if result.get('Ack') in ['Success', 'Warning']:
                logger.info(f"Successfully revised listing: {item_id}")
                return True
            else:
                errors = result.get('Errors', [])
                if not isinstance(errors, list):
                    errors = [errors]
                for error in errors:
                    logger.error(f"Revision Error: {error.get('LongMessage')}")
                return False
                
        except ConnectionError as e:
            logger.error(f"Failed to revise listing {item_id}: {e}")
            return False
    
    def end_listing(self, item_id: str, reason: str = "NotAvailable") -> bool:
        """
        End an eBay listing
        
        Args:
            item_id: eBay item ID
            reason: Reason for ending (NotAvailable, LostOrBroken, Incorrect, OtherListingError)
            
        Returns:
            True if successful
        """
        try:
            response = self.trading_api.execute('EndItem', {
                'ItemID': item_id,
                'EndingReason': reason
            })
            
            result = response.dict()
            if result.get('Ack') in ['Success', 'Warning']:
                logger.info(f"Successfully ended listing: {item_id}")
                return True
            else:
                logger.error(f"Failed to end listing: {result}")
                return False
                
        except ConnectionError as e:
            logger.error(f"Failed to end listing {item_id}: {e}")
            return False
    
    def get_my_ebay_selling(self, page: int = 1) -> Dict:
        """Get current active listings"""
        try:
            response = self.trading_api.execute('GetMyeBaySelling', {
                'ActiveList': {
                    'Include': 'true',
                    'Pagination': {
                        'EntriesPerPage': '100',
                        'PageNumber': str(page)
                    }
                }
            })
            
            return response.dict()
            
        except ConnectionError as e:
            logger.error(f"Failed to get active listings: {e}")
            return {}
    
    def get_orders(self, days_back: int = 7) -> List[Dict]:
        """Get recent orders"""
        try:
            create_time_from = (datetime.now() - timedelta(days=days_back)).isoformat()
            
            response = self.trading_api.execute('GetOrders', {
                'CreateTimeFrom': create_time_from,
                'CreateTimeTo': datetime.now().isoformat(),
                'OrderStatus': 'All',
                'OrderRole': 'Seller',
                'Pagination': {
                    'EntriesPerPage': '100',
                    'PageNumber': '1'
                }
            })
            
            result = response.dict()
            orders = result.get('OrderArray', {}).get('Order', [])
            
            # Ensure orders is a list
            if not isinstance(orders, list):
                orders = [orders] if orders else []
                
            return orders
            
        except ConnectionError as e:
            logger.error(f"Failed to get orders: {e}")
            return []
    
    def search_completed_items(self, keywords: str, max_results: int = 10) -> List[Dict]:
        """Search completed/sold items for market research"""
        try:
            response = self.finding_api.execute('findCompletedItems', {
                'keywords': keywords,
                'itemFilter': [
                    {'name': 'SoldItemsOnly', 'value': 'true'},
                    {'name': 'EndTimeTo', 'value': datetime.now().isoformat()}
                ],
                'paginationInput': {
                    'entriesPerPage': str(max_results)
                },
                'sortOrder': 'EndTimeSoonest'
            })
            
            result = response.dict()
            items = result.get('searchResult', {}).get('item', [])
            
            # Ensure items is a list
            if not isinstance(items, list):
                items = [items] if items else []
                
            return items
            
        except ConnectionError as e:
            logger.error(f"Failed to search completed items: {e}")
            return []
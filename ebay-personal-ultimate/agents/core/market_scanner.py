import sys
sys.path.append('..')

from base_agent import BaseAgent, MessagePriority
from typing import Dict, Any, List, Optional
import asyncio
import aiohttp
from datetime import datetime, timedelta
import json
from dataclasses import dataclass


@dataclass
class ScanCriteria:
    categories: List[str]
    price_range: tuple
    min_price_deviation: float
    seller_feedback_max: int
    keywords: List[str]
    exclude_keywords: List[str]


class MarketScanner(BaseAgent):
    def __init__(self):
        super().__init__("scanner", "Market Scanner")
        self.scan_criteria = self._load_scan_criteria()
        self.scan_interval = 300  # 5 minutes
        self.last_scan_time = {}
        self.found_items = set()
        self.ebay_session = None
    
    def _load_scan_criteria(self) -> List[ScanCriteria]:
        try:
            with open('../config/scan_criteria.json', 'r') as f:
                data = json.load(f)
                return [ScanCriteria(**criteria) for criteria in data['criteria']]
        except:
            return [
                ScanCriteria(
                    categories=["Electronics", "Collectibles"],
                    price_range=(10, 500),
                    min_price_deviation=0.3,
                    seller_feedback_max=100,
                    keywords=[],
                    exclude_keywords=["broken", "parts", "repair"]
                )
            ]
    
    def _register_handlers(self):
        self.register_handler("start_scanning", self.handle_start_scanning)
        self.register_handler("stop_scanning", self.handle_stop_scanning)
        self.register_handler("update_criteria", self.handle_update_criteria)
    
    async def process_message(self, message):
        await self.handle_message(message)
    
    async def handle_start_scanning(self, message):
        self.logger.info("Starting market scanning")
        asyncio.create_task(self.continuous_scan())
    
    async def handle_stop_scanning(self, message):
        self.logger.info("Stopping market scanning")
        self.running = False
    
    async def handle_update_criteria(self, message):
        new_criteria = message.content.get('criteria')
        if new_criteria:
            self.scan_criteria = [ScanCriteria(**c) for c in new_criteria]
            self.logger.info("Updated scan criteria")
    
    async def continuous_scan(self):
        while self.running:
            try:
                await self.perform_scan()
                await asyncio.sleep(self.scan_interval)
            except Exception as e:
                self.logger.error(f"Scan error: {e}")
                await asyncio.sleep(60)
    
    async def perform_scan(self):
        tasks = []
        for criteria in self.scan_criteria:
            for category in criteria.categories:
                tasks.append(self.scan_category(category, criteria))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        opportunities = []
        for result in results:
            if isinstance(result, list):
                opportunities.extend(result)
        
        for opportunity in opportunities:
            if opportunity['item_id'] not in self.found_items:
                self.found_items.add(opportunity['item_id'])
                await self.send_opportunity(opportunity)
    
    async def scan_category(self, category: str, criteria: ScanCriteria) -> List[Dict]:
        try:
            listings = await self.fetch_ebay_listings(category, criteria)
            opportunities = []
            
            for listing in listings:
                if self.is_opportunity(listing, criteria):
                    opportunity = self.create_opportunity(listing, category)
                    opportunities.append(opportunity)
            
            return opportunities
        except Exception as e:
            self.logger.error(f"Error scanning {category}: {e}")
            return []
    
    async def fetch_ebay_listings(self, category: str, criteria: ScanCriteria) -> List[Dict]:
        # This would use actual eBay API
        # For now, return mock data
        return [
            {
                "itemId": "123456",
                "title": "iPhone 12 Pro Max 256GB",
                "price": {"value": 350.00},
                "marketPrice": {"value": 600.00},
                "condition": "Used",
                "seller": {"feedbackScore": 50},
                "listingType": "BuyItNow",
                "timeLeft": "P2DT3H",
                "shippingCost": {"value": 15.00}
            }
        ]
    
    def is_opportunity(self, listing: Dict, criteria: ScanCriteria) -> bool:
        price = listing['price']['value']
        market_price = listing.get('marketPrice', {}).get('value', price * 1.5)
        
        if not (criteria.price_range[0] <= price <= criteria.price_range[1]):
            return False
        
        price_deviation = (market_price - price) / market_price
        if price_deviation < criteria.min_price_deviation:
            return False
        
        seller_feedback = listing.get('seller', {}).get('feedbackScore', 0)
        if seller_feedback > criteria.seller_feedback_max:
            return False
        
        title = listing['title'].lower()
        for keyword in criteria.exclude_keywords:
            if keyword.lower() in title:
                return False
        
        return True
    
    def create_opportunity(self, listing: Dict, category: str) -> Dict:
        return {
            "item_id": listing['itemId'],
            "title": listing['title'],
            "price": listing['price']['value'],
            "market_price": listing.get('marketPrice', {}).get('value'),
            "category": category,
            "condition": listing.get('condition', 'Unknown'),
            "seller_feedback": listing.get('seller', {}).get('feedbackScore', 0),
            "purchase_type": listing['listingType'],
            "time_left": listing.get('timeLeft'),
            "shipping_cost": listing.get('shippingCost', {}).get('value', 0),
            "found_at": datetime.utcnow().isoformat(),
            "price_deviation": (listing.get('marketPrice', {}).get('value', 0) - listing['price']['value']) / listing.get('marketPrice', {}).get('value', 1)
        }
    
    async def send_opportunity(self, opportunity: Dict):
        await self.send_message(
            recipient="director",
            message_type="opportunity_found",
            content=opportunity,
            priority=MessagePriority.HIGH
        )
        
        self.logger.info(f"Found opportunity: {opportunity['title']} - ${opportunity['price']}")
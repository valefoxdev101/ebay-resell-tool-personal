"""Enhanced opportunity scanner for cross-platform arbitrage."""
import asyncio
from typing import Dict, Any, List, Optional, Set
from datetime import datetime, timedelta
from dataclasses import dataclass
from decimal import Decimal
from loguru import logger

from .base_agent import BaseAgent, AgentMessage, MessagePriority
from ..api.ebay_api import EbayAPI
from ..scraping.aliexpress import AliExpressScraper
from ..api.aliexpress_api import AliExpressAPI
from ..api.aliexpress_mock import AliExpressMock
from ..analysis.market_analyzer import MarketAnalyzer
from ..models import Product, Supplier, get_database
from ..utils import CredentialManager
from ..compliance.shipping_compliance import ShippingComplianceChecker


@dataclass
class OpportunityConfig:
    """Configuration for opportunity scanning."""
    min_profit_margin: float
    max_investment_per_item: float
    min_monthly_sales: int
    max_competition_level: str
    preferred_categories: List[str]
    excluded_keywords: List[str]
    parallel_searches: int = 3


@dataclass
class CrossPlatformOpportunity:
    """Represents an arbitrage opportunity between AliExpress and eBay."""
    aliexpress_id: str
    aliexpress_url: str
    aliexpress_price: float
    aliexpress_shipping: float
    ebay_market_price: float
    profit_potential: float
    roi_percentage: float
    competition_level: str
    monthly_sales_estimate: int
    confidence_score: float
    risk_score: float
    title: str
    category: str
    recommendation: str
    analysis_timestamp: datetime


class OpportunityScannerAgent(BaseAgent):
    """Scans for profitable dropshipping opportunities across platforms."""
    
    def __init__(self):
        super().__init__("opportunity_scanner", "Cross-Platform Opportunity Scanner")
        self.config = None
        self.ebay_api = None
        self.analyzer = None
        self.compliance_checker = None
        self.active_scans = set()
        self.opportunity_cache = []
        self.db_session = None
        
    def _register_handlers(self):
        """Register message handlers."""
        self.register_handler("scan_opportunities", self._handle_scan_request)
        self.register_handler("get_opportunities", self._handle_get_opportunities)
        self.register_handler("update_config", self._handle_update_config)
        
    async def initialize(self):
        """Initialize the scanner with configuration."""
        cm = CredentialManager()
        credentials = cm.load_credentials()
        
        # Initialize components
        self.ebay_api = EbayAPI(credentials['ebay'])
        self.analyzer = MarketAnalyzer(
            min_profit_margin=credentials['settings']['min_profit_margin']
        )
        self.compliance_checker = ShippingComplianceChecker()
        
        # Initialize database
        _, Session = get_database()
        self.db_session = Session()
        
        # Load configuration
        import os
        per_item_limit = float(os.getenv('PER_ITEM_LIMIT', '10'))
        
        self.config = OpportunityConfig(
            min_profit_margin=credentials['settings']['min_profit_margin'],
            max_investment_per_item=per_item_limit,  # Use PER_ITEM_LIMIT from .env
            min_monthly_sales=10,
            max_competition_level='medium',
            preferred_categories=credentials['settings']['preferred_categories'],
            excluded_keywords=['broken', 'parts', 'repair', 'defective', 'for parts'],
            parallel_searches=3
        )
        
        self.logger.info(f"Scanner initialized with min profit margin: {self.config.min_profit_margin}%")
        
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
        else:
            self.logger.warning(f"No handler for message type: {message.message_type}")
            
    async def _handle_scan_request(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle request to scan for opportunities."""
        keywords = message.content.get('keywords', [])
        categories = message.content.get('categories', self.config.preferred_categories)
        
        scan_id = f"scan_{datetime.utcnow().timestamp()}"
        self.active_scans.add(scan_id)
        
        try:
            opportunities = await self.scan_opportunities(keywords, categories)
            
            # Store top opportunities
            self.opportunity_cache.extend(opportunities[:20])
            self.opportunity_cache = self.opportunity_cache[-100:]  # Keep last 100
            
            # Alert other agents about top opportunities
            if opportunities:
                await self._send_opportunity_alerts(opportunities[:5])
                
            return {
                'scan_id': scan_id,
                'status': 'completed',
                'opportunities_found': len(opportunities),
                'top_opportunities': [self._format_opportunity(opp) for opp in opportunities[:10]]
            }
            
        except Exception as e:
            self.logger.error(f"Error in scan: {e}")
            return {
                'scan_id': scan_id,
                'status': 'error',
                'error': str(e)
            }
        finally:
            self.active_scans.remove(scan_id)
            
    async def scan_opportunities(self, keywords: List[str], categories: List[str]) -> List[CrossPlatformOpportunity]:
        """Scan for cross-platform arbitrage opportunities."""
        all_opportunities = []
        
        # Build search queries
        search_queries = self._build_search_queries(keywords, categories)
        
        # LIMIT TO JUST 1 SEARCH to avoid detection
        if len(search_queries) > 1:
            self.logger.info(f"Limiting to 1 search instead of {len(search_queries)} to avoid detection")
            search_queries = search_queries[:1]
        
        # Execute searches sequentially to avoid Chrome conflicts
        for i, query in enumerate(search_queries):
            try:
                results = await self._analyze_search_query(query)
                if isinstance(results, list):
                    all_opportunities.extend(results)
                    
                # Longer delay between searches
                if i < len(search_queries) - 1:
                    await asyncio.sleep(10)  # 10 seconds between searches
            except Exception as e:
                self.logger.error(f"Error analyzing query {query['keyword']}: {e}")
                
        # Deduplicate and rank opportunities
        unique_opportunities = self._deduplicate_opportunities(all_opportunities)
        ranked_opportunities = self._rank_opportunities(unique_opportunities)
        
        # Filter by investment limit
        filtered_opportunities = self._apply_investment_filter(ranked_opportunities)
        
        return filtered_opportunities
        
    def _build_search_queries(self, keywords: List[str], categories: List[str]) -> List[Dict[str, Any]]:
        """Build optimized search queries."""
        queries = []
        
        # Category-specific trending searches
        trending_searches = {
            'electronics': [
                'wireless earbuds', 'phone case', 'usb gadget', 'led lights',
                'phone holder', 'bluetooth speaker', 'smart watch', 'cable organizer'
            ],
            'fashion': [
                'jewelry', 'watch', 'sunglasses', 'wallet', 'belt',
                'scarf', 'hat', 'bag', 'bracelet'
            ],
            'home': [
                'kitchen gadget', 'organizer', 'led lamp', 'wall decor',
                'storage box', 'bathroom accessories', 'garden tool'
            ],
            'toys': [
                'fidget toy', 'puzzle', 'educational toy', 'action figure',
                'building blocks', 'rc toy', 'board game'
            ]
        }
        
        # Add user-provided keywords
        for keyword in keywords:
            queries.append({
                'keyword': keyword,
                'category': None,
                'filters': self._get_search_filters()
            })
            
        # Add trending searches for selected categories
        for category in categories:
            if category in trending_searches:
                for search in trending_searches[category][:5]:
                    queries.append({
                        'keyword': search,
                        'category': category,
                        'filters': self._get_search_filters()
                    })
                    
        return queries
        
    def _get_search_filters(self) -> Dict[str, Any]:
        """Get standard search filters."""
        return {
            'max_price': self.config.max_investment_per_item,
            'min_orders': self.config.min_monthly_sales,
            'sort': 'orders_desc'
        }
        
    async def _analyze_search_query(self, query: Dict[str, Any]) -> List[CrossPlatformOpportunity]:
        """Analyze products from a search query."""
        opportunities = []
        
        self.logger.info(f"Analyzing search query: {query['keyword']}")
        
        try:
            creds = CredentialManager().get_credential('aliexpress')
            # Check if we have API credentials
            if 'api_key' in creds and 'api_secret' in creds:
                self.logger.info("Using AliExpress API for search")
                api = AliExpressAPI(
                    app_key=creds['api_key'],
                    app_secret=creds['api_secret'],
                    tracking_id=creds.get('tracking_id', 'dropship')
                )
                
                # Search using API
                result = await asyncio.to_thread(
                    api.search_products,
                    query['keyword'],
                    max_price=query['filters']['max_price'],
                    min_orders=query['filters']['min_orders']
                )
                products = result.get('products', [])
                self.logger.info(f"Found {len(products)} products from AliExpress API")
            else:
                self.logger.warning("No API credentials found, falling back to scraping")
                # Fallback to scraping
                def search_with_scraper():
                    with AliExpressScraper(creds, headless=True) as scraper:
                        return scraper.search_products(
                            query['keyword'],
                            max_price=query['filters']['max_price'],
                            min_orders=query['filters']['min_orders']
                        )
                
                products = await asyncio.to_thread(search_with_scraper)
                self.logger.info(f"Found {len(products)} products from AliExpress scraper")
                
        except Exception as e:
            self.logger.error(f"Error searching products: {e}")
            # Use mock data for testing
            self.logger.info("Using mock data for testing")
            products = AliExpressMock.get_mock_products(
                query['keyword'], 
                max_price=query['filters']['max_price']
            )
            
        # Analyze each product
        for product in products[:10]:  # Limit per search
            opportunity = await self._analyze_product(product, query['category'])
            if opportunity and self._meets_criteria(opportunity):
                opportunities.append(opportunity)
                
            # Rate limiting
            await asyncio.sleep(0.5)
                
        return opportunities
        
    async def _analyze_product(self, ali_product: Dict[str, Any], category: Optional[str]) -> Optional[CrossPlatformOpportunity]:
        """Analyze a single product for arbitrage potential."""
        try:
            # Search for competition on eBay
            async with self.ebay_api:
                ebay_results = await self.ebay_api.search_products(
                    ali_product['title'][:50],
                    category_id=self._map_category(category),
                    entries_per_page=20
                )
                
            if not ebay_results.get('itemSummaries'):
                return None
                
            # Analyze competition
            competition = self.analyzer.analyze_competition(
                ali_product['title'],
                ebay_results['itemSummaries']
            )
            
            # Calculate profit potential
            ali_cost = ali_product.get('price', 0) + ali_product.get('shipping', 0)
            optimal_price = self.analyzer.calculate_optimal_price(ali_cost, competition)
            
            profit_calc = self.analyzer.calculate_profit(
                ali_product.get('price', 0),
                ali_product.get('shipping', 0),
                optimal_price
            )
            
            if profit_calc['profit_margin'] < self.config.min_profit_margin:
                return None
                
            # Check shipping compliance
            compliance_check = self.compliance_checker.check_product_compliance(
                ali_product, 
                target_country='US',
                platform='ebay'
            )
            
            # Skip non-compliant products
            if not compliance_check['compliant']:
                self.logger.warning(
                    f"Product {ali_product.get('id')} failed compliance: "
                    f"{', '.join(compliance_check['errors'])}"
                )
                return None
                
            # Adjust confidence and risk scores based on compliance
            confidence_score = 0.7
            risk_score = 0.3
            
            if compliance_check['score'] < 80:
                confidence_score -= 0.2
                risk_score += 0.2
                
            if ali_product.get('shipping_days_max', 30) > 20:
                risk_score += 0.1
                
            # Track supplier if available
            if ali_product.get('store_id'):
                await self._track_supplier(ali_product)
                
            # Create opportunity with enhanced data
            opportunity = CrossPlatformOpportunity(
                aliexpress_id=ali_product.get('id', ''),
                aliexpress_url=ali_product.get('url', ''),
                aliexpress_price=ali_product.get('price', 0),
                aliexpress_shipping=ali_product.get('shipping', 0),
                ebay_market_price=optimal_price,
                profit_potential=profit_calc['net_profit'],
                roi_percentage=profit_calc['roi'],
                competition_level=competition['competition_level'],
                monthly_sales_estimate=ali_product.get('orders', 0),
                confidence_score=confidence_score,
                risk_score=risk_score,
                title=ali_product.get('title', ''),
                category=category or 'general',
                recommendation=self._generate_recommendation(
                    profit_calc, compliance_check, competition
                ),
                analysis_timestamp=datetime.utcnow()
            )
            
            # Store additional data for later use
            opportunity.shipping_data = {
                'min_days': ali_product.get('shipping_days_min'),
                'max_days': ali_product.get('shipping_days_max'),
                'methods': ali_product.get('shipping_methods', []),
                'compliance_score': compliance_check['score'],
                'warnings': compliance_check['warnings']
            }
            
            return opportunity
            
        except Exception as e:
            self.logger.error(f"Error analyzing product: {e}")
            return None
            
    def _meets_criteria(self, opportunity: CrossPlatformOpportunity) -> bool:
        """Check if opportunity meets all criteria."""
        # Check excluded keywords
        title_lower = opportunity.title.lower()
        for keyword in self.config.excluded_keywords:
            if keyword in title_lower:
                return False
                
        # Check competition level
        if opportunity.competition_level == 'high' and self.config.max_competition_level != 'high':
            return False
            
        # Check monthly sales
        if opportunity.monthly_sales_estimate < self.config.min_monthly_sales:
            return False
            
        # Check profit margin
        if opportunity.roi_percentage < self.config.min_profit_margin:
            return False
            
        return True
        
    def _deduplicate_opportunities(self, opportunities: List[CrossPlatformOpportunity]) -> List[CrossPlatformOpportunity]:
        """Remove duplicate opportunities."""
        seen = set()
        unique = []
        
        for opp in opportunities:
            key = opp.aliexpress_id
            if key not in seen:
                seen.add(key)
                unique.append(opp)
                
        return unique
        
    def _rank_opportunities(self, opportunities: List[CrossPlatformOpportunity]) -> List[CrossPlatformOpportunity]:
        """Rank opportunities by composite score."""
        for opp in opportunities:
            # Calculate composite score
            roi_weight = 0.4
            sales_weight = 0.3
            competition_weight = 0.2
            confidence_weight = 0.1
            
            competition_score = {'low': 100, 'medium': 70, 'high': 40}.get(opp.competition_level, 50)
            sales_score = min(100, opp.monthly_sales_estimate / 10)  # Max score at 1000 sales
            
            opp.composite_score = (
                opp.roi_percentage * roi_weight +
                sales_score * sales_weight +
                competition_score * competition_weight +
                opp.confidence_score * 100 * confidence_weight
            )
            
        return sorted(opportunities, key=lambda x: x.composite_score, reverse=True)
        
    def _apply_investment_filter(self, opportunities: List[CrossPlatformOpportunity]) -> List[CrossPlatformOpportunity]:
        """Filter by available investment budget."""
        filtered = []
        total_investment = 0
        
        for opp in opportunities:
            item_cost = opp.aliexpress_price + opp.aliexpress_shipping
            
            if item_cost <= self.config.max_investment_per_item:
                filtered.append(opp)
                total_investment += item_cost
                
                # Stop if we've allocated enough
                if len(filtered) >= 20:
                    break
                    
        return filtered
        
    async def _track_supplier(self, product: Dict[str, Any]):
        """Track or update supplier information."""
        try:
            store_id = product.get('store_id')
            if not store_id:
                return
                
            # Check if supplier exists
            supplier = self.db_session.query(Supplier).filter_by(id=store_id).first()
            
            if not supplier:
                # Create new supplier record
                supplier = Supplier(
                    id=store_id,
                    name=product.get('store', 'Unknown'),
                    store_url=product.get('store_url'),
                    rating=product.get('seller_rating', 0.0),
                    total_orders=1,
                    successful_orders=0,
                    average_shipping_days=product.get('shipping_days_max', 30),
                    min_shipping_days=product.get('shipping_days_min'),
                    max_shipping_days=product.get('shipping_days_max'),
                    shipping_from_country=product.get('ships_from', 'China'),
                    reliability_score=70.0  # Default score
                )
                self.db_session.add(supplier)
            else:
                # Update existing supplier
                supplier.total_orders += 1
                if product.get('shipping_days_max'):
                    # Update average shipping days
                    total_days = supplier.average_shipping_days * (supplier.total_orders - 1)
                    supplier.average_shipping_days = (total_days + product['shipping_days_max']) / supplier.total_orders
                    
            self.db_session.commit()
            
        except Exception as e:
            self.logger.error(f"Error tracking supplier: {e}")
            self.db_session.rollback()
            
    def _generate_recommendation(self, profit_calc: Dict[str, Any],
                                compliance_check: Dict[str, Any],
                                competition: Dict[str, Any]) -> str:
        """Generate recommendation based on multiple factors."""
        score = 0
        factors = []
        
        # Profit factor
        if profit_calc['roi'] > 50:
            score += 40
            factors.append("high ROI")
        elif profit_calc['roi'] > 30:
            score += 20
            factors.append("good ROI")
        else:
            score += 10
            factors.append("acceptable ROI")
            
        # Compliance factor
        if compliance_check['score'] >= 90:
            score += 30
            factors.append("excellent compliance")
        elif compliance_check['score'] >= 70:
            score += 20
            factors.append("good compliance")
        else:
            score += 10
            factors.append("compliance concerns")
            
        # Competition factor
        if competition['competition_level'] == 'low':
            score += 30
            factors.append("low competition")
        elif competition['competition_level'] == 'medium':
            score += 20
            factors.append("moderate competition")
        else:
            score += 10
            factors.append("high competition")
            
        # Generate recommendation
        if score >= 80:
            return f"strong buy - {', '.join(factors)}"
        elif score >= 60:
            return f"buy - {', '.join(factors)}"
        elif score >= 40:
            return f"consider - {', '.join(factors)}"
        else:
            return f"risky - {', '.join(factors)}"
            
    def _format_opportunity(self, opp: CrossPlatformOpportunity) -> Dict[str, Any]:
        """Format opportunity for output."""
        return {
            'id': opp.aliexpress_id,
            'title': opp.title[:80] + '...' if len(opp.title) > 80 else opp.title,
            'profit_potential': round(opp.profit_potential, 2),
            'roi': round(opp.roi_percentage, 1),
            'competition': opp.competition_level,
            'monthly_sales': opp.monthly_sales_estimate,
            'risk_score': round(opp.risk_score, 2),
            'recommendation': opp.recommendation,
            'shipping_days': f"{getattr(opp, 'shipping_data', {}).get('min_days', 'N/A')}-{getattr(opp, 'shipping_data', {}).get('max_days', 'N/A')}",
            'compliance_warnings': len(getattr(opp, 'shipping_data', {}).get('warnings', []))
        }
        
    async def _send_opportunity_alerts(self, opportunities: List[CrossPlatformOpportunity]):
        """Send alerts about top opportunities to other agents."""
        for opp in opportunities:
            # High ROI opportunities go to auto purchaser
            if opp.roi_percentage > 50 and opp.risk_score < 0.4:
                await self.send_message(
                    "auto_purchaser",
                    "high_roi_opportunity",
                    {
                        'opportunity': self._format_opportunity(opp),
                        'full_data': {
                            'aliexpress_id': opp.aliexpress_id,
                            'aliexpress_url': opp.aliexpress_url,
                            'price': opp.aliexpress_price,
                            'shipping': opp.aliexpress_shipping,
                            'title': opp.title,
                            'shipping_data': getattr(opp, 'shipping_data', {})
                        }
                    },
                    MessagePriority.HIGH
                )
                
    def _map_category(self, category: Optional[str]) -> Optional[str]:
        """Map category name to eBay category ID."""
        category_map = {
            'electronics': '58058',
            'fashion': '11450',
            'home': '11700',
            'toys': '220'
        }
        return category_map.get(category.lower()) if category else None
        
    async def _handle_get_opportunities(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle request to get cached opportunities."""
        count = message.content.get('count', 10)
        min_roi = message.content.get('min_roi', 0)
        
        # Filter cached opportunities
        filtered = [
            opp for opp in self.opportunity_cache
            if opp.roi_percentage >= min_roi
        ]
        
        # Sort by composite score
        filtered.sort(key=lambda x: getattr(x, 'composite_score', x.roi_percentage), reverse=True)
        
        return {
            'opportunities': [self._format_opportunity(opp) for opp in filtered[:count]],
            'total_cached': len(self.opportunity_cache)
        }
        
    async def _handle_update_config(self, message: AgentMessage) -> Dict[str, Any]:
        """Handle configuration update."""
        updates = message.content.get('updates', {})
        
        for key, value in updates.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
                
        return {
            'updated': list(updates.keys()),
            'current_config': {
                'min_profit_margin': self.config.min_profit_margin,
                'max_investment_per_item': self.config.max_investment_per_item,
                'min_monthly_sales': self.config.min_monthly_sales,
                'max_competition_level': self.config.max_competition_level
            }
        }
        

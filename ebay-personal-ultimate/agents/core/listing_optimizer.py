import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
import logging
import re
from enum import Enum

from base_agent import BaseAgent, AgentMessage, MessagePriority


class ListingStrategy(Enum):
    AUCTION_7DAY = "auction_7day"
    AUCTION_5DAY = "auction_5day" 
    AUCTION_3DAY = "auction_3day"
    BUY_IT_NOW = "buy_it_now"
    BUY_IT_NOW_BEST_OFFER = "buy_it_now_best_offer"


@dataclass
class OptimizedListing:
    sku: str
    title: str
    description: str
    category: str
    listing_strategy: ListingStrategy
    starting_price: float
    buy_it_now_price: Optional[float]
    best_offer_enabled: bool
    keywords: List[str]
    timing_recommendation: datetime
    estimated_conversion_rate: float
    optimization_score: float
    seo_improvements: List[str]


class ListingOptimizerAgent(BaseAgent):
    def __init__(self, agent_id: str = "listing_optimizer_001"):
        super().__init__(agent_id, "Listing Optimizer")
        self.seo_optimizer = SEOOptimizer()
        self.pricing_strategist = PricingStrategist()
        self.timing_analyzer = TimingAnalyzer()
        self.template_manager = TemplateManager()
        
    def _register_handlers(self):
        self.register_handler("optimize_listing", self.handle_listing_optimization)
        self.register_handler("bulk_optimize", self.handle_bulk_optimization)
        self.register_handler("analyze_competitors", self.handle_competitor_analysis)
        self.register_handler("test_variations", self.handle_ab_testing)
        
    async def process_message(self, message: AgentMessage):
        return await self.handle_message(message)
        
    async def handle_listing_optimization(self, message: AgentMessage) -> OptimizedListing:
        listing_data = message.content
        
        # Extract basic info
        sku = listing_data.get("sku")
        item_title = listing_data.get("title")
        category = listing_data.get("category")
        condition = listing_data.get("condition")
        purchase_price = listing_data.get("purchase_price")
        market_data = listing_data.get("market_data", {})
        
        # Optimize title
        optimized_title = await self.seo_optimizer.optimize_title(
            item_title, category, market_data
        )
        
        # Extract keywords
        keywords = await self.seo_optimizer.extract_keywords(
            optimized_title, category
        )
        
        # Generate description
        description = await self._generate_description(
            listing_data, keywords
        )
        
        # Determine listing strategy
        listing_strategy = await self.pricing_strategist.determine_strategy(
            category, condition, market_data
        )
        
        # Calculate pricing
        pricing = await self.pricing_strategist.calculate_optimal_pricing(
            purchase_price, market_data, listing_strategy
        )
        
        # Analyze timing
        optimal_timing = await self.timing_analyzer.get_optimal_listing_time(
            category, listing_strategy
        )
        
        # Calculate conversion rate estimate
        conversion_rate = await self._estimate_conversion_rate(
            category, optimized_title, pricing, listing_strategy
        )
        
        # SEO improvements
        seo_improvements = await self.seo_optimizer.suggest_improvements(
            optimized_title, description, keywords
        )
        
        # Calculate overall optimization score
        optimization_score = self._calculate_optimization_score(
            conversion_rate, len(seo_improvements), pricing
        )
        
        listing = OptimizedListing(
            sku=sku,
            title=optimized_title,
            description=description,
            category=category,
            listing_strategy=listing_strategy,
            starting_price=pricing["starting_price"],
            buy_it_now_price=pricing.get("buy_it_now_price"),
            best_offer_enabled=pricing.get("best_offer_enabled", False),
            keywords=keywords,
            timing_recommendation=optimal_timing,
            estimated_conversion_rate=conversion_rate,
            optimization_score=optimization_score,
            seo_improvements=seo_improvements
        )
        
        # Send optimized listing
        await self.send_message(
            recipient=message.sender,
            message_type="listing_optimized",
            content={"listing": listing.__dict__},
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
        return listing
        
    async def handle_bulk_optimization(self, message: AgentMessage):
        listings_data = message.content.get("listings", [])
        optimized_listings = []
        
        for listing_data in listings_data:
            optimization_message = AgentMessage(
                sender=message.sender,
                recipient=self.agent_id,
                message_type="optimize_listing",
                content=listing_data,
                priority=MessagePriority.MEDIUM,
                timestamp=datetime.utcnow()
            )
            
            optimized = await self.handle_listing_optimization(optimization_message)
            optimized_listings.append(optimized)
            
        # Sort by optimization score
        optimized_listings.sort(
            key=lambda x: x.optimization_score, 
            reverse=True
        )
        
        await self.send_message(
            recipient=message.sender,
            message_type="bulk_optimization_complete",
            content={
                "optimized_listings": [l.__dict__ for l in optimized_listings]
            },
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
    async def handle_competitor_analysis(self, message: AgentMessage):
        category = message.content.get("category")
        keywords = message.content.get("keywords", [])
        
        # Analyze competitor listings
        competitor_data = await self._analyze_competitor_listings(
            category, keywords
        )
        
        # Extract insights
        insights = {
            "common_keywords": competitor_data["common_keywords"],
            "price_range": competitor_data["price_range"],
            "successful_strategies": competitor_data["strategies"],
            "timing_patterns": competitor_data["timing"],
            "recommendations": self._generate_competitive_recommendations(
                competitor_data
            )
        }
        
        await self.send_message(
            recipient=message.sender,
            message_type="competitor_analysis_complete",
            content={"insights": insights},
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
    async def handle_ab_testing(self, message: AgentMessage):
        listing_variations = message.content.get("variations", [])
        test_duration = message.content.get("duration_hours", 48)
        
        # Set up A/B test
        test_id = f"TEST-{datetime.utcnow().timestamp()}"
        test_config = {
            "test_id": test_id,
            "variations": listing_variations,
            "start_time": datetime.utcnow(),
            "end_time": datetime.utcnow() + timedelta(hours=test_duration),
            "metrics": {
                "views": {v["id"]: 0 for v in listing_variations},
                "watchers": {v["id"]: 0 for v in listing_variations},
                "conversions": {v["id"]: 0 for v in listing_variations}
            }
        }
        
        await self.send_message(
            recipient=message.sender,
            message_type="ab_test_started",
            content={"test_config": test_config},
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
    async def _generate_description(self, listing_data: Dict[str, Any], 
                                  keywords: List[str]) -> str:
        template = self.template_manager.get_template(listing_data.get("category"))
        
        description_parts = [
            f"【 {listing_data.get('title')} 】",
            "",
            "✅ CONDITION:",
            f"   • {listing_data.get('condition', 'Good').upper()}",
            f"   • {listing_data.get('condition_notes', 'Item in excellent working condition')}",
            "",
            "📋 SPECIFICATIONS:",
        ]
        
        # Add specifications if available
        specs = listing_data.get("specifications", {})
        for key, value in specs.items():
            description_parts.append(f"   • {key}: {value}")
            
        description_parts.extend([
            "",
            "🚚 SHIPPING:",
            "   • Fast shipping within 1 business day",
            "   • Carefully packaged for safe delivery",
            "   • Tracking provided immediately after shipment",
            "",
            "💯 WHY BUY FROM US:",
            "   • Trusted seller with excellent feedback",
            "   • 30-day return policy",
            "   • Responsive customer service",
            "",
            "🏷️ KEYWORDS:",
            f"   {', '.join(keywords[:10])}"
        ])
        
        return "\n".join(description_parts)
        
    async def _estimate_conversion_rate(self, category: str, title: str,
                                      pricing: Dict[str, Any], 
                                      strategy: ListingStrategy) -> float:
        base_rates = {
            "electronics": 0.08,
            "fashion": 0.06,
            "collectibles": 0.10,
            "home_garden": 0.05,
            "toys": 0.07,
            "sports": 0.06
        }
        
        base_rate = base_rates.get(category.lower(), 0.06)
        
        # Adjust for title quality
        title_score = len(title.split()) / 12  # Optimal around 12 words
        title_modifier = min(title_score, 1.2)
        
        # Adjust for pricing strategy
        strategy_modifiers = {
            ListingStrategy.BUY_IT_NOW: 1.2,
            ListingStrategy.BUY_IT_NOW_BEST_OFFER: 1.1,
            ListingStrategy.AUCTION_7DAY: 0.9,
            ListingStrategy.AUCTION_5DAY: 0.95,
            ListingStrategy.AUCTION_3DAY: 1.0
        }
        
        strategy_modifier = strategy_modifiers.get(strategy, 1.0)
        
        return base_rate * title_modifier * strategy_modifier
        
    def _calculate_optimization_score(self, conversion_rate: float,
                                    seo_improvements_count: int,
                                    pricing: Dict[str, Any]) -> float:
        # Base score from conversion rate (0-50 points)
        conversion_score = conversion_rate * 500
        
        # SEO score (0-30 points)
        seo_score = max(0, 30 - (seo_improvements_count * 5))
        
        # Pricing competitiveness (0-20 points)
        pricing_score = 20  # Simplified for now
        
        total_score = conversion_score + seo_score + pricing_score
        
        return min(total_score / 100, 1.0)  # Normalize to 0-1
        
    async def _analyze_competitor_listings(self, category: str,
                                         keywords: List[str]) -> Dict[str, Any]:
        # Simulated competitor analysis
        return {
            "common_keywords": ["authentic", "fast shipping", "new", "sealed", "warranty"],
            "price_range": {"min": 50, "max": 200, "average": 125},
            "strategies": {
                "buy_it_now": 0.6,
                "auction": 0.3,
                "best_offer": 0.1
            },
            "timing": {
                "sunday_evening": 0.25,
                "thursday_evening": 0.20,
                "other": 0.55
            }
        }
        
    def _generate_competitive_recommendations(self, 
                                            competitor_data: Dict[str, Any]) -> List[str]:
        recommendations = []
        
        # Keyword recommendations
        missing_keywords = set(competitor_data["common_keywords"])
        if missing_keywords:
            recommendations.append(
                f"Include keywords: {', '.join(list(missing_keywords)[:3])}"
            )
            
        # Pricing recommendations
        avg_price = competitor_data["price_range"]["average"]
        recommendations.append(
            f"Consider pricing around ${avg_price * 0.95:.2f} to be competitive"
        )
        
        # Strategy recommendations
        dominant_strategy = max(
            competitor_data["strategies"].items(), 
            key=lambda x: x[1]
        )[0]
        recommendations.append(
            f"Most competitors use {dominant_strategy} - consider this strategy"
        )
        
        return recommendations


class SEOOptimizer:
    def __init__(self):
        self.keyword_weights = {
            "brand": 2.0,
            "model": 1.8,
            "condition": 1.5,
            "feature": 1.3,
            "category": 1.0
        }
        
    async def optimize_title(self, original_title: str, category: str,
                           market_data: Dict[str, Any]) -> str:
        # Clean and tokenize
        words = re.findall(r'\w+', original_title.lower())
        
        # Remove stop words
        stop_words = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for"}
        words = [w for w in words if w not in stop_words]
        
        # Add category keywords
        category_keywords = self._get_category_keywords(category)
        
        # Build optimized title
        important_words = words[:8]  # Keep most important words
        if category_keywords:
            important_words.extend(category_keywords[:2])
            
        # Format title
        title_parts = []
        for word in important_words:
            if word.upper() in ["NEW", "SEALED", "NIB", "BNIB"]:
                title_parts.append(word.upper())
            else:
                title_parts.append(word.title())
                
        optimized = " ".join(title_parts[:12])  # eBay limit ~80 chars
        
        return optimized
        
    async def extract_keywords(self, title: str, category: str) -> List[str]:
        words = re.findall(r'\w+', title.lower())
        
        # Add category-specific keywords
        category_keywords = self._get_category_keywords(category)
        
        # Combine and deduplicate
        all_keywords = list(set(words + category_keywords))
        
        # Sort by relevance (simplified)
        all_keywords.sort(key=lambda x: len(x), reverse=True)
        
        return all_keywords[:20]
        
    async def suggest_improvements(self, title: str, description: str,
                                 keywords: List[str]) -> List[str]:
        improvements = []
        
        # Title improvements
        if len(title) < 40:
            improvements.append("Title too short - add more descriptive keywords")
        elif len(title) > 80:
            improvements.append("Title too long - may be truncated in search")
            
        if not any(word in title.upper() for word in ["NEW", "USED", "REFURBISHED"]):
            improvements.append("Add condition to title")
            
        # Description improvements
        if len(description) < 200:
            improvements.append("Description too brief - add more details")
            
        if "return" not in description.lower():
            improvements.append("Add return policy to description")
            
        # Keyword improvements
        if len(keywords) < 10:
            improvements.append("Add more relevant keywords")
            
        return improvements
        
    def _get_category_keywords(self, category: str) -> List[str]:
        category_map = {
            "electronics": ["tech", "gadget", "device", "digital", "smart"],
            "fashion": ["style", "designer", "trendy", "clothing", "apparel"],
            "collectibles": ["rare", "vintage", "limited", "edition", "collector"],
            "home_garden": ["home", "garden", "decor", "furniture", "outdoor"],
            "toys": ["toy", "game", "kids", "children", "play"],
            "sports": ["athletic", "fitness", "exercise", "sports", "gear"]
        }
        
        return category_map.get(category.lower(), [])


class PricingStrategist:
    async def determine_strategy(self, category: str, condition: str,
                               market_data: Dict[str, Any]) -> ListingStrategy:
        # High-value items prefer Buy It Now
        if market_data.get("average_price", 0) > 200:
            if condition.lower() in ["new", "sealed"]:
                return ListingStrategy.BUY_IT_NOW
            else:
                return ListingStrategy.BUY_IT_NOW_BEST_OFFER
                
        # Collectibles do well with auctions
        if category.lower() == "collectibles":
            return ListingStrategy.AUCTION_7DAY
            
        # Fast-moving items
        if market_data.get("turnover_rate", 0) > 10:
            return ListingStrategy.BUY_IT_NOW
            
        # Default strategy
        return ListingStrategy.AUCTION_5DAY
        
    async def calculate_optimal_pricing(self, purchase_price: float,
                                      market_data: Dict[str, Any],
                                      strategy: ListingStrategy) -> Dict[str, Any]:
        market_avg = market_data.get("average_price", purchase_price * 2)
        
        if strategy in [ListingStrategy.BUY_IT_NOW, ListingStrategy.BUY_IT_NOW_BEST_OFFER]:
            # Price slightly below market average for quick sale
            buy_it_now_price = market_avg * 0.95
            
            return {
                "starting_price": buy_it_now_price,
                "buy_it_now_price": buy_it_now_price,
                "best_offer_enabled": strategy == ListingStrategy.BUY_IT_NOW_BEST_OFFER,
                "min_offer": buy_it_now_price * 0.8
            }
        else:
            # Auction pricing
            starting_price = min(purchase_price * 0.5, market_avg * 0.3)
            
            return {
                "starting_price": starting_price,
                "buy_it_now_price": None,
                "best_offer_enabled": False
            }


class TimingAnalyzer:
    async def get_optimal_listing_time(self, category: str,
                                     strategy: ListingStrategy) -> datetime:
        # Best ending times by category
        optimal_times = {
            "electronics": {"day": 6, "hour": 20},  # Sunday 8 PM
            "fashion": {"day": 3, "hour": 21},      # Thursday 9 PM
            "collectibles": {"day": 6, "hour": 19}, # Sunday 7 PM
            "home_garden": {"day": 6, "hour": 18},  # Sunday 6 PM
            "toys": {"day": 6, "hour": 20},         # Sunday 8 PM
            "sports": {"day": 0, "hour": 20}        # Monday 8 PM
        }
        
        optimal = optimal_times.get(category.lower(), {"day": 6, "hour": 20})
        
        # Calculate next occurrence
        today = datetime.now()
        days_ahead = optimal["day"] - today.weekday()
        if days_ahead <= 0:
            days_ahead += 7
            
        next_date = today + timedelta(days=days_ahead)
        
        # Set time based on strategy
        if strategy in [ListingStrategy.AUCTION_7DAY, ListingStrategy.AUCTION_5DAY]:
            # Set end time
            listing_time = next_date.replace(
                hour=optimal["hour"], 
                minute=0, 
                second=0
            )
            
            # Subtract auction duration
            if strategy == ListingStrategy.AUCTION_7DAY:
                listing_time -= timedelta(days=7)
            else:
                listing_time -= timedelta(days=5)
        else:
            # List immediately for Buy It Now
            listing_time = datetime.now() + timedelta(minutes=15)
            
        return listing_time


class TemplateManager:
    def get_template(self, category: str) -> str:
        # Return category-specific templates
        templates = {
            "electronics": "tech_template",
            "fashion": "fashion_template",
            "collectibles": "collectible_template"
        }
        
        return templates.get(category.lower(), "generic_template")
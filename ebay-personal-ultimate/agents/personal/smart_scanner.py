import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
import numpy as np
import pickle
from pathlib import Path
import logging

from base_agent import BaseAgent, AgentMessage, MessagePriority
from security.credential_manager import get_credential_manager, PersonalConfig
from utils.ebay_api import EbayAPI
from database.connection import DatabaseSession
from database.models import Item, MarketData


@dataclass
class OpportunityScore:
    item_id: str
    title: str
    current_price: float
    estimated_profit: float
    roi_percentage: float
    confidence_score: float
    risk_level: str
    recommendation: str
    reasoning: List[str]
    similar_successes: List[Dict[str, Any]]


class SmartScannerAgent(BaseAgent):
    """
    Intelligent scanner that learns from your personal success history
    and adapts to your preferences and risk tolerance.
    """
    
    def __init__(self, agent_id: str = "smart_scanner_001"):
        super().__init__(agent_id, "Smart Scanner")
        self.cred_manager = get_credential_manager()
        self.config = PersonalConfig(self.cred_manager)
        self.ebay_api = None
        
        # ML model for personalized scoring
        self.model_path = Path("ml/personal_success_model.pkl")
        self.model = self._load_or_create_model()
        
        # Personal preferences cache
        self.preferences = self._load_preferences()
        
        # Success history for pattern matching
        self.success_patterns = []
        self._load_success_history()
        
    def _register_handlers(self):
        self.register_handler("scan_opportunities", self.handle_scan_request)
        self.register_handler("analyze_item", self.handle_item_analysis)
        self.register_handler("update_model", self.handle_model_update)
        self.register_handler("preference_update", self.handle_preference_update)
        self.register_handler("emergency_stop", self.handle_emergency_stop)
        
    async def process_message(self, message: AgentMessage):
        return await self.handle_message(message)
        
    def _load_or_create_model(self):
        """Load existing ML model or create new one."""
        if self.model_path.exists():
            try:
                with open(self.model_path, 'rb') as f:
                    return pickle.load(f)
            except Exception as e:
                self.logger.error(f"Failed to load model: {e}")
                
        # Create simple model structure
        return {
            "feature_weights": {
                "price_deviation": 0.3,
                "seller_rating": 0.1,
                "category_success": 0.25,
                "title_keywords": 0.15,
                "condition_match": 0.1,
                "timing": 0.1
            },
            "category_performance": {},
            "keyword_performance": {},
            "success_thresholds": {
                "min_roi": 0.35,
                "min_confidence": 0.6
            }
        }
        
    def _save_model(self):
        """Save the ML model to disk."""
        self.model_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.model_path, 'wb') as f:
            pickle.dump(self.model, f)
            
    def _load_preferences(self) -> Dict[str, Any]:
        """Load user preferences from config."""
        return {
            "risk_level": self.config.get("risk_level", 3),
            "preferred_categories": self.config.get("preferred_categories", []),
            "avoid_categories": self.config.get("avoid_categories", []),
            "min_profit_margin": self.config.get("min_profit_margin", 0.35),
            "max_item_price": self.config.get("max_item_price", 500),
            "min_item_price": self.config.get("min_item_price", 10),
            "max_daily_spend": self.config.get("max_daily_spend", 500),
            "vacation_mode": self.config.get("vacation_mode", False)
        }
        
    async def _load_success_history(self):
        """Load successful flip history from database."""
        async with DatabaseSession() as session:
            from sqlalchemy import select
            
            # Get successful sales with good ROI
            result = await session.execute(
                select(Item)
                .where(Item.sale_price.isnot(None))
                .where(Item.roi_percentage > 20)
                .order_by(Item.sale_date.desc())
                .limit(100)
            )
            
            successful_items = result.scalars().all()
            
            # Extract patterns
            self.success_patterns = []
            for item in successful_items:
                pattern = {
                    "category": item.category,
                    "price_range": (item.purchase_price * 0.8, item.purchase_price * 1.2),
                    "roi": item.roi_percentage,
                    "days_to_sell": (item.sale_date - item.purchase_date).days if item.sale_date else None,
                    "title_keywords": self._extract_keywords(item.title),
                    "condition": item.condition
                }
                self.success_patterns.append(pattern)
                
            # Update model with category performance
            category_stats = {}
            for pattern in self.success_patterns:
                cat = pattern["category"]
                if cat not in category_stats:
                    category_stats[cat] = {"count": 0, "avg_roi": 0, "avg_days": 0}
                    
                category_stats[cat]["count"] += 1
                category_stats[cat]["avg_roi"] += pattern["roi"]
                if pattern["days_to_sell"]:
                    category_stats[cat]["avg_days"] += pattern["days_to_sell"]
                    
            # Calculate averages
            for cat, stats in category_stats.items():
                if stats["count"] > 0:
                    stats["avg_roi"] /= stats["count"]
                    stats["avg_days"] /= stats["count"]
                    
            self.model["category_performance"] = category_stats
            
    async def handle_scan_request(self, message: AgentMessage):
        """Handle request to scan for opportunities."""
        if self.preferences["vacation_mode"]:
            await self.send_message(
                recipient=message.sender,
                message_type="scan_skipped",
                content={"reason": "Vacation mode is active"},
                priority=MessagePriority.LOW,
                correlation_id=message.correlation_id
            )
            return
            
        scan_params = message.content
        categories = scan_params.get("categories", self.preferences["preferred_categories"])
        
        # Remove avoided categories
        categories = [c for c in categories if c not in self.preferences["avoid_categories"]]
        
        if not categories:
            categories = ["Electronics", "Books", "Games"]  # Default categories
            
        opportunities = []
        
        for category in categories:
            try:
                # Search eBay for items
                items = await self._search_category(category)
                
                # Score each item
                for item in items:
                    score = await self._score_opportunity(item)
                    
                    if score.confidence_score >= self.model["success_thresholds"]["min_confidence"]:
                        opportunities.append(score)
                        
            except Exception as e:
                self.logger.error(f"Error scanning category {category}: {e}")
                
        # Sort by ROI and confidence
        opportunities.sort(key=lambda x: x.roi_percentage * x.confidence_score, reverse=True)
        
        # Apply daily spending limit
        selected_opportunities = self._apply_spending_limit(opportunities)
        
        # Send top opportunities
        await self.send_message(
            recipient=message.sender,
            message_type="opportunities_found",
            content={
                "opportunities": [self._serialize_opportunity(o) for o in selected_opportunities],
                "total_found": len(opportunities),
                "categories_scanned": categories
            },
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
        # Send high-value opportunities for immediate review
        for opp in selected_opportunities[:3]:
            if opp.roi_percentage > 50 and opp.confidence_score > 0.8:
                await self.send_message(
                    recipient="personal_dashboard_001",
                    message_type="high_value_opportunity",
                    content=self._serialize_opportunity(opp),
                    priority=MessagePriority.CRITICAL
                )
                
    async def _search_category(self, category: str) -> List[Dict[str, Any]]:
        """Search eBay for items in a category."""
        if not self.ebay_api:
            await self._initialize_ebay_api()
            
        # Build search parameters based on preferences and patterns
        search_params = {
            "categoryName": category,
            "sortOrder": "EndTimeSoonest",
            "itemFilter": [
                {"name": "ListingType", "value": ["AuctionWithBIN", "FixedPrice"]},
                {"name": "MinPrice", "value": str(self.preferences["min_item_price"])},
                {"name": "MaxPrice", "value": str(self.preferences["max_item_price"])},
            ]
        }
        
        # Add condition filter based on past success
        successful_conditions = set()
        for pattern in self.success_patterns:
            if pattern["category"] == category and pattern["condition"]:
                successful_conditions.add(pattern["condition"])
                
        if successful_conditions:
            condition_values = list(successful_conditions)
            search_params["itemFilter"].append({
                "name": "Condition",
                "value": condition_values
            })
            
        # Search eBay
        results = await self.ebay_api.find_items_advanced(search_params)
        
        items = []
        for item in results.get("searchResult", {}).get("item", []):
            items.append({
                "item_id": item.get("itemId"),
                "title": item.get("title"),
                "category": category,
                "current_price": float(item.get("sellingStatus", {}).get("currentPrice", {}).get("value", 0)),
                "buy_it_now_price": float(item.get("listingInfo", {}).get("buyItNowPrice", {}).get("value", 0)),
                "condition": item.get("condition", {}).get("conditionDisplayName"),
                "seller_feedback": int(item.get("sellerInfo", {}).get("feedbackScore", 0)),
                "listing_type": item.get("listingInfo", {}).get("listingType"),
                "end_time": item.get("listingInfo", {}).get("endTime"),
                "shipping_cost": float(item.get("shippingInfo", {}).get("shippingServiceCost", {}).get("value", 0)),
                "location": item.get("location"),
                "view_url": item.get("viewItemURL")
            })
            
        return items
        
    async def _score_opportunity(self, item: Dict[str, Any]) -> OpportunityScore:
        """Score an opportunity using ML model and personal history."""
        scores = {}
        reasoning = []
        similar_successes = []
        
        # 1. Price analysis
        market_value = await self._estimate_market_value(item)
        total_cost = item["current_price"] + item.get("shipping_cost", 0)
        estimated_profit = market_value * 0.87 - total_cost  # 13% eBay fees
        roi = (estimated_profit / total_cost) * 100 if total_cost > 0 else 0
        
        if roi < self.preferences["min_profit_margin"] * 100:
            scores["price_deviation"] = 0
            reasoning.append(f"ROI below minimum threshold ({roi:.1f}% < {self.preferences['min_profit_margin']*100}%)")
        else:
            scores["price_deviation"] = min(roi / 100, 1.0)
            reasoning.append(f"Strong ROI potential: {roi:.1f}%")
            
        # 2. Seller rating analysis
        seller_score = item["seller_feedback"]
        if seller_score < 100:
            scores["seller_rating"] = 0.8  # Less experienced sellers often underprice
            reasoning.append("Low feedback seller - potential for underpricing")
        else:
            scores["seller_rating"] = 0.5
            
        # 3. Category success rate
        category = item["category"]
        if category in self.model["category_performance"]:
            cat_stats = self.model["category_performance"][category]
            scores["category_success"] = min(cat_stats["avg_roi"] / 50, 1.0)
            reasoning.append(f"Strong category performance: {cat_stats['avg_roi']:.1f}% avg ROI")
            
            # Find similar successes
            for pattern in self.success_patterns[-10:]:  # Recent successes
                if pattern["category"] == category:
                    price_min, price_max = pattern["price_range"]
                    if price_min <= item["current_price"] <= price_max:
                        similar_successes.append({
                            "roi": pattern["roi"],
                            "days_to_sell": pattern["days_to_sell"]
                        })
        else:
            scores["category_success"] = 0.5
            reasoning.append("New category - neutral score")
            
        # 4. Title keyword analysis
        title_keywords = self._extract_keywords(item["title"])
        keyword_score = 0
        matched_keywords = []
        
        for keyword in title_keywords:
            if keyword in self.model.get("keyword_performance", {}):
                perf = self.model["keyword_performance"][keyword]
                if perf["success_rate"] > 0.6:
                    keyword_score += 0.2
                    matched_keywords.append(keyword)
                    
        scores["title_keywords"] = min(keyword_score, 1.0)
        if matched_keywords:
            reasoning.append(f"Contains profitable keywords: {', '.join(matched_keywords[:3])}")
            
        # 5. Condition matching
        condition = item.get("condition", "").lower()
        condition_scores = {
            "new": 1.0,
            "open box": 0.9,
            "refurbished": 0.8,
            "used - like new": 0.7,
            "used - very good": 0.6,
            "used - good": 0.5
        }
        
        for cond_key, score in condition_scores.items():
            if cond_key in condition:
                scores["condition_match"] = score
                break
        else:
            scores["condition_match"] = 0.4
            
        # 6. Timing score
        if "end_time" in item:
            try:
                end_time = datetime.fromisoformat(item["end_time"].replace('Z', '+00:00'))
                hours_left = (end_time - datetime.utcnow()).total_seconds() / 3600
                
                if hours_left < 1:
                    scores["timing"] = 1.0  # Ending soon
                    reasoning.append("Auction ending soon - good sniping opportunity")
                elif hours_left < 24:
                    scores["timing"] = 0.7
                else:
                    scores["timing"] = 0.5
            except:
                scores["timing"] = 0.5
        else:
            scores["timing"] = 0.5
            
        # Calculate weighted score
        total_score = 0
        for feature, weight in self.model["feature_weights"].items():
            total_score += scores.get(feature, 0) * weight
            
        # Adjust for risk preference
        risk_multiplier = 1.0 + (self.preferences["risk_level"] - 5) * 0.1
        total_score *= risk_multiplier
        
        # Determine risk level
        if roi > 50 and total_score > 0.8:
            risk_level = "low"
            recommendation = "STRONG BUY"
        elif roi > 30 and total_score > 0.6:
            risk_level = "medium"
            recommendation = "BUY"
        elif roi > 20 and total_score > 0.5:
            risk_level = "medium"
            recommendation = "CONSIDER"
        else:
            risk_level = "high"
            recommendation = "SKIP"
            
        return OpportunityScore(
            item_id=item["item_id"],
            title=item["title"],
            current_price=item["current_price"],
            estimated_profit=estimated_profit,
            roi_percentage=roi,
            confidence_score=total_score,
            risk_level=risk_level,
            recommendation=recommendation,
            reasoning=reasoning,
            similar_successes=similar_successes
        )
        
    async def _estimate_market_value(self, item: Dict[str, Any]) -> float:
        """Estimate market value based on completed listings."""
        if not self.ebay_api:
            await self._initialize_ebay_api()
            
        # Search completed listings
        search_params = {
            "keywords": item["title"][:50],  # First 50 chars
            "categoryName": item["category"],
            "itemFilter": [
                {"name": "SoldItemsOnly", "value": "true"},
                {"name": "Condition", "value": item.get("condition", "Used")}
            ],
            "sortOrder": "PricePlusShippingHighest"
        }
        
        try:
            results = await self.ebay_api.find_completed_items(search_params)
            
            prices = []
            for completed in results.get("searchResult", {}).get("item", [])[:10]:
                sold_price = float(completed.get("sellingStatus", {}).get("currentPrice", {}).get("value", 0))
                if sold_price > 0:
                    prices.append(sold_price)
                    
            if prices:
                # Use median of completed prices
                return np.median(prices)
            else:
                # Fallback: estimate based on current price
                return item["current_price"] * 1.5
                
        except Exception as e:
            self.logger.error(f"Failed to estimate market value: {e}")
            return item["current_price"] * 1.4
            
    def _apply_spending_limit(self, opportunities: List[OpportunityScore]) -> List[OpportunityScore]:
        """Apply daily spending limit to opportunities."""
        max_spend = self.preferences["max_daily_spend"]
        
        # TODO: Get today's spending from database
        spent_today = 0
        
        available_budget = max_spend - spent_today
        selected = []
        running_total = 0
        
        for opp in opportunities:
            if running_total + opp.current_price <= available_budget:
                selected.append(opp)
                running_total += opp.current_price
                
                # Limit to top 10 to avoid overwhelming
                if len(selected) >= 10:
                    break
                    
        return selected
        
    def _extract_keywords(self, title: str) -> List[str]:
        """Extract meaningful keywords from title."""
        # Remove common words
        stopwords = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "by"}
        
        words = title.lower().split()
        keywords = []
        
        for word in words:
            # Clean word
            word = ''.join(c for c in word if c.isalnum())
            
            if word and len(word) > 2 and word not in stopwords:
                keywords.append(word)
                
        return keywords[:10]  # Top 10 keywords
        
    async def handle_item_analysis(self, message: AgentMessage):
        """Analyze a specific item in detail."""
        item_id = message.content.get("item_id")
        
        # Get item details
        item_data = await self.ebay_api.get_item_details(item_id)
        
        # Score the item
        score = await self._score_opportunity(item_data)
        
        # Add additional analysis
        analysis = {
            "score": self._serialize_opportunity(score),
            "price_history": await self._get_price_history(item_id),
            "seller_analysis": await self._analyze_seller(item_data),
            "market_comparison": await self._compare_to_market(item_data)
        }
        
        await self.send_message(
            recipient=message.sender,
            message_type="item_analysis_complete",
            content=analysis,
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
    async def handle_model_update(self, message: AgentMessage):
        """Update ML model based on new data."""
        update_type = message.content.get("type")
        
        if update_type == "success":
            # Record successful flip
            success_data = message.content.get("data")
            self._record_success(success_data)
            
        elif update_type == "failure":
            # Learn from unsuccessful purchase
            failure_data = message.content.get("data")
            self._record_failure(failure_data)
            
        elif update_type == "retrain":
            # Full model retrain
            await self._retrain_model()
            
        # Save updated model
        self._save_model()
        
        await self.send_message(
            recipient=message.sender,
            message_type="model_updated",
            content={"status": "success", "type": update_type},
            priority=MessagePriority.LOW,
            correlation_id=message.correlation_id
        )
        
    async def handle_preference_update(self, message: AgentMessage):
        """Update preferences from dashboard."""
        updates = message.content.get("updates", {})
        
        # Update local preferences
        self.preferences.update(updates)
        
        # Reload if categories changed
        if "preferred_categories" in updates or "avoid_categories" in updates:
            await self._load_success_history()
            
        self.logger.info(f"Preferences updated: {list(updates.keys())}")
        
    async def handle_emergency_stop(self, message: AgentMessage):
        """Emergency stop scanning."""
        self.preferences["vacation_mode"] = True
        self.logger.warning("Emergency stop activated - scanning halted")
        
    def _record_success(self, data: Dict[str, Any]):
        """Record successful flip for learning."""
        # Update category performance
        category = data.get("category")
        if category:
            if category not in self.model["category_performance"]:
                self.model["category_performance"][category] = {
                    "count": 0, "avg_roi": 0, "avg_days": 0
                }
                
            stats = self.model["category_performance"][category]
            stats["count"] += 1
            
            # Update rolling average
            roi = data.get("roi", 0)
            stats["avg_roi"] = (stats["avg_roi"] * (stats["count"] - 1) + roi) / stats["count"]
            
        # Update keyword performance
        keywords = self._extract_keywords(data.get("title", ""))
        for keyword in keywords:
            if keyword not in self.model["keyword_performance"]:
                self.model["keyword_performance"][keyword] = {
                    "success_count": 0,
                    "total_count": 0,
                    "success_rate": 0
                }
                
            kw_stats = self.model["keyword_performance"][keyword]
            kw_stats["success_count"] += 1
            kw_stats["total_count"] += 1
            kw_stats["success_rate"] = kw_stats["success_count"] / kw_stats["total_count"]
            
    def _record_failure(self, data: Dict[str, Any]):
        """Record failed flip for learning."""
        # Update keyword performance negatively
        keywords = self._extract_keywords(data.get("title", ""))
        for keyword in keywords:
            if keyword not in self.model["keyword_performance"]:
                self.model["keyword_performance"][keyword] = {
                    "success_count": 0,
                    "total_count": 0,
                    "success_rate": 0
                }
                
            kw_stats = self.model["keyword_performance"][keyword]
            kw_stats["total_count"] += 1
            kw_stats["success_rate"] = kw_stats["success_count"] / kw_stats["total_count"]
            
    async def _retrain_model(self):
        """Retrain model on all historical data."""
        # Reload success history
        await self._load_success_history()
        
        # Adjust feature weights based on performance
        # This is simplified - real implementation would use proper ML
        if len(self.success_patterns) > 20:
            # Analyze which features correlate with success
            # For now, just ensure weights sum to 1
            total = sum(self.model["feature_weights"].values())
            for feature in self.model["feature_weights"]:
                self.model["feature_weights"][feature] /= total
                
    async def _initialize_ebay_api(self):
        """Initialize eBay API connection."""
        app_id = self.cred_manager.get_credential("ebay", "app_id")
        cert_id = self.cred_manager.get_credential("ebay", "cert_id")
        dev_id = self.cred_manager.get_credential("ebay", "dev_id")
        auth_token = self.cred_manager.get_credential("ebay", "auth_token")
        
        if all([app_id, cert_id, dev_id, auth_token]):
            self.ebay_api = EbayAPI(
                app_id=app_id,
                cert_id=cert_id,
                dev_id=dev_id,
                auth_token=auth_token
            )
        else:
            raise Exception("eBay API credentials not configured")
            
    def _serialize_opportunity(self, opp: OpportunityScore) -> Dict[str, Any]:
        """Serialize opportunity for transmission."""
        return {
            "item_id": opp.item_id,
            "title": opp.title,
            "current_price": opp.current_price,
            "estimated_profit": opp.estimated_profit,
            "roi_percentage": opp.roi_percentage,
            "confidence_score": opp.confidence_score,
            "risk_level": opp.risk_level,
            "recommendation": opp.recommendation,
            "reasoning": opp.reasoning,
            "similar_successes": opp.similar_successes
        }
        
    async def _get_price_history(self, item_id: str) -> List[Dict[str, Any]]:
        """Get price history for an item."""
        # This would track price changes over time
        return []
        
    async def _analyze_seller(self, item_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze seller reliability."""
        return {
            "feedback_score": item_data.get("seller_feedback", 0),
            "risk_assessment": "low" if item_data.get("seller_feedback", 0) > 100 else "medium"
        }
        
    async def _compare_to_market(self, item_data: Dict[str, Any]) -> Dict[str, Any]:
        """Compare item to market prices."""
        market_value = await self._estimate_market_value(item_data)
        
        return {
            "market_value": market_value,
            "price_vs_market": (item_data["current_price"] / market_value * 100) if market_value > 0 else 0,
            "recommendation": "Below market" if item_data["current_price"] < market_value * 0.7 else "At market"
        }
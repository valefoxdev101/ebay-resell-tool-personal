import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
import numpy as np
from dataclasses import dataclass
import logging

from base_agent import BaseAgent, AgentMessage, MessagePriority


@dataclass
class PriceAnalysis:
    item_id: str
    current_price: float
    market_value: float
    profit_margin: float
    roi_percentage: float
    risk_score: float
    recommendation: str
    confidence: float
    fee_breakdown: Dict[str, float]


class PriceAnalystAgent(BaseAgent):
    def __init__(self, agent_id: str = "price_analyst_001"):
        super().__init__(agent_id, "Price Analyst")
        self.historical_data = {}
        self.fee_calculator = FeeCalculator()
        self.market_analyzer = MarketValueAnalyzer()
        
    def _register_handlers(self):
        self.register_handler("analyze_price", self.handle_price_analysis)
        self.register_handler("bulk_analysis", self.handle_bulk_analysis)
        self.register_handler("update_market_data", self.handle_market_update)
        
    async def process_message(self, message: AgentMessage):
        return await self.handle_message(message)
        
    async def handle_price_analysis(self, message: AgentMessage) -> PriceAnalysis:
        item_data = message.content
        
        # Extract item details
        item_id = item_data.get("item_id")
        current_price = item_data.get("current_price")
        category = item_data.get("category")
        condition = item_data.get("condition", "used")
        shipping_cost = item_data.get("shipping_cost", 0)
        
        # Analyze market value
        market_value = await self.market_analyzer.get_market_value(
            item_id, category, condition
        )
        
        # Calculate fees
        fees = self.fee_calculator.calculate_total_fees(
            purchase_price=current_price,
            sale_price=market_value,
            category=category
        )
        
        # Calculate profit metrics
        total_cost = current_price + shipping_cost + fees["purchase_fees"]
        total_revenue = market_value - fees["selling_fees"]
        profit = total_revenue - total_cost
        roi_percentage = (profit / total_cost) * 100 if total_cost > 0 else 0
        
        # Calculate risk score
        risk_score = await self._calculate_risk_score(
            item_data, market_value, current_price
        )
        
        # Generate recommendation
        recommendation = self._generate_recommendation(
            roi_percentage, risk_score, profit
        )
        
        # Calculate confidence level
        confidence = await self._calculate_confidence(
            item_data, market_value
        )
        
        analysis = PriceAnalysis(
            item_id=item_id,
            current_price=current_price,
            market_value=market_value,
            profit_margin=profit,
            roi_percentage=roi_percentage,
            risk_score=risk_score,
            recommendation=recommendation,
            confidence=confidence,
            fee_breakdown=fees
        )
        
        # Send results back
        await self.send_message(
            recipient=message.sender,
            message_type="price_analysis_complete",
            content={"analysis": analysis.__dict__},
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
        return analysis
        
    async def handle_bulk_analysis(self, message: AgentMessage):
        items = message.content.get("items", [])
        analyses = []
        
        for item in items:
            analysis_message = AgentMessage(
                sender=message.sender,
                recipient=self.agent_id,
                message_type="analyze_price",
                content=item,
                priority=MessagePriority.MEDIUM,
                timestamp=datetime.utcnow()
            )
            
            analysis = await self.handle_price_analysis(analysis_message)
            analyses.append(analysis)
            
        # Sort by ROI
        analyses.sort(key=lambda x: x.roi_percentage, reverse=True)
        
        await self.send_message(
            recipient=message.sender,
            message_type="bulk_analysis_complete",
            content={"analyses": [a.__dict__ for a in analyses]},
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
    async def handle_market_update(self, message: AgentMessage):
        market_data = message.content.get("market_data", {})
        self.historical_data.update(market_data)
        
    async def _calculate_risk_score(self, item_data: Dict, 
                                   market_value: float, 
                                   current_price: float) -> float:
        risk_factors = []
        
        # Price volatility risk
        volatility = await self.market_analyzer.get_price_volatility(
            item_data.get("category")
        )
        risk_factors.append(volatility * 0.3)
        
        # Seller reliability risk
        seller_feedback = item_data.get("seller_feedback_score", 100)
        seller_risk = max(0, (100 - seller_feedback) / 100)
        risk_factors.append(seller_risk * 0.2)
        
        # Market saturation risk
        saturation = await self.market_analyzer.get_market_saturation(
            item_data.get("category")
        )
        risk_factors.append(saturation * 0.2)
        
        # Condition risk
        condition_risk = {
            "new": 0.1,
            "like_new": 0.2,
            "very_good": 0.3,
            "good": 0.4,
            "acceptable": 0.6,
            "for_parts": 0.9
        }
        risk_factors.append(
            condition_risk.get(item_data.get("condition", "good"), 0.5) * 0.3
        )
        
        return sum(risk_factors)
        
    def _generate_recommendation(self, roi: float, risk: float, profit: float) -> str:
        if roi > 40 and risk < 0.3:
            return "STRONG_BUY"
        elif roi > 25 and risk < 0.5:
            return "BUY"
        elif roi > 15 and risk < 0.7:
            return "CONSIDER"
        else:
            return "SKIP"
            
    async def _calculate_confidence(self, item_data: Dict, market_value: float) -> float:
        confidence_factors = []
        
        # Data completeness
        required_fields = ["item_id", "category", "condition", "current_price"]
        completeness = sum(1 for field in required_fields if field in item_data) / len(required_fields)
        confidence_factors.append(completeness * 0.3)
        
        # Historical data availability
        category = item_data.get("category")
        historical_points = len(self.historical_data.get(category, []))
        data_confidence = min(historical_points / 100, 1.0)
        confidence_factors.append(data_confidence * 0.4)
        
        # Market stability
        stability = 1.0 - await self.market_analyzer.get_price_volatility(category)
        confidence_factors.append(stability * 0.3)
        
        return sum(confidence_factors)


class FeeCalculator:
    def __init__(self):
        self.ebay_final_value_fee = 0.132  # 13.2% for most categories
        self.payment_processing_fee = 0.03  # 3%
        self.fixed_transaction_fee = 0.30
        
    def calculate_total_fees(self, purchase_price: float, 
                           sale_price: float, 
                           category: str) -> Dict[str, float]:
        # Purchase fees (payment processing)
        purchase_fees = (purchase_price * self.payment_processing_fee) + self.fixed_transaction_fee
        
        # Selling fees
        final_value_fee = sale_price * self.get_category_fee_rate(category)
        selling_payment_fee = (sale_price * self.payment_processing_fee) + self.fixed_transaction_fee
        
        total_selling_fees = final_value_fee + selling_payment_fee
        
        return {
            "purchase_fees": purchase_fees,
            "selling_fees": total_selling_fees,
            "final_value_fee": final_value_fee,
            "payment_processing": selling_payment_fee,
            "total_fees": purchase_fees + total_selling_fees
        }
        
    def get_category_fee_rate(self, category: str) -> float:
        category_rates = {
            "electronics": 0.132,
            "collectibles": 0.132,
            "fashion": 0.132,
            "home_garden": 0.132,
            "books": 0.145,
            "music": 0.145,
            "movies": 0.145,
            "vehicles": 0.02,  # Capped at certain amount
            "real_estate": 0.0
        }
        return category_rates.get(category.lower(), 0.132)


class MarketValueAnalyzer:
    def __init__(self):
        self.cache = {}
        self.volatility_data = {}
        
    async def get_market_value(self, item_id: str, category: str, condition: str) -> float:
        # This would integrate with eBay API to get completed listings
        # For now, returning mock data
        base_values = {
            "electronics": 150,
            "collectibles": 80,
            "fashion": 60,
            "home_garden": 40
        }
        
        condition_multipliers = {
            "new": 1.0,
            "like_new": 0.9,
            "very_good": 0.8,
            "good": 0.7,
            "acceptable": 0.5,
            "for_parts": 0.3
        }
        
        base = base_values.get(category.lower(), 50)
        multiplier = condition_multipliers.get(condition.lower(), 0.7)
        
        # Add some randomness for realism
        import random
        variance = random.uniform(0.9, 1.1)
        
        return base * multiplier * variance
        
    async def get_price_volatility(self, category: str) -> float:
        volatility_map = {
            "electronics": 0.3,
            "collectibles": 0.5,
            "fashion": 0.4,
            "home_garden": 0.2
        }
        return volatility_map.get(category.lower(), 0.35)
        
    async def get_market_saturation(self, category: str) -> float:
        saturation_map = {
            "electronics": 0.6,
            "collectibles": 0.3,
            "fashion": 0.7,
            "home_garden": 0.4
        }
        return saturation_map.get(category.lower(), 0.5)
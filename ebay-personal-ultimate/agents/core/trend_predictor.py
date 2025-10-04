import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
import numpy as np
from dataclasses import dataclass
import logging
import json

from base_agent import BaseAgent, AgentMessage, MessagePriority


@dataclass
class TrendPrediction:
    category: str
    trend_score: float
    growth_rate: float
    seasonality_factor: float
    social_sentiment: float
    risk_adjusted_opportunity: float
    recommendation: str
    peak_timing: Optional[datetime]
    supporting_data: Dict[str, Any]


class TrendPredictorAgent(BaseAgent):
    def __init__(self, agent_id: str = "trend_predictor_001"):
        super().__init__(agent_id, "Trend Predictor")
        self.trend_history = {}
        self.seasonal_patterns = self._load_seasonal_patterns()
        self.social_analyzer = SocialSentimentAnalyzer()
        self.trend_calculator = TrendCalculator()
        
    def _register_handlers(self):
        self.register_handler("analyze_trend", self.handle_trend_analysis)
        self.register_handler("identify_opportunities", self.handle_opportunity_identification)
        self.register_handler("update_trend_data", self.handle_trend_update)
        
    async def process_message(self, message: AgentMessage):
        return await self.handle_message(message)
        
    def _load_seasonal_patterns(self) -> Dict[str, List[float]]:
        # Monthly seasonality patterns (Jan=0, Dec=11)
        return {
            "electronics": [0.8, 0.7, 0.8, 0.9, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.8],  # Peak in holidays
            "fashion": [0.7, 0.8, 1.2, 1.3, 1.1, 0.9, 0.8, 1.0, 1.3, 1.2, 1.1, 1.0],  # Spring/Fall peaks
            "collectibles": [0.9, 0.9, 1.0, 1.1, 1.2, 1.1, 1.0, 1.0, 0.9, 1.0, 1.1, 1.2],  # Steady with slight peaks
            "home_garden": [0.6, 0.7, 1.2, 1.4, 1.5, 1.3, 1.1, 1.0, 0.9, 0.8, 0.7, 0.6],  # Spring/Summer peak
            "toys": [0.7, 0.7, 0.8, 0.9, 0.9, 1.0, 1.1, 1.2, 1.3, 1.5, 1.7, 2.0],  # Holiday peak
            "sports": [0.8, 0.9, 1.1, 1.3, 1.4, 1.5, 1.4, 1.3, 1.1, 0.9, 0.8, 0.7]  # Summer peak
        }
        
    async def handle_trend_analysis(self, message: AgentMessage) -> TrendPrediction:
        category = message.content.get("category")
        timeframe = message.content.get("timeframe", "30d")
        
        # Calculate growth rate
        growth_rate = await self.trend_calculator.calculate_growth_rate(
            category, self.trend_history, timeframe
        )
        
        # Get seasonality factor
        seasonality = self._get_seasonality_factor(category)
        
        # Analyze social sentiment
        social_sentiment = await self.social_analyzer.get_sentiment_score(category)
        
        # Calculate trend score
        trend_score = self._calculate_trend_score(
            growth_rate, seasonality, social_sentiment
        )
        
        # Calculate risk-adjusted opportunity
        risk_adjusted = self._calculate_risk_adjusted_opportunity(
            trend_score, growth_rate, category
        )
        
        # Generate recommendation
        recommendation = self._generate_trend_recommendation(
            trend_score, risk_adjusted
        )
        
        # Predict peak timing
        peak_timing = self._predict_peak_timing(category, seasonality)
        
        prediction = TrendPrediction(
            category=category,
            trend_score=trend_score,
            growth_rate=growth_rate,
            seasonality_factor=seasonality,
            social_sentiment=social_sentiment,
            risk_adjusted_opportunity=risk_adjusted,
            recommendation=recommendation,
            peak_timing=peak_timing,
            supporting_data={
                "historical_trends": await self._get_historical_summary(category),
                "competitor_activity": await self._analyze_competitor_activity(category),
                "market_indicators": await self._get_market_indicators(category)
            }
        )
        
        # Send results
        await self.send_message(
            recipient=message.sender,
            message_type="trend_analysis_complete",
            content={"prediction": prediction.__dict__},
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
        return prediction
        
    async def handle_opportunity_identification(self, message: AgentMessage):
        min_opportunity_score = message.content.get("min_score", 0.7)
        top_n = message.content.get("top_n", 10)
        
        opportunities = []
        
        # Analyze all tracked categories
        for category in self.seasonal_patterns.keys():
            analysis_message = AgentMessage(
                sender=self.agent_id,
                recipient=self.agent_id,
                message_type="analyze_trend",
                content={"category": category},
                priority=MessagePriority.MEDIUM,
                timestamp=datetime.utcnow()
            )
            
            prediction = await self.handle_trend_analysis(analysis_message)
            
            if prediction.risk_adjusted_opportunity >= min_opportunity_score:
                opportunities.append(prediction)
                
        # Sort by opportunity score
        opportunities.sort(
            key=lambda x: x.risk_adjusted_opportunity, 
            reverse=True
        )
        
        # Send top opportunities
        await self.send_message(
            recipient=message.sender,
            message_type="opportunities_identified",
            content={
                "opportunities": [
                    opp.__dict__ for opp in opportunities[:top_n]
                ]
            },
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
    async def handle_trend_update(self, message: AgentMessage):
        trend_data = message.content.get("trend_data", {})
        for category, data in trend_data.items():
            if category not in self.trend_history:
                self.trend_history[category] = []
            self.trend_history[category].append({
                "timestamp": datetime.utcnow(),
                "data": data
            })
            
    def _get_seasonality_factor(self, category: str) -> float:
        current_month = datetime.now().month - 1  # 0-indexed
        patterns = self.seasonal_patterns.get(category.lower(), [1.0] * 12)
        return patterns[current_month]
        
    def _calculate_trend_score(self, growth_rate: float, 
                             seasonality: float, 
                             sentiment: float) -> float:
        # Weighted combination of factors
        weights = {
            "growth": 0.4,
            "seasonality": 0.3,
            "sentiment": 0.3
        }
        
        # Normalize factors
        normalized_growth = min(max(growth_rate / 100, -1), 1)  # Cap at ±100%
        normalized_seasonality = (seasonality - 1.0) / 0.5  # Assume 0.5-1.5 range
        
        score = (
            weights["growth"] * normalized_growth +
            weights["seasonality"] * normalized_seasonality +
            weights["sentiment"] * sentiment
        )
        
        return max(0, min(1, (score + 1) / 2))  # Normalize to 0-1
        
    def _calculate_risk_adjusted_opportunity(self, trend_score: float, 
                                           growth_rate: float, 
                                           category: str) -> float:
        # Category risk factors
        category_risk = {
            "electronics": 0.3,  # Fast depreciation
            "fashion": 0.4,  # Trend volatility
            "collectibles": 0.2,  # More stable
            "home_garden": 0.25,
            "toys": 0.35,
            "sports": 0.3
        }
        
        risk_factor = category_risk.get(category.lower(), 0.35)
        
        # Adjust for extreme growth (higher risk)
        if abs(growth_rate) > 50:
            risk_factor += 0.1
            
        # Calculate risk-adjusted score
        return trend_score * (1 - risk_factor)
        
    def _generate_trend_recommendation(self, trend_score: float, 
                                     risk_adjusted: float) -> str:
        if risk_adjusted > 0.8:
            return "HOT_OPPORTUNITY"
        elif risk_adjusted > 0.6:
            return "STRONG_POTENTIAL"
        elif risk_adjusted > 0.4:
            return "MODERATE_INTEREST"
        elif risk_adjusted > 0.2:
            return "LOW_PRIORITY"
        else:
            return "AVOID"
            
    def _predict_peak_timing(self, category: str, 
                           current_seasonality: float) -> Optional[datetime]:
        patterns = self.seasonal_patterns.get(category.lower(), [])
        if not patterns:
            return None
            
        current_month = datetime.now().month - 1
        
        # Find next peak month
        peak_value = max(patterns)
        peak_months = [i for i, v in enumerate(patterns) if v == peak_value]
        
        # Find next occurrence
        for month in peak_months:
            if month >= current_month:
                days_until = (month - current_month) * 30
                return datetime.now() + timedelta(days=days_until)
                
        # Peak is next year
        days_until = (peak_months[0] + 12 - current_month) * 30
        return datetime.now() + timedelta(days=days_until)
        
    async def _get_historical_summary(self, category: str) -> Dict[str, Any]:
        history = self.trend_history.get(category, [])
        if not history:
            return {"status": "no_data"}
            
        recent_history = history[-30:]  # Last 30 data points
        
        values = [h["data"].get("average_price", 0) for h in recent_history]
        
        return {
            "average_price": np.mean(values) if values else 0,
            "price_volatility": np.std(values) if len(values) > 1 else 0,
            "data_points": len(values),
            "trend_direction": "up" if values and values[-1] > values[0] else "down"
        }
        
    async def _analyze_competitor_activity(self, category: str) -> Dict[str, Any]:
        # Simulated competitor analysis
        return {
            "new_sellers": np.random.randint(10, 100),
            "market_concentration": np.random.uniform(0.2, 0.8),
            "average_inventory": np.random.randint(50, 500)
        }
        
    async def _get_market_indicators(self, category: str) -> Dict[str, Any]:
        # Simulated market indicators
        return {
            "search_volume_trend": np.random.uniform(-0.2, 0.3),
            "conversion_rate": np.random.uniform(0.05, 0.15),
            "average_time_to_sell": np.random.randint(3, 30)
        }


class TrendCalculator:
    async def calculate_growth_rate(self, category: str, 
                                  history: Dict[str, List], 
                                  timeframe: str) -> float:
        # Parse timeframe
        days = self._parse_timeframe(timeframe)
        
        # Get historical data
        category_history = history.get(category, [])
        if len(category_history) < 2:
            return 0.0
            
        # Filter by timeframe
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        recent_data = [
            h for h in category_history 
            if h["timestamp"] >= cutoff_date
        ]
        
        if len(recent_data) < 2:
            return 0.0
            
        # Calculate growth
        start_value = recent_data[0]["data"].get("average_price", 0)
        end_value = recent_data[-1]["data"].get("average_price", 0)
        
        if start_value == 0:
            return 0.0
            
        growth_rate = ((end_value - start_value) / start_value) * 100
        return growth_rate
        
    def _parse_timeframe(self, timeframe: str) -> int:
        if timeframe.endswith("d"):
            return int(timeframe[:-1])
        elif timeframe.endswith("w"):
            return int(timeframe[:-1]) * 7
        elif timeframe.endswith("m"):
            return int(timeframe[:-1]) * 30
        else:
            return 30  # Default to 30 days


class SocialSentimentAnalyzer:
    async def get_sentiment_score(self, category: str) -> float:
        # This would integrate with social media APIs
        # For now, returning simulated scores
        
        base_sentiments = {
            "electronics": 0.7,
            "fashion": 0.6,
            "collectibles": 0.8,
            "home_garden": 0.5,
            "toys": 0.75,
            "sports": 0.65
        }
        
        base = base_sentiments.get(category.lower(), 0.5)
        
        # Add some variance
        import random
        variance = random.uniform(-0.1, 0.1)
        
        return max(0, min(1, base + variance))
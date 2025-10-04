"""
Unified AI Controller - Combines Strategic Director + AI Controller
The ultimate brain for your eBay automation
"""
from typing import Dict, List, Any
import asyncio
from decimal import Decimal

class UnifiedAIController:
    """Master controller combining both systems."""
    
    def __init__(self):
        self.agents = {}
        self.vector_store = None
        self.nlp_enabled = True
        self.learning_enabled = True
        
    async def initialize(self):
        """Initialize all 18 agents."""
        print("🚀 Initializing 18-agent army...")
        
        # Initialize core agents (9)
        from agents.core import (
            StrategicDirector, MarketScanner, PriceAnalyst,
            TrendPredictor, PurchaseExecutor, InventoryManager,
            ListingOptimizer, SalesManager, ComplianceOfficer
        )
        
        # Initialize dropship agents (5)
        from agents.dropship import (
            OpportunityScanner, BudgetManager, AutoPurchaser,
            ListingAgent, OrderFulfillment
        )
        
        # Initialize personal agents (4)
        from agents.personal import (
            EmailAutomation, FinancialTracker,
            SmartScanner, PerformanceOptimizer
        )
        
        # Start all agents
        self.agents = {
            # Core eBay arbitrage
            "director": StrategicDirector(),
            "market_scanner": MarketScanner(),
            "price_analyst": PriceAnalyst(),
            "trend_predictor": TrendPredictor(),
            "purchase_executor": PurchaseExecutor(),
            "inventory_manager": InventoryManager(),
            "listing_optimizer": ListingOptimizer(),
            "sales_manager": SalesManager(),
            "compliance_officer": ComplianceOfficer(),
            
            # Dropshipping
            "opportunity_scanner": OpportunityScanner(),
            "budget_manager": BudgetManager(),
            "auto_purchaser": AutoPurchaser(),
            "listing_agent": ListingAgent(),
            "order_fulfillment": OrderFulfillment(),
            
            # Personal automation
            "email_automation": EmailAutomation(),
            "financial_tracker": FinancialTracker(),
            "smart_scanner": SmartScanner(),
            "performance_optimizer": PerformanceOptimizer()
        }
        
        print(f"✅ All {len(self.agents)} agents initialized!")
    
    async def process_command(self, command: str):
        """Process natural language commands."""
        if "scan" in command.lower():
            return await self.scan_all_platforms()
        elif "status" in command.lower():
            return await self.get_system_status()
        elif "profit" in command.lower():
            return await self.get_profit_report()
        else:
            return await self.ai_decide(command)
    
    async def scan_all_platforms(self):
        """Scan all platforms for opportunities."""
        tasks = [
            self.agents["market_scanner"].scan_ebay(),
            self.agents["opportunity_scanner"].scan_aliexpress(),
            self.agents["smart_scanner"].scan_trending()
        ]
        
        results = await asyncio.gather(*tasks)
        return self._analyze_opportunities(results)

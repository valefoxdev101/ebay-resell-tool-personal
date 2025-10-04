import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
import logging
import json
from enum import Enum

from base_agent import BaseAgent, AgentMessage, MessagePriority


class InventoryStatus(Enum):
    AVAILABLE = "available"
    LISTED = "listed"
    SOLD = "sold"
    PENDING = "pending"
    HOLD = "hold"
    RETURNED = "returned"


@dataclass
class InventoryItem:
    sku: str
    item_id: str
    title: str
    category: str
    purchase_price: float
    purchase_date: datetime
    status: InventoryStatus
    location: str
    condition: str
    quantity: int = 1
    listing_id: Optional[str] = None
    sale_price: Optional[float] = None
    sale_date: Optional[datetime] = None
    holding_costs: float = 0.0
    notes: List[str] = field(default_factory=list)
    images: List[str] = field(default_factory=list)


@dataclass
class InventoryMetrics:
    total_items: int
    total_value: float
    average_holding_time: float
    turnover_rate: float
    items_by_status: Dict[str, int]
    items_by_category: Dict[str, int]
    slow_moving_items: List[str]
    reorder_suggestions: List[Dict[str, Any]]


class InventoryManagerAgent(BaseAgent):
    def __init__(self, agent_id: str = "inventory_manager_001"):
        super().__init__(agent_id, "Inventory Manager")
        self.inventory = {}
        self.sku_counter = 1000
        self.storage_calculator = StorageCostCalculator()
        self.turnover_analyzer = TurnoverAnalyzer()
        
    def _register_handlers(self):
        self.register_handler("add_inventory", self.handle_add_inventory)
        self.register_handler("update_inventory", self.handle_update_inventory)
        self.register_handler("get_inventory_metrics", self.handle_get_metrics)
        self.register_handler("check_reorder_points", self.handle_reorder_check)
        self.register_handler("mark_as_sold", self.handle_mark_sold)
        self.register_handler("get_slow_movers", self.handle_slow_movers)
        
    async def process_message(self, message: AgentMessage):
        return await self.handle_message(message)
        
    async def handle_add_inventory(self, message: AgentMessage) -> InventoryItem:
        item_data = message.content
        
        # Generate SKU
        sku = self._generate_sku(item_data.get("category"))
        
        # Create inventory item
        item = InventoryItem(
            sku=sku,
            item_id=item_data.get("item_id"),
            title=item_data.get("title"),
            category=item_data.get("category"),
            purchase_price=item_data.get("purchase_price"),
            purchase_date=datetime.utcnow(),
            status=InventoryStatus.AVAILABLE,
            location=item_data.get("location", "DEFAULT"),
            condition=item_data.get("condition"),
            quantity=item_data.get("quantity", 1),
            images=item_data.get("images", [])
        )
        
        # Store in inventory
        self.inventory[sku] = item
        
        # Calculate initial holding costs
        await self._update_holding_costs(item)
        
        # Log addition
        self.logger.info(f"Added inventory item: {sku} - {item.title}")
        
        # Send confirmation
        await self.send_message(
            recipient=message.sender,
            message_type="inventory_added",
            content={"item": self._serialize_item(item)},
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
        # Check if this affects reorder points
        await self._check_category_reorder(item.category)
        
        return item
        
    async def handle_update_inventory(self, message: AgentMessage):
        sku = message.content.get("sku")
        updates = message.content.get("updates", {})
        
        if sku not in self.inventory:
            await self.send_message(
                recipient=message.sender,
                message_type="inventory_error",
                content={"error": f"SKU {sku} not found"},
                priority=MessagePriority.MEDIUM,
                correlation_id=message.correlation_id
            )
            return
            
        item = self.inventory[sku]
        
        # Apply updates
        for field, value in updates.items():
            if hasattr(item, field):
                if field == "status":
                    value = InventoryStatus(value)
                setattr(item, field, value)
                
        # Update holding costs
        await self._update_holding_costs(item)
        
        # Send confirmation
        await self.send_message(
            recipient=message.sender,
            message_type="inventory_updated",
            content={"item": self._serialize_item(item)},
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
    async def handle_get_metrics(self, message: AgentMessage) -> InventoryMetrics:
        # Calculate metrics
        total_items = len(self.inventory)
        total_value = sum(
            item.purchase_price * item.quantity 
            for item in self.inventory.values()
        )
        
        # Average holding time
        holding_times = []
        for item in self.inventory.values():
            if item.status == InventoryStatus.SOLD and item.sale_date:
                holding_time = (item.sale_date - item.purchase_date).days
                holding_times.append(holding_time)
                
        avg_holding_time = (
            sum(holding_times) / len(holding_times) 
            if holding_times else 0
        )
        
        # Turnover rate
        turnover_rate = await self.turnover_analyzer.calculate_turnover_rate(
            self.inventory
        )
        
        # Items by status
        items_by_status = {}
        for item in self.inventory.values():
            status = item.status.value
            items_by_status[status] = items_by_status.get(status, 0) + 1
            
        # Items by category
        items_by_category = {}
        for item in self.inventory.values():
            category = item.category
            items_by_category[category] = items_by_category.get(category, 0) + 1
            
        # Slow moving items
        slow_movers = await self._identify_slow_movers()
        
        # Reorder suggestions
        reorder_suggestions = await self._generate_reorder_suggestions()
        
        metrics = InventoryMetrics(
            total_items=total_items,
            total_value=total_value,
            average_holding_time=avg_holding_time,
            turnover_rate=turnover_rate,
            items_by_status=items_by_status,
            items_by_category=items_by_category,
            slow_moving_items=slow_movers,
            reorder_suggestions=reorder_suggestions
        )
        
        # Send metrics
        await self.send_message(
            recipient=message.sender,
            message_type="inventory_metrics",
            content={"metrics": metrics.__dict__},
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
        return metrics
        
    async def handle_reorder_check(self, message: AgentMessage):
        category = message.content.get("category")
        
        if category:
            suggestions = await self._check_category_reorder(category)
        else:
            suggestions = await self._generate_reorder_suggestions()
            
        await self.send_message(
            recipient=message.sender,
            message_type="reorder_suggestions",
            content={"suggestions": suggestions},
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
    async def handle_mark_sold(self, message: AgentMessage):
        sku = message.content.get("sku")
        sale_price = message.content.get("sale_price")
        sale_date = message.content.get("sale_date", datetime.utcnow())
        
        if sku not in self.inventory:
            await self.send_message(
                recipient=message.sender,
                message_type="inventory_error",
                content={"error": f"SKU {sku} not found"},
                priority=MessagePriority.HIGH,
                correlation_id=message.correlation_id
            )
            return
            
        item = self.inventory[sku]
        item.status = InventoryStatus.SOLD
        item.sale_price = sale_price
        item.sale_date = sale_date
        
        # Calculate final metrics
        holding_time = (sale_date - item.purchase_date).days
        total_cost = item.purchase_price + item.holding_costs
        profit = sale_price - total_cost
        roi = (profit / total_cost) * 100 if total_cost > 0 else 0
        
        # Log sale
        self.logger.info(
            f"Item sold: {sku} - Profit: ${profit:.2f} - ROI: {roi:.1f}% - Held: {holding_time} days"
        )
        
        # Send confirmation with metrics
        await self.send_message(
            recipient=message.sender,
            message_type="item_sold",
            content={
                "sku": sku,
                "profit": profit,
                "roi": roi,
                "holding_time": holding_time,
                "item": self._serialize_item(item)
            },
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
    async def handle_slow_movers(self, message: AgentMessage):
        threshold_days = message.content.get("threshold_days", 30)
        slow_movers = await self._identify_slow_movers(threshold_days)
        
        detailed_slow_movers = []
        for sku in slow_movers:
            item = self.inventory[sku]
            days_held = (datetime.utcnow() - item.purchase_date).days
            
            detailed_slow_movers.append({
                "sku": sku,
                "title": item.title,
                "days_held": days_held,
                "purchase_price": item.purchase_price,
                "holding_costs": item.holding_costs,
                "total_investment": item.purchase_price + item.holding_costs,
                "suggested_action": self._suggest_action_for_slow_mover(item, days_held)
            })
            
        await self.send_message(
            recipient=message.sender,
            message_type="slow_movers_report",
            content={"slow_movers": detailed_slow_movers},
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
    def _generate_sku(self, category: str) -> str:
        prefix_map = {
            "electronics": "ELEC",
            "fashion": "FASH",
            "collectibles": "COLL",
            "home_garden": "HOME",
            "toys": "TOYS",
            "sports": "SPRT"
        }
        
        prefix = prefix_map.get(category.lower(), "MISC")
        self.sku_counter += 1
        
        return f"{prefix}-{self.sku_counter:06d}"
        
    async def _update_holding_costs(self, item: InventoryItem):
        days_held = (datetime.utcnow() - item.purchase_date).days
        daily_cost = self.storage_calculator.calculate_daily_cost(item)
        item.holding_costs = daily_cost * days_held
        
    async def _identify_slow_movers(self, threshold_days: int = 30) -> List[str]:
        slow_movers = []
        
        for sku, item in self.inventory.items():
            if item.status == InventoryStatus.AVAILABLE:
                days_held = (datetime.utcnow() - item.purchase_date).days
                if days_held > threshold_days:
                    slow_movers.append(sku)
                    
        return slow_movers
        
    async def _generate_reorder_suggestions(self) -> List[Dict[str, Any]]:
        suggestions = []
        
        # Analyze by category
        category_stats = {}
        for item in self.inventory.values():
            if item.category not in category_stats:
                category_stats[item.category] = {
                    "available": 0,
                    "sold": 0,
                    "avg_turnover": 0,
                    "total_profit": 0
                }
                
            stats = category_stats[item.category]
            
            if item.status == InventoryStatus.AVAILABLE:
                stats["available"] += 1
            elif item.status == InventoryStatus.SOLD:
                stats["sold"] += 1
                if item.sale_price:
                    profit = item.sale_price - item.purchase_price - item.holding_costs
                    stats["total_profit"] += profit
                    
        # Generate suggestions based on performance
        for category, stats in category_stats.items():
            if stats["sold"] > 0:
                avg_profit = stats["total_profit"] / stats["sold"]
                
                # Suggest reorder if high profit and low inventory
                if avg_profit > 20 and stats["available"] < 5:
                    suggestions.append({
                        "category": category,
                        "reason": "High profit margin with low inventory",
                        "current_stock": stats["available"],
                        "average_profit": avg_profit,
                        "suggested_quantity": 10
                    })
                    
        return suggestions
        
    async def _check_category_reorder(self, category: str) -> List[Dict[str, Any]]:
        # Check specific category for reorder needs
        available_count = sum(
            1 for item in self.inventory.values()
            if item.category == category and item.status == InventoryStatus.AVAILABLE
        )
        
        # Simple reorder logic
        if available_count < 3:
            return [{
                "category": category,
                "reason": "Low inventory level",
                "current_stock": available_count,
                "suggested_quantity": 5
            }]
            
        return []
        
    def _suggest_action_for_slow_mover(self, item: InventoryItem, days_held: int) -> str:
        if days_held > 60:
            return "LIQUIDATE - Consider deep discount"
        elif days_held > 45:
            return "MARKDOWN - Reduce price by 20%"
        elif days_held > 30:
            return "PROMOTE - Feature in marketing"
        else:
            return "MONITOR - Recently listed"
            
    def _serialize_item(self, item: InventoryItem) -> Dict[str, Any]:
        return {
            "sku": item.sku,
            "item_id": item.item_id,
            "title": item.title,
            "category": item.category,
            "purchase_price": item.purchase_price,
            "purchase_date": item.purchase_date.isoformat(),
            "status": item.status.value,
            "location": item.location,
            "condition": item.condition,
            "quantity": item.quantity,
            "listing_id": item.listing_id,
            "sale_price": item.sale_price,
            "sale_date": item.sale_date.isoformat() if item.sale_date else None,
            "holding_costs": item.holding_costs,
            "notes": item.notes,
            "images": item.images
        }


class StorageCostCalculator:
    def __init__(self):
        self.base_daily_rate = 0.05  # $0.05 per day base
        self.size_multipliers = {
            "small": 1.0,
            "medium": 1.5,
            "large": 2.5,
            "extra_large": 4.0
        }
        
    def calculate_daily_cost(self, item: InventoryItem) -> float:
        # Estimate size based on category
        size_map = {
            "electronics": "medium",
            "fashion": "small",
            "collectibles": "small",
            "home_garden": "large",
            "toys": "medium",
            "sports": "large"
        }
        
        size = size_map.get(item.category.lower(), "medium")
        multiplier = self.size_multipliers.get(size, 1.0)
        
        return self.base_daily_rate * multiplier * item.quantity


class TurnoverAnalyzer:
    async def calculate_turnover_rate(self, inventory: Dict[str, InventoryItem]) -> float:
        # Calculate turnover rate (annualized)
        sold_items = [
            item for item in inventory.values()
            if item.status == InventoryStatus.SOLD and item.sale_date
        ]
        
        if not sold_items:
            return 0.0
            
        # Average time to sell
        total_days = sum(
            (item.sale_date - item.purchase_date).days
            for item in sold_items
        )
        
        avg_days_to_sell = total_days / len(sold_items)
        
        # Annualized turnover
        if avg_days_to_sell > 0:
            return 365 / avg_days_to_sell
        else:
            return 0.0
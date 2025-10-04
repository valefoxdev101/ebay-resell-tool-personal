"""Budget management agent for controlling spending."""
from typing import Dict, Any, Optional
from decimal import Decimal, ROUND_DOWN
from datetime import datetime, timedelta
from dataclasses import dataclass
from loguru import logger

from .base_agent import BaseAgent, AgentMessage, MessagePriority
from ..models import get_database, Order, Product
from ..utils import CredentialManager


@dataclass
class BudgetStatus:
    """Current budget status."""
    total_budget: Decimal
    available_budget: Decimal
    pending_orders: Decimal
    spent_today: Decimal
    spent_this_week: Decimal
    spent_this_month: Decimal
    reserved_for_orders: Decimal


class BudgetManagerAgent(BaseAgent):
    """Manages budget allocation and spending limits."""
    
    def __init__(self):
        super().__init__("budget_manager", "Budget Manager")
        self.total_budget = Decimal("50.00")  # €50 initial budget
        self.daily_limit = Decimal("20.00")
        self.per_item_limit = Decimal("10.00")
        self.reserved_funds = {}  # item_id -> amount
        self.db_session = None
        
    def _register_handlers(self):
        """Register message handlers."""
        self.register_handler("check_budget", self._handle_check_budget)
        self.register_handler("reserve_funds", self._handle_reserve_funds)
        self.register_handler("release_funds", self._handle_release_funds)
        self.register_handler("confirm_purchase", self._handle_confirm_purchase)
        self.register_handler("get_budget_status", self._handle_get_status)
        
    async def initialize(self):
        """Initialize budget from configuration."""
        cm = CredentialManager()
        settings = cm.get_credential('settings')
        
        if settings:
            self.total_budget = Decimal(str(settings.get('initial_budget', 50)))
            self.daily_limit = Decimal(str(settings.get('max_daily_spend', 20)))
            self.per_item_limit = self.daily_limit / 2
            
        # Initialize database session
        _, Session = get_database()
        self.db_session = Session()
        
        self.logger.info(f"Budget manager initialized with €{self.total_budget} budget")
        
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
                    MessagePriority.HIGH,
                    message.correlation_id
                )
                
    async def _handle_check_budget(self, message: AgentMessage) -> Dict[str, Any]:
        """Check if budget is available for a purchase."""
        amount = Decimal(str(message.content.get('amount', 0)))
        item_id = message.content.get('item_id')
        
        status = await self._get_budget_status()
        
        # Check limits
        if amount > self.per_item_limit:
            return {
                'approved': False,
                'reason': f'Exceeds per-item limit of €{self.per_item_limit}'
            }
            
        if amount > status.available_budget:
            return {
                'approved': False,
                'reason': f'Insufficient budget. Available: €{status.available_budget}'
            }
            
        if status.spent_today + amount > self.daily_limit:
            return {
                'approved': False,
                'reason': f'Would exceed daily limit of €{self.daily_limit}'
            }
            
        return {
            'approved': True,
            'available_budget': float(status.available_budget),
            'can_reserve': True
        }
        
    async def _handle_reserve_funds(self, message: AgentMessage) -> Dict[str, Any]:
        """Reserve funds for a potential purchase."""
        amount = Decimal(str(message.content.get('amount', 0)))
        item_id = message.content.get('item_id')
        
        if not item_id:
            return {'success': False, 'error': 'No item_id provided'}
            
        # Check if already reserved
        if item_id in self.reserved_funds:
            return {'success': False, 'error': 'Funds already reserved for this item'}
            
        # Check availability
        status = await self._get_budget_status()
        if amount > status.available_budget:
            return {'success': False, 'error': 'Insufficient available budget'}
            
        # Reserve funds
        self.reserved_funds[item_id] = amount
        
        # Auto-release after 1 hour
        asyncio.create_task(self._auto_release_funds(item_id, 3600))
        
        return {
            'success': True,
            'reserved_amount': float(amount),
            'expires_in': 3600
        }
        
    async def _handle_release_funds(self, message: AgentMessage) -> Dict[str, Any]:
        """Release previously reserved funds."""
        item_id = message.content.get('item_id')
        
        if item_id not in self.reserved_funds:
            return {'success': False, 'error': 'No funds reserved for this item'}
            
        amount = self.reserved_funds.pop(item_id)
        
        return {
            'success': True,
            'released_amount': float(amount)
        }
        
    async def _handle_confirm_purchase(self, message: AgentMessage) -> Dict[str, Any]:
        """Confirm a purchase and update budget."""
        item_id = message.content.get('item_id')
        actual_amount = Decimal(str(message.content.get('amount', 0)))
        order_id = message.content.get('order_id')
        
        # Release reservation if exists
        if item_id in self.reserved_funds:
            self.reserved_funds.pop(item_id)
            
        # Record purchase in database
        if self.db_session and order_id:
            order = self.db_session.query(Order).filter_by(
                aliexpress_order_id=order_id
            ).first()
            if order:
                order.aliexpress_cost = float(actual_amount)
                self.db_session.commit()
                
        # Send notification about spending
        await self.send_message(
            "BROADCAST",
            "budget_update",
            {
                'spent': float(actual_amount),
                'remaining': float(await self._get_available_budget()),
                'item_id': item_id
            }
        )
        
        return {
            'success': True,
            'spent': float(actual_amount),
            'remaining_budget': float(await self._get_available_budget())
        }
        
    async def _handle_get_status(self, message: AgentMessage) -> Dict[str, Any]:
        """Get current budget status."""
        status = await self._get_budget_status()
        
        return {
            'total_budget': float(status.total_budget),
            'available_budget': float(status.available_budget),
            'pending_orders': float(status.pending_orders),
            'spent_today': float(status.spent_today),
            'spent_this_week': float(status.spent_this_week),
            'spent_this_month': float(status.spent_this_month),
            'reserved_funds': float(status.reserved_for_orders),
            'daily_limit': float(self.daily_limit),
            'per_item_limit': float(self.per_item_limit)
        }
        
    async def _get_budget_status(self) -> BudgetStatus:
        """Calculate current budget status."""
        now = datetime.utcnow()
        
        # Calculate spent amounts from database
        spent_today = Decimal("0")
        spent_week = Decimal("0")
        spent_month = Decimal("0")
        pending = Decimal("0")
        
        if self.db_session:
            # Today's spending
            today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            today_orders = self.db_session.query(Order).filter(
                Order.aliexpress_order_date >= today_start,
                Order.aliexpress_cost > 0
            ).all()
            spent_today = sum(Decimal(str(o.aliexpress_cost)) for o in today_orders)
            
            # Week's spending
            week_start = now - timedelta(days=now.weekday())
            week_orders = self.db_session.query(Order).filter(
                Order.aliexpress_order_date >= week_start,
                Order.aliexpress_cost > 0
            ).all()
            spent_week = sum(Decimal(str(o.aliexpress_cost)) for o in week_orders)
            
            # Month's spending
            month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            month_orders = self.db_session.query(Order).filter(
                Order.aliexpress_order_date >= month_start,
                Order.aliexpress_cost > 0
            ).all()
            spent_month = sum(Decimal(str(o.aliexpress_cost)) for o in month_orders)
            
            # Pending orders
            pending_orders = self.db_session.query(Order).filter(
                Order.status == 'pending',
                Order.aliexpress_cost > 0
            ).all()
            pending = sum(Decimal(str(o.aliexpress_cost)) for o in pending_orders)
            
        # Calculate reserved
        reserved = sum(self.reserved_funds.values())
        
        # Available = total - spent_month - reserved - pending
        available = self.total_budget - spent_month - reserved - pending
        available = max(Decimal("0"), available)
        
        return BudgetStatus(
            total_budget=self.total_budget,
            available_budget=available,
            pending_orders=pending,
            spent_today=spent_today,
            spent_this_week=spent_week,
            spent_this_month=spent_month,
            reserved_for_orders=reserved
        )
        
    async def _get_available_budget(self) -> Decimal:
        """Get currently available budget."""
        status = await self._get_budget_status()
        return status.available_budget
        
    async def _auto_release_funds(self, item_id: str, delay: int):
        """Automatically release funds after delay."""
        await asyncio.sleep(delay)
        if item_id in self.reserved_funds:
            self.reserved_funds.pop(item_id)
            self.logger.info(f"Auto-released funds for item {item_id}")
            
    def add_budget(self, amount: Decimal):
        """Add funds to the budget."""
        self.total_budget += amount
        self.logger.info(f"Added €{amount} to budget. New total: €{self.total_budget}")
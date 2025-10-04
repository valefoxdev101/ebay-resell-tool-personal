import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
import logging
from enum import Enum

from base_agent import BaseAgent, AgentMessage, MessagePriority


class PurchaseStrategy(Enum):
    BUY_IT_NOW = "buy_it_now"
    AUCTION_SNIPE = "auction_snipe"
    BEST_OFFER = "best_offer"
    AUCTION_INCREMENTAL = "auction_incremental"


@dataclass
class PurchaseOrder:
    order_id: str
    item_id: str
    strategy: PurchaseStrategy
    max_price: float
    current_price: float
    status: str
    created_at: datetime
    executed_at: Optional[datetime] = None
    final_price: Optional[float] = None
    tracking_info: Optional[Dict[str, Any]] = None


class PurchaseExecutorAgent(BaseAgent):
    def __init__(self, agent_id: str = "purchase_executor_001"):
        super().__init__(agent_id, "Purchase Executor")
        self.active_orders = {}
        self.completed_orders = {}
        self.bidding_engine = BiddingEngine()
        self.payment_processor = PaymentProcessor()
        
    def _register_handlers(self):
        self.register_handler("execute_purchase", self.handle_purchase_execution)
        self.register_handler("cancel_order", self.handle_order_cancellation)
        self.register_handler("check_order_status", self.handle_status_check)
        self.register_handler("bulk_purchase", self.handle_bulk_purchase)
        
    async def process_message(self, message: AgentMessage):
        return await self.handle_message(message)
        
    async def handle_purchase_execution(self, message: AgentMessage) -> PurchaseOrder:
        purchase_request = message.content
        
        # Create purchase order
        order = PurchaseOrder(
            order_id=self._generate_order_id(),
            item_id=purchase_request.get("item_id"),
            strategy=self._determine_strategy(purchase_request),
            max_price=purchase_request.get("max_price"),
            current_price=purchase_request.get("current_price"),
            status="pending",
            created_at=datetime.utcnow()
        )
        
        # Store order
        self.active_orders[order.order_id] = order
        
        # Execute based on strategy
        try:
            if order.strategy == PurchaseStrategy.BUY_IT_NOW:
                result = await self._execute_buy_it_now(order, purchase_request)
            elif order.strategy == PurchaseStrategy.AUCTION_SNIPE:
                result = await self._execute_auction_snipe(order, purchase_request)
            elif order.strategy == PurchaseStrategy.BEST_OFFER:
                result = await self._execute_best_offer(order, purchase_request)
            else:
                result = await self._execute_incremental_bid(order, purchase_request)
                
            # Update order status
            if result["success"]:
                order.status = "completed"
                order.executed_at = datetime.utcnow()
                order.final_price = result["final_price"]
                order.tracking_info = result.get("tracking_info")
                
                # Move to completed
                self.completed_orders[order.order_id] = order
                del self.active_orders[order.order_id]
                
                # Process payment
                payment_result = await self.payment_processor.process_payment(
                    order, purchase_request.get("payment_method")
                )
                
                if not payment_result["success"]:
                    order.status = "payment_failed"
                    raise Exception(f"Payment failed: {payment_result['error']}")
                    
            else:
                order.status = "failed"
                
        except Exception as e:
            self.logger.error(f"Purchase execution failed: {e}")
            order.status = "error"
            
        # Send response
        await self.send_message(
            recipient=message.sender,
            message_type="purchase_complete",
            content={"order": order.__dict__},
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
        return order
        
    async def handle_order_cancellation(self, message: AgentMessage):
        order_id = message.content.get("order_id")
        
        if order_id in self.active_orders:
            order = self.active_orders[order_id]
            
            # Attempt to cancel based on strategy
            if order.strategy in [PurchaseStrategy.AUCTION_SNIPE, 
                                PurchaseStrategy.AUCTION_INCREMENTAL]:
                # Cancel scheduled bids
                await self.bidding_engine.cancel_bid(order.item_id)
                
            order.status = "cancelled"
            del self.active_orders[order_id]
            
            await self.send_message(
                recipient=message.sender,
                message_type="order_cancelled",
                content={"order_id": order_id, "status": "cancelled"},
                priority=MessagePriority.HIGH,
                correlation_id=message.correlation_id
            )
        else:
            await self.send_message(
                recipient=message.sender,
                message_type="cancellation_failed",
                content={"order_id": order_id, "error": "Order not found or already completed"},
                priority=MessagePriority.HIGH,
                correlation_id=message.correlation_id
            )
            
    async def handle_status_check(self, message: AgentMessage):
        order_id = message.content.get("order_id")
        
        order = None
        if order_id in self.active_orders:
            order = self.active_orders[order_id]
        elif order_id in self.completed_orders:
            order = self.completed_orders[order_id]
            
        if order:
            await self.send_message(
                recipient=message.sender,
                message_type="order_status",
                content={"order": order.__dict__},
                priority=MessagePriority.MEDIUM,
                correlation_id=message.correlation_id
            )
        else:
            await self.send_message(
                recipient=message.sender,
                message_type="order_not_found",
                content={"order_id": order_id},
                priority=MessagePriority.MEDIUM,
                correlation_id=message.correlation_id
            )
            
    async def handle_bulk_purchase(self, message: AgentMessage):
        purchase_requests = message.content.get("purchases", [])
        results = []
        
        for request in purchase_requests:
            purchase_message = AgentMessage(
                sender=message.sender,
                recipient=self.agent_id,
                message_type="execute_purchase",
                content=request,
                priority=MessagePriority.HIGH,
                timestamp=datetime.utcnow()
            )
            
            order = await self.handle_purchase_execution(purchase_message)
            results.append(order)
            
        await self.send_message(
            recipient=message.sender,
            message_type="bulk_purchase_complete",
            content={"orders": [o.__dict__ for o in results]},
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
    def _generate_order_id(self) -> str:
        import uuid
        return f"ORD-{datetime.utcnow().strftime('%Y%m%d')}-{str(uuid.uuid4())[:8]}"
        
    def _determine_strategy(self, purchase_request: Dict[str, Any]) -> PurchaseStrategy:
        listing_type = purchase_request.get("listing_type", "buy_it_now")
        time_remaining = purchase_request.get("time_remaining_hours", 0)
        has_best_offer = purchase_request.get("best_offer_enabled", False)
        
        if listing_type == "buy_it_now":
            return PurchaseStrategy.BUY_IT_NOW
        elif listing_type == "auction":
            if time_remaining < 1:  # Less than 1 hour
                return PurchaseStrategy.AUCTION_SNIPE
            else:
                return PurchaseStrategy.AUCTION_INCREMENTAL
        elif has_best_offer:
            return PurchaseStrategy.BEST_OFFER
        else:
            return PurchaseStrategy.BUY_IT_NOW
            
    async def _execute_buy_it_now(self, order: PurchaseOrder, 
                                 request: Dict[str, Any]) -> Dict[str, Any]:
        # Immediate purchase
        if order.current_price <= order.max_price:
            # Simulate API call to eBay
            await asyncio.sleep(0.5)  # Simulate network delay
            
            return {
                "success": True,
                "final_price": order.current_price,
                "tracking_info": {
                    "confirmation_number": self._generate_confirmation_number(),
                    "estimated_delivery": (datetime.utcnow() + timedelta(days=5)).isoformat()
                }
            }
        else:
            return {
                "success": False,
                "error": "Current price exceeds maximum price"
            }
            
    async def _execute_auction_snipe(self, order: PurchaseOrder, 
                                   request: Dict[str, Any]) -> Dict[str, Any]:
        # Schedule bid for last seconds
        auction_end = datetime.fromisoformat(request.get("auction_end_time"))
        snipe_time = auction_end - timedelta(seconds=5)  # 5 seconds before end
        
        # Wait until snipe time
        wait_seconds = (snipe_time - datetime.utcnow()).total_seconds()
        if wait_seconds > 0:
            await asyncio.sleep(wait_seconds)
            
        # Place bid
        bid_result = await self.bidding_engine.place_bid(
            order.item_id, order.max_price
        )
        
        if bid_result["success"]:
            return {
                "success": True,
                "final_price": bid_result["winning_bid"],
                "tracking_info": {
                    "bid_id": bid_result["bid_id"],
                    "confirmation_number": self._generate_confirmation_number()
                }
            }
        else:
            return {
                "success": False,
                "error": bid_result.get("error", "Bid failed")
            }
            
    async def _execute_best_offer(self, order: PurchaseOrder, 
                                request: Dict[str, Any]) -> Dict[str, Any]:
        # Calculate offer price (start at 80% of asking)
        offer_price = order.current_price * 0.8
        max_attempts = 3
        
        for attempt in range(max_attempts):
            if offer_price > order.max_price:
                return {
                    "success": False,
                    "error": "Cannot make offer within budget"
                }
                
            # Simulate offer submission
            await asyncio.sleep(1)
            
            # Simulate response (random for demo)
            import random
            if random.random() > 0.5:  # 50% acceptance rate
                return {
                    "success": True,
                    "final_price": offer_price,
                    "tracking_info": {
                        "offer_id": f"OFFER-{self._generate_confirmation_number()}",
                        "attempts": attempt + 1
                    }
                }
            else:
                # Increase offer by 5%
                offer_price *= 1.05
                
        return {
            "success": False,
            "error": "All offers rejected"
        }
        
    async def _execute_incremental_bid(self, order: PurchaseOrder, 
                                     request: Dict[str, Any]) -> Dict[str, Any]:
        # Place initial bid
        current_bid = order.current_price
        bid_increment = request.get("bid_increment", 1.0)
        
        while current_bid < order.max_price:
            bid_amount = min(current_bid + bid_increment, order.max_price)
            
            bid_result = await self.bidding_engine.place_bid(
                order.item_id, bid_amount
            )
            
            if bid_result["success"]:
                if bid_result["is_winning"]:
                    return {
                        "success": True,
                        "final_price": bid_amount,
                        "tracking_info": {
                            "bid_id": bid_result["bid_id"],
                            "total_bids": bid_result.get("total_bids", 1)
                        }
                    }
                else:
                    current_bid = bid_result["current_high_bid"]
            else:
                break
                
        return {
            "success": False,
            "error": "Outbid and max price reached"
        }
        
    def _generate_confirmation_number(self) -> str:
        import random
        import string
        return ''.join(random.choices(string.ascii_uppercase + string.digits, k=10))


class BiddingEngine:
    def __init__(self):
        self.active_bids = {}
        
    async def place_bid(self, item_id: str, bid_amount: float) -> Dict[str, Any]:
        # Simulate eBay API call
        await asyncio.sleep(0.3)
        
        import random
        
        # Simulate bid outcome
        is_winning = random.random() > 0.4  # 60% chance of being outbid
        current_high = bid_amount + random.uniform(0, 10) if not is_winning else bid_amount
        
        bid_id = f"BID-{datetime.utcnow().timestamp()}"
        
        self.active_bids[item_id] = {
            "bid_id": bid_id,
            "amount": bid_amount,
            "is_winning": is_winning,
            "timestamp": datetime.utcnow()
        }
        
        return {
            "success": True,
            "bid_id": bid_id,
            "is_winning": is_winning,
            "current_high_bid": current_high,
            "winning_bid": bid_amount if is_winning else None
        }
        
    async def cancel_bid(self, item_id: str) -> bool:
        if item_id in self.active_bids:
            del self.active_bids[item_id]
            return True
        return False


class PaymentProcessor:
    async def process_payment(self, order: PurchaseOrder, 
                            payment_method: Dict[str, Any]) -> Dict[str, Any]:
        # Simulate payment processing
        await asyncio.sleep(1)
        
        # Validate payment method
        if not payment_method:
            return {
                "success": False,
                "error": "No payment method provided"
            }
            
        # Process payment (simulated)
        import random
        if random.random() > 0.05:  # 95% success rate
            return {
                "success": True,
                "transaction_id": f"TXN-{datetime.utcnow().timestamp()}",
                "payment_method": payment_method.get("type", "unknown"),
                "amount": order.final_price
            }
        else:
            return {
                "success": False,
                "error": "Payment declined"
            }
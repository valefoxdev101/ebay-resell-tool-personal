import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
import logging
from enum import Enum

from base_agent import BaseAgent, AgentMessage, MessagePriority


class OrderStatus(Enum):
    PENDING_PAYMENT = "pending_payment"
    PAID = "paid"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    RETURNED = "returned"
    CANCELLED = "cancelled"


@dataclass
class SalesOrder:
    order_id: str
    sku: str
    buyer_id: str
    sale_price: float
    status: OrderStatus
    created_at: datetime
    payment_received_at: Optional[datetime] = None
    shipped_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    tracking_number: Optional[str] = None
    buyer_messages: List[Dict[str, Any]] = field(default_factory=list)
    feedback_left: bool = False
    feedback_received: Optional[str] = None


@dataclass
class PriceAdjustment:
    sku: str
    current_price: float
    new_price: float
    reason: str
    percentage_change: float
    expected_impact: str


class SalesManagerAgent(BaseAgent):
    def __init__(self, agent_id: str = "sales_manager_001"):
        super().__init__(agent_id, "Sales Manager")
        self.active_orders = {}
        self.completed_orders = {}
        self.pricing_engine = DynamicPricingEngine()
        self.shipping_coordinator = ShippingCoordinator()
        self.customer_service = CustomerServiceHandler()
        self.feedback_manager = FeedbackManager()
        
    def _register_handlers(self):
        self.register_handler("process_sale", self.handle_sale_processing)
        self.register_handler("adjust_prices", self.handle_price_adjustment)
        self.register_handler("ship_order", self.handle_shipping)
        self.register_handler("handle_inquiry", self.handle_customer_inquiry)
        self.register_handler("manage_feedback", self.handle_feedback)
        self.register_handler("sales_report", self.handle_sales_report)
        
    async def process_message(self, message: AgentMessage):
        return await self.handle_message(message)
        
    async def handle_sale_processing(self, message: AgentMessage) -> SalesOrder:
        sale_data = message.content
        
        # Create sales order
        order = SalesOrder(
            order_id=self._generate_order_id(),
            sku=sale_data.get("sku"),
            buyer_id=sale_data.get("buyer_id"),
            sale_price=sale_data.get("sale_price"),
            status=OrderStatus.PENDING_PAYMENT,
            created_at=datetime.utcnow()
        )
        
        # Store order
        self.active_orders[order.order_id] = order
        
        # Monitor payment
        asyncio.create_task(self._monitor_payment(order))
        
        # Send order confirmation
        await self.customer_service.send_order_confirmation(order)
        
        # Notify inventory to mark as sold
        await self.send_message(
            recipient="inventory_manager_001",
            message_type="mark_as_sold",
            content={
                "sku": order.sku,
                "sale_price": order.sale_price,
                "sale_date": order.created_at
            },
            priority=MessagePriority.HIGH
        )
        
        # Send response
        await self.send_message(
            recipient=message.sender,
            message_type="sale_processed",
            content={"order": self._serialize_order(order)},
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
        return order
        
    async def handle_price_adjustment(self, message: AgentMessage):
        adjustment_request = message.content
        strategy = adjustment_request.get("strategy", "gradual")
        target_items = adjustment_request.get("items", [])
        
        adjustments = []
        
        for item in target_items:
            sku = item.get("sku")
            current_price = item.get("current_price")
            days_listed = item.get("days_listed")
            
            # Calculate new price
            adjustment = await self.pricing_engine.calculate_adjustment(
                sku, current_price, days_listed, strategy
            )
            
            if adjustment.percentage_change != 0:
                adjustments.append(adjustment)
                
                # Apply adjustment
                await self._apply_price_adjustment(adjustment)
                
        # Send results
        await self.send_message(
            recipient=message.sender,
            message_type="prices_adjusted",
            content={
                "adjustments": [self._serialize_adjustment(a) for a in adjustments],
                "total_adjusted": len(adjustments)
            },
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
    async def handle_shipping(self, message: AgentMessage):
        order_id = message.content.get("order_id")
        shipping_method = message.content.get("shipping_method")
        
        if order_id not in self.active_orders:
            await self.send_message(
                recipient=message.sender,
                message_type="shipping_error",
                content={"error": f"Order {order_id} not found"},
                priority=MessagePriority.HIGH,
                correlation_id=message.correlation_id
            )
            return
            
        order = self.active_orders[order_id]
        
        if order.status != OrderStatus.PAID:
            await self.send_message(
                recipient=message.sender,
                message_type="shipping_error",
                content={"error": "Order not yet paid"},
                priority=MessagePriority.HIGH,
                correlation_id=message.correlation_id
            )
            return
            
        # Process shipping
        shipping_result = await self.shipping_coordinator.arrange_shipping(
            order, shipping_method
        )
        
        if shipping_result["success"]:
            order.status = OrderStatus.SHIPPED
            order.shipped_at = datetime.utcnow()
            order.tracking_number = shipping_result["tracking_number"]
            
            # Send tracking to buyer
            await self.customer_service.send_tracking_info(order)
            
            # Schedule delivery monitoring
            asyncio.create_task(self._monitor_delivery(order))
            
            await self.send_message(
                recipient=message.sender,
                message_type="order_shipped",
                content={
                    "order_id": order_id,
                    "tracking_number": order.tracking_number,
                    "carrier": shipping_result["carrier"]
                },
                priority=MessagePriority.HIGH,
                correlation_id=message.correlation_id
            )
        else:
            await self.send_message(
                recipient=message.sender,
                message_type="shipping_error", 
                content={"error": shipping_result["error"]},
                priority=MessagePriority.HIGH,
                correlation_id=message.correlation_id
            )
            
    async def handle_customer_inquiry(self, message: AgentMessage):
        inquiry = message.content
        order_id = inquiry.get("order_id")
        inquiry_type = inquiry.get("type")
        inquiry_content = inquiry.get("content")
        
        if order_id not in self.active_orders and order_id not in self.completed_orders:
            response = "Order not found. Please verify the order number."
        else:
            order = self.active_orders.get(order_id) or self.completed_orders.get(order_id)
            
            # Generate appropriate response
            response = await self.customer_service.generate_response(
                order, inquiry_type, inquiry_content
            )
            
            # Log communication
            order.buyer_messages.append({
                "timestamp": datetime.utcnow(),
                "type": inquiry_type,
                "inquiry": inquiry_content,
                "response": response
            })
            
        await self.send_message(
            recipient=message.sender,
            message_type="inquiry_response",
            content={
                "order_id": order_id,
                "response": response,
                "suggested_actions": self.customer_service.suggest_actions(inquiry_type)
            },
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
    async def handle_feedback(self, message: AgentMessage):
        feedback_action = message.content.get("action")
        
        if feedback_action == "leave_feedback":
            orders_to_feedback = await self.feedback_manager.get_pending_feedback(
                self.completed_orders
            )
            
            feedback_left = 0
            for order in orders_to_feedback:
                success = await self.feedback_manager.leave_feedback(order)
                if success:
                    order.feedback_left = True
                    feedback_left += 1
                    
            await self.send_message(
                recipient=message.sender,
                message_type="feedback_complete",
                content={
                    "feedback_left": feedback_left,
                    "pending": len(orders_to_feedback) - feedback_left
                },
                priority=MessagePriority.LOW,
                correlation_id=message.correlation_id
            )
            
        elif feedback_action == "check_received":
            feedback_stats = await self.feedback_manager.check_received_feedback(
                self.completed_orders
            )
            
            await self.send_message(
                recipient=message.sender,
                message_type="feedback_stats",
                content=feedback_stats,
                priority=MessagePriority.LOW,
                correlation_id=message.correlation_id
            )
            
    async def handle_sales_report(self, message: AgentMessage):
        timeframe = message.content.get("timeframe", "daily")
        
        # Generate report
        report = await self._generate_sales_report(timeframe)
        
        await self.send_message(
            recipient=message.sender,
            message_type="sales_report",
            content={"report": report},
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
    async def _monitor_payment(self, order: SalesOrder):
        # Monitor for payment confirmation
        max_wait = timedelta(hours=48)
        check_interval = 300  # 5 minutes
        
        start_time = datetime.utcnow()
        
        while order.status == OrderStatus.PENDING_PAYMENT:
            await asyncio.sleep(check_interval)
            
            # Check payment status (simulated)
            if await self._check_payment_received(order):
                order.status = OrderStatus.PAID
                order.payment_received_at = datetime.utcnow()
                
                # Notify for shipping
                await self.send_message(
                    recipient="strategic_director_001",
                    message_type="payment_received",
                    content={"order": self._serialize_order(order)},
                    priority=MessagePriority.HIGH
                )
                break
                
            if datetime.utcnow() - start_time > max_wait:
                # Cancel order
                order.status = OrderStatus.CANCELLED
                self.logger.warning(f"Order {order.order_id} cancelled - payment timeout")
                break
                
    async def _monitor_delivery(self, order: SalesOrder):
        # Monitor delivery status
        while order.status == OrderStatus.SHIPPED:
            await asyncio.sleep(3600)  # Check hourly
            
            delivery_status = await self.shipping_coordinator.check_delivery_status(
                order.tracking_number
            )
            
            if delivery_status == "delivered":
                order.status = OrderStatus.DELIVERED
                order.delivered_at = datetime.utcnow()
                
                # Move to completed
                self.completed_orders[order.order_id] = order
                del self.active_orders[order.order_id]
                
                # Schedule feedback
                asyncio.create_task(self._schedule_feedback(order))
                break
                
    async def _schedule_feedback(self, order: SalesOrder):
        # Wait 24 hours after delivery to leave feedback
        await asyncio.sleep(86400)
        
        if not order.feedback_left:
            await self.feedback_manager.leave_feedback(order)
            order.feedback_left = True
            
    async def _apply_price_adjustment(self, adjustment: PriceAdjustment):
        # Apply price change to listing
        # This would integrate with eBay API
        self.logger.info(
            f"Adjusted price for {adjustment.sku}: "
            f"${adjustment.current_price:.2f} -> ${adjustment.new_price:.2f} "
            f"({adjustment.percentage_change:+.1f}%)"
        )
        
    async def _check_payment_received(self, order: SalesOrder) -> bool:
        # Simulate payment check
        import random
        return random.random() > 0.1  # 90% payment rate
        
    async def _generate_sales_report(self, timeframe: str) -> Dict[str, Any]:
        # Calculate timeframe
        if timeframe == "daily":
            start_date = datetime.utcnow() - timedelta(days=1)
        elif timeframe == "weekly":
            start_date = datetime.utcnow() - timedelta(days=7)
        else:
            start_date = datetime.utcnow() - timedelta(days=30)
            
        # Analyze orders
        orders_in_period = []
        for order in list(self.active_orders.values()) + list(self.completed_orders.values()):
            if order.created_at >= start_date:
                orders_in_period.append(order)
                
        # Calculate metrics
        total_sales = sum(o.sale_price for o in orders_in_period)
        total_orders = len(orders_in_period)
        avg_order_value = total_sales / total_orders if total_orders > 0 else 0
        
        # Status breakdown
        status_counts = {}
        for order in orders_in_period:
            status = order.status.value
            status_counts[status] = status_counts.get(status, 0) + 1
            
        return {
            "timeframe": timeframe,
            "total_sales": total_sales,
            "total_orders": total_orders,
            "average_order_value": avg_order_value,
            "status_breakdown": status_counts,
            "conversion_rate": status_counts.get("delivered", 0) / total_orders if total_orders > 0 else 0
        }
        
    def _generate_order_id(self) -> str:
        import uuid
        return f"SALE-{datetime.utcnow().strftime('%Y%m%d')}-{str(uuid.uuid4())[:8]}"
        
    def _serialize_order(self, order: SalesOrder) -> Dict[str, Any]:
        return {
            "order_id": order.order_id,
            "sku": order.sku,
            "buyer_id": order.buyer_id,
            "sale_price": order.sale_price,
            "status": order.status.value,
            "created_at": order.created_at.isoformat(),
            "payment_received_at": order.payment_received_at.isoformat() if order.payment_received_at else None,
            "shipped_at": order.shipped_at.isoformat() if order.shipped_at else None,
            "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
            "tracking_number": order.tracking_number,
            "feedback_left": order.feedback_left,
            "feedback_received": order.feedback_received
        }
        
    def _serialize_adjustment(self, adjustment: PriceAdjustment) -> Dict[str, Any]:
        return {
            "sku": adjustment.sku,
            "current_price": adjustment.current_price,
            "new_price": adjustment.new_price,
            "reason": adjustment.reason,
            "percentage_change": adjustment.percentage_change,
            "expected_impact": adjustment.expected_impact
        }


class DynamicPricingEngine:
    async def calculate_adjustment(self, sku: str, current_price: float,
                                 days_listed: int, strategy: str) -> PriceAdjustment:
        # Price adjustment strategies
        if strategy == "aggressive":
            if days_listed > 14:
                percentage = -15.0
                reason = "Aggressive markdown - slow moving"
            elif days_listed > 7:
                percentage = -10.0
                reason = "Aggressive markdown - week old"
            else:
                percentage = 0.0
                reason = "No adjustment - recently listed"
        else:  # gradual
            if days_listed > 30:
                percentage = -20.0
                reason = "Deep discount - over 30 days"
            elif days_listed > 21:
                percentage = -10.0
                reason = "Gradual markdown - 3 weeks"
            elif days_listed > 14:
                percentage = -5.0
                reason = "Gradual markdown - 2 weeks"
            else:
                percentage = 0.0
                reason = "No adjustment - hold price"
                
        new_price = current_price * (1 + percentage / 100)
        
        # Determine expected impact
        if percentage < -10:
            expected_impact = "High - Should increase views and sales"
        elif percentage < -5:
            expected_impact = "Moderate - May boost interest"
        else:
            expected_impact = "Low - Maintaining current strategy"
            
        return PriceAdjustment(
            sku=sku,
            current_price=current_price,
            new_price=new_price,
            reason=reason,
            percentage_change=percentage,
            expected_impact=expected_impact
        )


class ShippingCoordinator:
    async def arrange_shipping(self, order: SalesOrder, 
                             shipping_method: str) -> Dict[str, Any]:
        # Calculate shipping details
        carriers = {
            "economy": "USPS",
            "standard": "UPS",
            "express": "FedEx"
        }
        
        carrier = carriers.get(shipping_method, "USPS")
        
        # Generate tracking (simulated)
        import random
        tracking = f"{carrier}-{random.randint(1000000000, 9999999999)}"
        
        return {
            "success": True,
            "carrier": carrier,
            "tracking_number": tracking,
            "estimated_delivery": (datetime.utcnow() + timedelta(days=3)).isoformat()
        }
        
    async def check_delivery_status(self, tracking_number: str) -> str:
        # Simulate delivery check
        import random
        if random.random() > 0.2:  # 80% delivered
            return "delivered"
        else:
            return "in_transit"


class CustomerServiceHandler:
    async def send_order_confirmation(self, order: SalesOrder):
        # Send order confirmation email
        self.logger.info(f"Order confirmation sent for {order.order_id}")
        
    async def send_tracking_info(self, order: SalesOrder):
        # Send tracking information
        self.logger.info(f"Tracking info sent for {order.order_id}: {order.tracking_number}")
        
    async def generate_response(self, order: SalesOrder, 
                              inquiry_type: str, 
                              content: str) -> str:
        responses = {
            "shipping_status": f"Your order is currently {order.status.value}. "
                             f"Tracking: {order.tracking_number or 'Not yet available'}",
            "return_request": "We accept returns within 30 days. Please ship the item back "
                            "in its original condition for a full refund.",
            "general": "Thank you for your inquiry. We'll respond within 24 hours."
        }
        
        return responses.get(inquiry_type, responses["general"])
        
    def suggest_actions(self, inquiry_type: str) -> List[str]:
        suggestions = {
            "shipping_status": ["Provide tracking update", "Offer expedited shipping"],
            "return_request": ["Process return", "Offer partial refund", "Investigate issue"],
            "general": ["Send personalized response", "Check order details"]
        }
        
        return suggestions.get(inquiry_type, [])


class FeedbackManager:
    async def get_pending_feedback(self, completed_orders: Dict[str, SalesOrder]) -> List[SalesOrder]:
        pending = []
        for order in completed_orders.values():
            if not order.feedback_left and order.status == OrderStatus.DELIVERED:
                days_since_delivery = (datetime.utcnow() - order.delivered_at).days
                if days_since_delivery >= 1:  # Wait at least 1 day
                    pending.append(order)
        return pending
        
    async def leave_feedback(self, order: SalesOrder) -> bool:
        # Leave positive feedback
        feedback_templates = [
            "Great buyer! Fast payment, smooth transaction. A+++",
            "Excellent buyer, quick payment. Thank you!",
            "Perfect transaction, highly recommended buyer!",
            "Smooth and easy transaction. Thanks!"
        ]
        
        import random
        feedback = random.choice(feedback_templates)
        
        # Simulate API call
        await asyncio.sleep(0.5)
        
        self.logger.info(f"Feedback left for order {order.order_id}: {feedback}")
        return True
        
    async def check_received_feedback(self, completed_orders: Dict[str, SalesOrder]) -> Dict[str, Any]:
        positive = 0
        neutral = 0
        negative = 0
        
        for order in completed_orders.values():
            if order.feedback_received:
                if "positive" in order.feedback_received.lower():
                    positive += 1
                elif "neutral" in order.feedback_received.lower():
                    neutral += 1
                else:
                    negative += 1
                    
        total = positive + neutral + negative
        
        return {
            "total_feedback": total,
            "positive": positive,
            "neutral": neutral,
            "negative": negative,
            "positive_percentage": (positive / total * 100) if total > 0 else 0
        }
        
    logger = logging.getLogger(__name__)
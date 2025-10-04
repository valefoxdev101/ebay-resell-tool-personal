import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum
import logging

from base_agent import BaseAgent, AgentMessage, MessagePriority
from security.credential_manager import get_credential_manager, PersonalConfig
from integrations.ebay_payments import EbayPaymentsIntegration
from utils.ebay_api import EbayAPI
from database.connection import DatabaseSession
from database.models import Item


class PurchaseDecision(Enum):
    AUTO_APPROVED = "auto_approved"
    PENDING_APPROVAL = "pending_approval"
    REJECTED = "rejected"
    BUDGET_EXCEEDED = "budget_exceeded"
    INSUFFICIENT_FUNDS = "insufficient_funds"


@dataclass 
class PurchaseRequest:
    item_id: str
    title: str
    price: float
    shipping: float
    total_cost: float
    roi_estimate: float
    confidence_score: float
    decision: PurchaseDecision
    reason: str
    opportunity_data: Dict[str, Any]


class AutoPurchaserAgent(BaseAgent):
    """
    Automated purchasing agent with built-in safeguards and approval workflows.
    """
    
    def __init__(self, agent_id: str = "auto_purchaser_001"):
        super().__init__(agent_id, "Auto Purchaser")
        self.cred_manager = get_credential_manager()
        self.config = PersonalConfig(self.cred_manager)
        self.payments = EbayPaymentsIntegration()
        self.ebay_api = None
        
        # Daily tracking
        self.daily_spent = 0.0
        self.daily_purchases = []
        self.last_reset = datetime.utcnow().date()
        
        # Pending approvals
        self.pending_approvals = {}
        
        # Load configuration
        self._load_purchase_rules()
        
    def _register_handlers(self):
        self.register_handler("purchase_opportunity", self.handle_purchase_request)
        self.register_handler("purchase_decision", self.handle_purchase_decision)
        self.register_handler("get_purchase_status", self.handle_status_request)
        self.register_handler("preference_update", self.handle_preference_update)
        self.register_handler("emergency_stop", self.handle_emergency_stop)
        self.register_handler("daily_summary", self.handle_daily_summary)
        
    async def process_message(self, message: AgentMessage):
        return await self.handle_message(message)
        
    def _load_purchase_rules(self):
        """Load purchase rules from configuration."""
        self.rules = {
            "daily_limit": self.config.get("max_daily_spend", 500),
            "per_item_limit": self.config.get("max_item_price", 500),
            "auto_approve_under": self.config.get("auto_approve_under", 50),
            "min_balance": self.config.get("bank_minimum_balance", 1000),
            "min_roi": self.config.get("min_profit_margin", 0.35),
            "min_confidence": self.config.get("min_purchase_confidence", 0.7),
            "vacation_mode": self.config.get("vacation_mode", False),
            "require_approval_categories": self.config.get("require_approval_categories", []),
            "blacklist_sellers": self.config.get("blacklist_sellers", []),
            "max_daily_items": self.config.get("max_daily_purchases", 20)
        }
        
    def _reset_daily_tracking(self):
        """Reset daily spending tracking if new day."""
        today = datetime.utcnow().date()
        if today > self.last_reset:
            self.daily_spent = 0.0
            self.daily_purchases = []
            self.last_reset = today
            self.logger.info(f"Daily tracking reset for {today}")
            
    async def handle_purchase_request(self, message: AgentMessage):
        """Handle request to purchase an opportunity."""
        self._reset_daily_tracking()
        
        if self.rules["vacation_mode"]:
            await self.send_message(
                recipient=message.sender,
                message_type="purchase_rejected",
                content={"reason": "Vacation mode is active"},
                priority=MessagePriority.MEDIUM,
                correlation_id=message.correlation_id
            )
            return
            
        opportunity = message.content
        
        # Create purchase request
        request = await self._evaluate_purchase(opportunity)
        
        if request.decision == PurchaseDecision.AUTO_APPROVED:
            # Execute purchase immediately
            success = await self._execute_purchase(request)
            
            if success:
                await self.send_message(
                    recipient=message.sender,
                    message_type="purchase_completed",
                    content=self._serialize_request(request),
                    priority=MessagePriority.HIGH,
                    correlation_id=message.correlation_id
                )
                
                # Update daily tracking
                self.daily_spent += request.total_cost
                self.daily_purchases.append(request)
                
                # Log to database
                await self._log_purchase(request)
            else:
                await self.send_message(
                    recipient=message.sender,
                    message_type="purchase_failed",
                    content={
                        "item_id": request.item_id,
                        "reason": "Purchase execution failed"
                    },
                    priority=MessagePriority.HIGH,
                    correlation_id=message.correlation_id
                )
                
        elif request.decision == PurchaseDecision.PENDING_APPROVAL:
            # Request manual approval
            approval_id = await self._request_approval(request)
            
            await self.send_message(
                recipient=message.sender,
                message_type="approval_requested",
                content={
                    "approval_id": approval_id,
                    "request": self._serialize_request(request)
                },
                priority=MessagePriority.HIGH,
                correlation_id=message.correlation_id
            )
            
        else:
            # Rejected
            await self.send_message(
                recipient=message.sender,
                message_type="purchase_rejected",
                content=self._serialize_request(request),
                priority=MessagePriority.MEDIUM,
                correlation_id=message.correlation_id
            )
            
    async def _evaluate_purchase(self, opportunity: Dict[str, Any]) -> PurchaseRequest:
        """Evaluate whether to purchase an opportunity."""
        item_id = opportunity.get("item_id")
        price = opportunity.get("current_price", 0)
        shipping = opportunity.get("shipping_cost", 0)
        total_cost = price + shipping
        roi = opportunity.get("roi_percentage", 0)
        confidence = opportunity.get("confidence_score", 0)
        
        # Initialize request
        request = PurchaseRequest(
            item_id=item_id,
            title=opportunity.get("title", ""),
            price=price,
            shipping=shipping,
            total_cost=total_cost,
            roi_estimate=roi,
            confidence_score=confidence,
            decision=PurchaseDecision.AUTO_APPROVED,
            reason="Meets all criteria",
            opportunity_data=opportunity
        )
        
        # Check daily limit
        if self.daily_spent + total_cost > self.rules["daily_limit"]:
            request.decision = PurchaseDecision.BUDGET_EXCEEDED
            request.reason = f"Would exceed daily limit (${self.daily_spent + total_cost:.2f} > ${self.rules['daily_limit']})"
            return request
            
        # Check per-item limit
        if total_cost > self.rules["per_item_limit"]:
            request.decision = PurchaseDecision.REJECTED
            request.reason = f"Exceeds per-item limit (${total_cost:.2f} > ${self.rules['per_item_limit']})"
            return request
            
        # Check available funds
        available_funds = await self._check_available_funds()
        if available_funds < total_cost:
            request.decision = PurchaseDecision.INSUFFICIENT_FUNDS
            request.reason = f"Insufficient funds (${available_funds:.2f} < ${total_cost:.2f})"
            return request
            
        # Check ROI threshold
        if roi / 100 < self.rules["min_roi"]:
            request.decision = PurchaseDecision.REJECTED
            request.reason = f"ROI below threshold ({roi:.1f}% < {self.rules['min_roi']*100:.1f}%)"
            return request
            
        # Check confidence threshold
        if confidence < self.rules["min_confidence"]:
            request.decision = PurchaseDecision.REJECTED
            request.reason = f"Confidence below threshold ({confidence:.2f} < {self.rules['min_confidence']})"
            return request
            
        # Check if category requires approval
        category = opportunity.get("category", "")
        if category in self.rules["require_approval_categories"]:
            request.decision = PurchaseDecision.PENDING_APPROVAL
            request.reason = f"Category '{category}' requires manual approval"
            return request
            
        # Check if seller is blacklisted
        seller = opportunity.get("seller_username", "")
        if seller in self.rules["blacklist_sellers"]:
            request.decision = PurchaseDecision.REJECTED
            request.reason = f"Seller '{seller}' is blacklisted"
            return request
            
        # Check daily item limit
        if len(self.daily_purchases) >= self.rules["max_daily_items"]:
            request.decision = PurchaseDecision.BUDGET_EXCEEDED
            request.reason = f"Daily item limit reached ({self.rules['max_daily_items']})"
            return request
            
        # Check if requires manual approval based on price
        if total_cost > self.rules["auto_approve_under"]:
            request.decision = PurchaseDecision.PENDING_APPROVAL
            request.reason = f"Price exceeds auto-approval limit (${total_cost:.2f} > ${self.rules['auto_approve_under']})"
            return request
            
        # All checks passed
        return request
        
    async def _check_available_funds(self) -> float:
        """Check available funds in eBay payment account."""
        try:
            await self.payments.initialize()
            balance = await self.payments.get_payment_balance()
            
            # Calculate available considering minimum balance
            available = balance.available_balance - self.rules["min_balance"]
            
            # Add pending payouts if arriving soon
            if balance.next_payout and balance.next_payout < datetime.utcnow() + timedelta(hours=24):
                available += balance.pending_balance
                
            return max(0, available)
            
        except Exception as e:
            self.logger.error(f"Failed to check funds: {e}")
            # Conservative approach - assume limited funds
            return self.rules["daily_limit"] - self.daily_spent
            
    async def _execute_purchase(self, request: PurchaseRequest) -> bool:
        """Execute the purchase on eBay."""
        if not self.ebay_api:
            await self._initialize_ebay_api()
            
        try:
            item_data = request.opportunity_data
            
            if item_data.get("listing_type") == "Auction":
                # Place bid
                result = await self.ebay_api.place_bid(
                    item_id=request.item_id,
                    max_bid=request.price
                )
            else:
                # Buy It Now
                result = await self.ebay_api.buy_it_now(
                    item_id=request.item_id
                )
                
            if result.get("success"):
                self.logger.info(f"Successfully purchased item {request.item_id} for ${request.total_cost:.2f}")
                
                # Send notification
                await self._send_purchase_notification(request)
                
                return True
            else:
                self.logger.error(f"Purchase failed: {result.get('error')}")
                return False
                
        except Exception as e:
            self.logger.error(f"Purchase execution error: {e}")
            return False
            
    async def _request_approval(self, request: PurchaseRequest) -> str:
        """Request manual approval for purchase."""
        import uuid
        approval_id = str(uuid.uuid4())
        
        # Store pending approval
        self.pending_approvals[approval_id] = {
            "request": request,
            "created_at": datetime.utcnow(),
            "expires_at": datetime.utcnow() + timedelta(hours=2)
        }
        
        # Send to dashboard for approval
        await self.send_message(
            recipient="personal_dashboard_001",
            message_type="approval_required",
            content={
                "approval_id": approval_id,
                "item": {
                    "title": request.title,
                    "price": request.total_cost,
                    "roi": request.roi_estimate,
                    "confidence": request.confidence_score,
                    "reason": request.reason
                },
                "expires_at": self.pending_approvals[approval_id]["expires_at"].isoformat()
            },
            priority=MessagePriority.CRITICAL
        )
        
        # Send push notification if enabled
        if self.config.get("notifications", {}).get("push"):
            await self._send_push_notification(
                f"Approval needed: {request.title[:30]}... (${request.total_cost:.2f})"
            )
            
        return approval_id
        
    async def handle_purchase_decision(self, message: AgentMessage):
        """Handle manual purchase decision from dashboard."""
        purchase_request = message.content.get("purchase_request")
        approved = message.content.get("approved", False)
        reason = message.content.get("reason", "")
        
        # Find pending approval by item_id
        approval_id = None
        for aid, pending in self.pending_approvals.items():
            if pending["request"].item_id == purchase_request.get("item_id"):
                approval_id = aid
                break
                
        if not approval_id:
            self.logger.warning(f"No pending approval found for item {purchase_request.get('item_id')}")
            return
            
        pending = self.pending_approvals.get(approval_id)
        if not pending:
            return
            
        request = pending["request"]
        
        # Check if expired
        if datetime.utcnow() > pending["expires_at"]:
            request.decision = PurchaseDecision.REJECTED
            request.reason = "Approval expired"
            approved = False
            
        if approved:
            # Execute purchase
            request.decision = PurchaseDecision.AUTO_APPROVED
            request.reason = f"Manually approved: {reason}"
            
            success = await self._execute_purchase(request)
            
            if success:
                self.daily_spent += request.total_cost
                self.daily_purchases.append(request)
                await self._log_purchase(request)
                
                status = "completed"
            else:
                status = "failed"
        else:
            request.decision = PurchaseDecision.REJECTED
            request.reason = f"Manually rejected: {reason}"
            status = "rejected"
            
        # Remove from pending
        del self.pending_approvals[approval_id]
        
        # Send confirmation
        await self.send_message(
            recipient=message.sender,
            message_type="purchase_decision_processed",
            content={
                "item_id": request.item_id,
                "status": status,
                "decision": request.decision.value,
                "reason": request.reason
            },
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
    async def handle_status_request(self, message: AgentMessage):
        """Get current purchase status and statistics."""
        self._reset_daily_tracking()
        
        # Clean expired approvals
        self._clean_expired_approvals()
        
        status = {
            "daily_spent": self.daily_spent,
            "daily_limit": self.rules["daily_limit"],
            "remaining_budget": self.rules["daily_limit"] - self.daily_spent,
            "purchases_today": len(self.daily_purchases),
            "item_limit": self.rules["max_daily_items"],
            "pending_approvals": len(self.pending_approvals),
            "vacation_mode": self.rules["vacation_mode"],
            "auto_approve_limit": self.rules["auto_approve_under"],
            "recent_purchases": [
                self._serialize_request(p) for p in self.daily_purchases[-5:]
            ]
        }
        
        await self.send_message(
            recipient=message.sender,
            message_type="purchase_status",
            content=status,
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
    async def handle_preference_update(self, message: AgentMessage):
        """Update preferences from dashboard."""
        updates = message.content.get("updates", {})
        
        # Reload rules if relevant preferences changed
        relevant_keys = {
            "max_daily_spend", "max_item_price", "auto_approve_under",
            "bank_minimum_balance", "min_profit_margin", "vacation_mode",
            "max_daily_purchases"
        }
        
        if any(key in updates for key in relevant_keys):
            self._load_purchase_rules()
            self.logger.info(f"Purchase rules updated: {list(updates.keys())}")
            
    async def handle_emergency_stop(self, message: AgentMessage):
        """Emergency stop all purchases."""
        self.rules["vacation_mode"] = True
        
        # Cancel all pending approvals
        for approval_id in list(self.pending_approvals.keys()):
            request = self.pending_approvals[approval_id]["request"]
            request.decision = PurchaseDecision.REJECTED
            request.reason = "Emergency stop activated"
            
        self.pending_approvals.clear()
        
        self.logger.warning("Emergency stop activated - all purchases halted")
        
    async def handle_daily_summary(self, message: AgentMessage):
        """Generate daily purchase summary."""
        summary = {
            "date": self.last_reset.isoformat(),
            "total_spent": self.daily_spent,
            "total_purchases": len(self.daily_purchases),
            "successful_purchases": len([p for p in self.daily_purchases if p.decision == PurchaseDecision.AUTO_APPROVED]),
            "rejected_purchases": len([p for p in self.daily_purchases if p.decision == PurchaseDecision.REJECTED]),
            "average_roi": sum(p.roi_estimate for p in self.daily_purchases) / len(self.daily_purchases) if self.daily_purchases else 0,
            "top_purchases": sorted(
                [self._serialize_request(p) for p in self.daily_purchases],
                key=lambda x: x["roi_estimate"],
                reverse=True
            )[:5]
        }
        
        await self.send_message(
            recipient=message.sender,
            message_type="daily_purchase_summary",
            content=summary,
            priority=MessagePriority.LOW,
            correlation_id=message.correlation_id
        )
        
    def _clean_expired_approvals(self):
        """Remove expired pending approvals."""
        now = datetime.utcnow()
        expired = []
        
        for approval_id, pending in self.pending_approvals.items():
            if now > pending["expires_at"]:
                expired.append(approval_id)
                
        for approval_id in expired:
            del self.pending_approvals[approval_id]
            
    async def _log_purchase(self, request: PurchaseRequest):
        """Log purchase to database."""
        async with DatabaseSession() as session:
            item = Item(
                ebay_item_id=request.item_id,
                title=request.title,
                category=request.opportunity_data.get("category", "Unknown"),
                purchase_price=request.price,
                purchase_date=datetime.utcnow(),
                condition=request.opportunity_data.get("condition", "Used"),
                status="available",
                shipping_cost=request.shipping
            )
            
            session.add(item)
            await session.commit()
            
    async def _send_purchase_notification(self, request: PurchaseRequest):
        """Send notification about successful purchase."""
        # Email notification
        if self.config.get("notifications", {}).get("email"):
            await self.send_message(
                recipient="email_manager_001",
                message_type="send_email",
                content={
                    "template": "purchase_confirmation",
                    "data": {
                        "item_title": request.title,
                        "price": request.total_cost,
                        "roi": request.roi_estimate,
                        "item_id": request.item_id
                    }
                },
                priority=MessagePriority.LOW
            )
            
    async def _send_push_notification(self, message: str):
        """Send push notification to mobile device."""
        # This would integrate with a push notification service
        self.logger.info(f"Push notification: {message}")
        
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
            
    def _serialize_request(self, request: PurchaseRequest) -> Dict[str, Any]:
        """Serialize purchase request for transmission."""
        return {
            "item_id": request.item_id,
            "title": request.title,
            "price": request.price,
            "shipping": request.shipping,
            "total_cost": request.total_cost,
            "roi_estimate": request.roi_estimate,
            "confidence_score": request.confidence_score,
            "decision": request.decision.value,
            "reason": request.reason
        }
"""
Email Automation Manager for Personal eBay Arbitrage Assistant
Handles automated email communications with buyers, sellers, and notifications
"""

import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
import logging
import re
from enum import Enum

from base_agent import BaseAgent, AgentMessage, MessagePriority
from security.credential_manager import get_credential_manager
from database.connection import DatabaseSession
from database.models import Order, Item, Notification


class EmailType(Enum):
    """Types of automated emails"""
    BUYER_THANK_YOU = "buyer_thank_you"
    SHIPPING_NOTIFICATION = "shipping_notification"
    FEEDBACK_REQUEST = "feedback_request"
    OFFER_ACCEPTANCE = "offer_acceptance"
    OFFER_COUNTER = "offer_counter"
    ITEM_QUESTION_RESPONSE = "item_question_response"
    RETURN_REQUEST = "return_request"
    ALERT_NOTIFICATION = "alert_notification"
    WEEKLY_SUMMARY = "weekly_summary"


@dataclass
class EmailTemplate:
    """Email template configuration"""
    template_id: str
    email_type: EmailType
    subject: str
    body_template: str
    variables: List[str]  # Required template variables
    attachments: List[str] = field(default_factory=list)
    delay_minutes: int = 0  # Delay before sending
    enabled: bool = True


@dataclass
class QueuedEmail:
    """Email queued for sending"""
    email_id: str
    email_type: EmailType
    recipient: str
    subject: str
    body: str
    send_at: datetime
    order_id: Optional[str] = None
    item_id: Optional[str] = None
    status: str = "pending"  # pending, sent, failed
    retry_count: int = 0


@dataclass
class EmailAnalytics:
    """Email performance analytics"""
    total_sent: int
    open_rate: float
    response_rate: float
    feedback_conversion_rate: float
    most_effective_templates: List[str]
    best_send_times: List[int]  # Hours of day


class EmailAutomationAgent(BaseAgent):
    """
    Manages automated email communications for eBay transactions
    """
    
    def __init__(self):
        super().__init__("email_automation", "Email Automation Manager")
        self.cred_manager = get_credential_manager()
        self.logger = logging.getLogger(__name__)
        self.email_templates: Dict[EmailType, EmailTemplate] = {}
        self.email_queue: List[QueuedEmail] = []
        self.analytics = EmailAnalytics(
            total_sent=0,
            open_rate=0.0,
            response_rate=0.0,
            feedback_conversion_rate=0.0,
            most_effective_templates=[],
            best_send_times=[]
        )
        self._initialize_templates()
        
    def _initialize_templates(self):
        """Initialize default email templates"""
        # Thank you email
        self.email_templates[EmailType.BUYER_THANK_YOU] = EmailTemplate(
            template_id="thank_you_v1",
            email_type=EmailType.BUYER_THANK_YOU,
            subject="Thank you for your purchase - {item_title}",
            body_template="""
Hi {buyer_name},

Thank you for purchasing {item_title}!

Your order has been confirmed and will be shipped within 1 business day. You'll receive a tracking number as soon as your item ships.

Order Details:
- Item: {item_title}
- Order Number: {order_id}
- Purchase Date: {purchase_date}

If you have any questions about your order, please don't hesitate to reach out.

Best regards,
{seller_name}
            """.strip(),
            variables=["buyer_name", "item_title", "order_id", "purchase_date", "seller_name"],
            delay_minutes=5  # Send 5 minutes after purchase
        )
        
        # Shipping notification
        self.email_templates[EmailType.SHIPPING_NOTIFICATION] = EmailTemplate(
            template_id="shipping_v1",
            email_type=EmailType.SHIPPING_NOTIFICATION,
            subject="Your item has shipped! - {item_title}",
            body_template="""
Hi {buyer_name},

Great news! Your item has been shipped.

Tracking Information:
- Carrier: {carrier}
- Tracking Number: {tracking_number}
- Estimated Delivery: {estimated_delivery}

Track your package: {tracking_url}

Item: {item_title}
Order Number: {order_id}

Thank you for your business!

Best regards,
{seller_name}
            """.strip(),
            variables=["buyer_name", "item_title", "order_id", "carrier", 
                      "tracking_number", "estimated_delivery", "tracking_url", "seller_name"]
        )
        
        # Feedback request
        self.email_templates[EmailType.FEEDBACK_REQUEST] = EmailTemplate(
            template_id="feedback_v1",
            email_type=EmailType.FEEDBACK_REQUEST,
            subject="How was your experience with {item_title}?",
            body_template="""
Hi {buyer_name},

I hope you're enjoying your {item_title}!

If you have a moment, I'd really appreciate if you could leave feedback about your experience. Your feedback helps other buyers and helps me improve my service.

Leave feedback here: {feedback_url}

If you had any issues with your order, please let me know directly so I can make it right.

Thank you for your business!

Best regards,
{seller_name}
            """.strip(),
            variables=["buyer_name", "item_title", "feedback_url", "seller_name"],
            delay_minutes=7 * 24 * 60  # Send 7 days after delivery
        )
        
        # Weekly summary
        self.email_templates[EmailType.WEEKLY_SUMMARY] = EmailTemplate(
            template_id="weekly_summary_v1",
            email_type=EmailType.WEEKLY_SUMMARY,
            subject="Your eBay Week in Review - {week_ending}",
            body_template="""
Weekly eBay Performance Summary
Week Ending: {week_ending}

Sales Performance:
- Total Sales: ${total_sales}
- Items Sold: {items_sold}
- Average Sale Price: ${avg_sale_price}
- Total Profit: ${total_profit}
- ROI: {roi_percentage}%

Top Performing Categories:
{top_categories}

Inventory Status:
- Active Listings: {active_listings}
- Items in Transit: {items_in_transit}
- Low Stock Alerts: {low_stock_count}

Opportunities Identified:
{opportunities}

Action Items for Next Week:
{action_items}

Keep up the great work!
            """.strip(),
            variables=["week_ending", "total_sales", "items_sold", "avg_sale_price",
                      "total_profit", "roi_percentage", "top_categories", "active_listings",
                      "items_in_transit", "low_stock_count", "opportunities", "action_items"]
        )
        
    async def initialize(self):
        """Initialize email automation"""
        self.logger.info("Initializing email automation manager")
        
        # Load user preferences
        await self._load_user_preferences()
        
        # Start email queue processor
        asyncio.create_task(self._process_email_queue())
        
    async def _load_user_preferences(self):
        """Load user email preferences"""
        # In production, load from database
        # For now, use defaults
        pass
        
    async def handle_message(self, message: AgentMessage) -> Optional[Dict[str, Any]]:
        """Handle incoming messages"""
        if message.message_type == "new_order":
            return await self._handle_new_order(message.content)
        elif message.message_type == "item_shipped":
            return await self._handle_item_shipped(message.content)
        elif message.message_type == "configure_template":
            return await self._configure_template(message.content)
        elif message.message_type == "get_analytics":
            return await self._get_email_analytics()
        elif message.message_type == "send_custom_email":
            return await self._send_custom_email(message.content)
            
        return None
        
    async def _handle_new_order(self, order_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle new order notification"""
        # Queue thank you email
        if self.email_templates[EmailType.BUYER_THANK_YOU].enabled:
            email = await self._create_email(
                EmailType.BUYER_THANK_YOU,
                order_data["buyer_email"],
                {
                    "buyer_name": order_data.get("buyer_name", "Valued Customer"),
                    "item_title": order_data["item_title"],
                    "order_id": order_data["order_id"],
                    "purchase_date": datetime.utcnow().strftime("%B %d, %Y"),
                    "seller_name": await self._get_seller_name()
                },
                order_id=order_data["order_id"]
            )
            
            self.email_queue.append(email)
            
        return {
            "status": "success",
            "email_queued": True,
            "send_at": email.send_at.isoformat() if email else None
        }
        
    async def _handle_item_shipped(self, shipping_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle item shipped notification"""
        # Queue shipping notification
        if self.email_templates[EmailType.SHIPPING_NOTIFICATION].enabled:
            email = await self._create_email(
                EmailType.SHIPPING_NOTIFICATION,
                shipping_data["buyer_email"],
                {
                    "buyer_name": shipping_data.get("buyer_name", "Valued Customer"),
                    "item_title": shipping_data["item_title"],
                    "order_id": shipping_data["order_id"],
                    "carrier": shipping_data["carrier"],
                    "tracking_number": shipping_data["tracking_number"],
                    "estimated_delivery": shipping_data.get("estimated_delivery", "3-5 business days"),
                    "tracking_url": self._generate_tracking_url(
                        shipping_data["carrier"], 
                        shipping_data["tracking_number"]
                    ),
                    "seller_name": await self._get_seller_name()
                },
                order_id=shipping_data["order_id"]
            )
            
            self.email_queue.append(email)
            
            # Schedule feedback request for later
            await self._schedule_feedback_request(shipping_data)
            
        return {
            "status": "success",
            "emails_queued": 2,
            "shipping_email_at": email.send_at.isoformat() if email else None
        }
        
    async def _create_email(self, 
                          email_type: EmailType,
                          recipient: str,
                          variables: Dict[str, str],
                          order_id: Optional[str] = None,
                          item_id: Optional[str] = None) -> QueuedEmail:
        """Create an email from template"""
        template = self.email_templates[email_type]
        
        # Replace variables in subject and body
        subject = template.subject
        body = template.body_template
        
        for var, value in variables.items():
            subject = subject.replace(f"{{{var}}}", str(value))
            body = body.replace(f"{{{var}}}", str(value))
            
        # Calculate send time
        send_at = datetime.utcnow() + timedelta(minutes=template.delay_minutes)
        
        return QueuedEmail(
            email_id=f"email_{datetime.utcnow().timestamp()}",
            email_type=email_type,
            recipient=recipient,
            subject=subject,
            body=body,
            send_at=send_at,
            order_id=order_id,
            item_id=item_id
        )
        
    def _generate_tracking_url(self, carrier: str, tracking_number: str) -> str:
        """Generate tracking URL based on carrier"""
        carrier_urls = {
            "usps": f"https://tools.usps.com/go/TrackConfirmAction?tLabels={tracking_number}",
            "ups": f"https://www.ups.com/track?tracknum={tracking_number}",
            "fedex": f"https://www.fedex.com/fedextrack/?trknbr={tracking_number}",
            "dhl": f"https://www.dhl.com/en/express/tracking.html?AWB={tracking_number}"
        }
        
        carrier_lower = carrier.lower()
        for key, url_template in carrier_urls.items():
            if key in carrier_lower:
                return url_template
                
        # Default to USPS
        return carrier_urls["usps"]
        
    async def _get_seller_name(self) -> str:
        """Get seller name from credentials"""
        try:
            return self.cred_manager.get_credential("ebay", "seller_name") or "Your eBay Seller"
        except:
            return "Your eBay Seller"
            
    async def _schedule_feedback_request(self, shipping_data: Dict[str, Any]):
        """Schedule feedback request email"""
        # Estimate delivery date
        estimated_days = 5  # Default estimate
        if "estimated_delivery" in shipping_data:
            # Parse estimated delivery
            match = re.search(r'(\d+)', shipping_data["estimated_delivery"])
            if match:
                estimated_days = int(match.group(1))
                
        # Schedule feedback request for 7 days after estimated delivery
        feedback_date = datetime.utcnow() + timedelta(days=estimated_days + 7)
        
        email = QueuedEmail(
            email_id=f"feedback_{datetime.utcnow().timestamp()}",
            email_type=EmailType.FEEDBACK_REQUEST,
            recipient=shipping_data["buyer_email"],
            subject=self.email_templates[EmailType.FEEDBACK_REQUEST].subject.replace(
                "{item_title}", shipping_data["item_title"]
            ),
            body="",  # Will be generated when sending
            send_at=feedback_date,
            order_id=shipping_data["order_id"]
        )
        
        # Store for later processing
        # In production, would save to database
        
    async def _process_email_queue(self):
        """Process queued emails"""
        while True:
            try:
                current_time = datetime.utcnow()
                
                # Check for emails ready to send
                emails_to_send = [
                    email for email in self.email_queue
                    if email.status == "pending" and email.send_at <= current_time
                ]
                
                for email in emails_to_send:
                    success = await self._send_email(email)
                    
                    if success:
                        email.status = "sent"
                        self.analytics.total_sent += 1
                        
                        # Log to database
                        await self._log_email_sent(email)
                    else:
                        email.retry_count += 1
                        if email.retry_count >= 3:
                            email.status = "failed"
                        else:
                            # Retry in 30 minutes
                            email.send_at = datetime.utcnow() + timedelta(minutes=30)
                            
                # Remove processed emails
                self.email_queue = [
                    email for email in self.email_queue
                    if email.status == "pending"
                ]
                
                # Sleep for a minute before next check
                await asyncio.sleep(60)
                
            except Exception as e:
                self.logger.error(f"Error processing email queue: {e}")
                await asyncio.sleep(60)
                
    async def _send_email(self, email: QueuedEmail) -> bool:
        """Send email via eBay messaging or external service"""
        try:
            # In production, would use eBay Messages API or external email service
            self.logger.info(f"Sending {email.email_type.value} email to {email.recipient}")
            
            # For now, simulate sending
            # In real implementation:
            # 1. Use eBay Messages API for buyer communications
            # 2. Use SendGrid/SES for internal notifications
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to send email {email.email_id}: {e}")
            return False
            
    async def _log_email_sent(self, email: QueuedEmail):
        """Log sent email to database"""
        async with DatabaseSession() as session:
            # Create notification record
            notification = Notification(
                type=f"email_{email.email_type.value}",
                title=email.subject,
                message=email.body[:200] + "..." if len(email.body) > 200 else email.body,
                priority="low",
                related_id=email.order_id or email.item_id,
                created_at=datetime.utcnow()
            )
            
            session.add(notification)
            await session.commit()
            
    async def _configure_template(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Configure email template"""
        email_type = EmailType(config["email_type"])
        
        if email_type in self.email_templates:
            template = self.email_templates[email_type]
            
            # Update template settings
            if "enabled" in config:
                template.enabled = config["enabled"]
            if "subject" in config:
                template.subject = config["subject"]
            if "body_template" in config:
                template.body_template = config["body_template"]
            if "delay_minutes" in config:
                template.delay_minutes = config["delay_minutes"]
                
            return {
                "status": "success",
                "template": template.template_id,
                "enabled": template.enabled
            }
            
        return {
            "status": "error",
            "message": f"Unknown email type: {config['email_type']}"
        }
        
    async def _get_email_analytics(self) -> Dict[str, Any]:
        """Get email performance analytics"""
        # In production, would calculate from database
        # For now, return current analytics
        
        # Calculate best send times based on response rates
        # This would analyze when emails get the best engagement
        best_times = [9, 12, 18]  # 9am, 12pm, 6pm
        
        return {
            "total_sent": self.analytics.total_sent,
            "templates": {
                template.email_type.value: {
                    "enabled": template.enabled,
                    "delay_minutes": template.delay_minutes
                }
                for template in self.email_templates.values()
            },
            "performance": {
                "open_rate": 0.65,  # Mock 65% open rate
                "response_rate": 0.15,  # Mock 15% response rate
                "feedback_conversion": 0.40  # Mock 40% leave feedback
            },
            "best_send_times": best_times,
            "recommendations": [
                "Enable feedback requests to improve seller rating",
                "Consider A/B testing email subjects",
                "Personalize emails with buyer's purchase history"
            ]
        }
        
    async def _send_custom_email(self, email_data: Dict[str, Any]) -> Dict[str, Any]:
        """Send custom email"""
        email = QueuedEmail(
            email_id=f"custom_{datetime.utcnow().timestamp()}",
            email_type=EmailType.ALERT_NOTIFICATION,
            recipient=email_data["recipient"],
            subject=email_data["subject"],
            body=email_data["body"],
            send_at=datetime.utcnow(),
            order_id=email_data.get("order_id"),
            item_id=email_data.get("item_id")
        )
        
        # Send immediately
        success = await self._send_email(email)
        
        return {
            "status": "success" if success else "failed",
            "email_id": email.email_id,
            "sent_at": datetime.utcnow().isoformat()
        }
        
    async def generate_weekly_summary(self, week_data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate and send weekly summary email"""
        # Format top categories
        top_categories = "\n".join([
            f"- {cat['name']}: ${cat['sales']:.2f} ({cat['count']} items)"
            for cat in week_data.get("top_categories", [])[:3]
        ])
        
        # Format opportunities
        opportunities = "\n".join([
            f"- {opp['description']}"
            for opp in week_data.get("opportunities", [])[:5]
        ])
        
        # Format action items
        action_items = "\n".join([
            f"- {item}"
            for item in week_data.get("action_items", [])
        ])
        
        # Create weekly summary email
        email = await self._create_email(
            EmailType.WEEKLY_SUMMARY,
            await self._get_user_email(),
            {
                "week_ending": week_data["week_ending"],
                "total_sales": f"{week_data['total_sales']:.2f}",
                "items_sold": str(week_data["items_sold"]),
                "avg_sale_price": f"{week_data['avg_sale_price']:.2f}",
                "total_profit": f"{week_data['total_profit']:.2f}",
                "roi_percentage": f"{week_data['roi_percentage']:.1f}",
                "top_categories": top_categories or "No sales this week",
                "active_listings": str(week_data["active_listings"]),
                "items_in_transit": str(week_data["items_in_transit"]),
                "low_stock_count": str(week_data["low_stock_count"]),
                "opportunities": opportunities or "No new opportunities identified",
                "action_items": action_items or "Keep up the great work!"
            }
        )
        
        # Send immediately
        success = await self._send_email(email)
        
        return {
            "status": "success" if success else "failed",
            "summary_sent": success,
            "sent_to": email.recipient
        }
        
    async def _get_user_email(self) -> str:
        """Get user's email for notifications"""
        try:
            return self.cred_manager.get_credential("user", "email") or "user@example.com"
        except:
            return "user@example.com"
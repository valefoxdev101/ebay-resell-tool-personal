import asyncio
from typing import Dict, Any, List, Optional, Set
from datetime import datetime, timedelta
from dataclasses import dataclass
import logging
import json
from enum import Enum

from base_agent import BaseAgent, AgentMessage, MessagePriority


class ComplianceStatus(Enum):
    COMPLIANT = "compliant"
    WARNING = "warning"
    VIOLATION = "violation"
    RESTRICTED = "restricted"
    BANNED = "banned"


@dataclass
class ComplianceCheck:
    check_id: str
    item_id: str
    category: str
    status: ComplianceStatus
    issues: List[str]
    recommendations: List[str]
    risk_score: float
    checked_at: datetime
    tax_implications: Optional[Dict[str, Any]] = None


@dataclass
class TaxRecord:
    transaction_id: str
    date: datetime
    type: str  # purchase, sale, fee
    amount: float
    tax_amount: float
    category: str
    description: str


class ComplianceOfficerAgent(BaseAgent):
    def __init__(self, agent_id: str = "compliance_officer_001"):
        super().__init__(agent_id, "Compliance Officer")
        self.restricted_categories = self._load_restricted_categories()
        self.policy_checker = PolicyChecker()
        self.tax_calculator = TaxCalculator()
        self.fraud_detector = FraudDetector()
        self.compliance_history = {}
        self.tax_records = []
        
    def _register_handlers(self):
        self.register_handler("check_compliance", self.handle_compliance_check)
        self.register_handler("calculate_taxes", self.handle_tax_calculation)
        self.register_handler("detect_fraud", self.handle_fraud_detection)
        self.register_handler("generate_reports", self.handle_report_generation)
        self.register_handler("update_policies", self.handle_policy_update)
        
    async def process_message(self, message: AgentMessage):
        return await self.handle_message(message)
        
    def _load_restricted_categories(self) -> Dict[str, List[str]]:
        return {
            "prohibited": [
                "weapons", "ammunition", "explosives", "drugs", "drug_paraphernalia",
                "counterfeit_items", "stolen_goods", "human_parts", "live_animals",
                "hazmat", "recalled_items"
            ],
            "restricted": [
                "alcohol", "tobacco", "adult_items", "medical_devices", 
                "prescription_drugs", "supplements", "cosmetics", "food",
                "batteries", "electronics_with_batteries", "pesticides"
            ],
            "vero": [  # Verified Rights Owner
                "designer_brands", "luxury_goods", "software", "media_content",
                "branded_electronics", "oem_parts"
            ],
            "age_restricted": [
                "knives", "airsoft", "paintball", "vape", "cbd_products"
            ]
        }
        
    async def handle_compliance_check(self, message: AgentMessage) -> ComplianceCheck:
        item_data = message.content
        
        item_id = item_data.get("item_id")
        category = item_data.get("category")
        title = item_data.get("title", "")
        description = item_data.get("description", "")
        brand = item_data.get("brand", "")
        
        issues = []
        recommendations = []
        risk_score = 0.0
        
        # Check category restrictions
        category_status = self._check_category_restrictions(category, title)
        if category_status["restricted"]:
            issues.extend(category_status["issues"])
            recommendations.extend(category_status["recommendations"])
            risk_score += category_status["risk"]
            
        # Check for VERO violations
        vero_status = await self.policy_checker.check_vero_compliance(
            brand, title, description
        )
        if vero_status["potential_violation"]:
            issues.append(f"Potential VERO violation: {vero_status['reason']}")
            recommendations.append("Verify authenticity and authorization to sell")
            risk_score += 0.4
            
        # Check listing content
        content_status = await self.policy_checker.check_content_compliance(
            title, description
        )
        if content_status["issues"]:
            issues.extend(content_status["issues"])
            recommendations.extend(content_status["recommendations"])
            risk_score += content_status["risk"]
            
        # Check pricing compliance
        price_status = self._check_pricing_compliance(
            item_data.get("price", 0),
            category
        )
        if price_status["issues"]:
            issues.extend(price_status["issues"])
            risk_score += 0.1
            
        # Determine overall status
        if risk_score >= 0.8:
            status = ComplianceStatus.BANNED
        elif risk_score >= 0.6:
            status = ComplianceStatus.VIOLATION
        elif risk_score >= 0.4:
            status = ComplianceStatus.WARNING
        elif risk_score >= 0.2:
            status = ComplianceStatus.RESTRICTED
        else:
            status = ComplianceStatus.COMPLIANT
            
        compliance_check = ComplianceCheck(
            check_id=self._generate_check_id(),
            item_id=item_id,
            category=category,
            status=status,
            issues=issues,
            recommendations=recommendations,
            risk_score=risk_score,
            checked_at=datetime.utcnow()
        )
        
        # Store compliance check
        self.compliance_history[item_id] = compliance_check
        
        # Send alert if high risk
        if status in [ComplianceStatus.VIOLATION, ComplianceStatus.BANNED]:
            await self.send_message(
                recipient="strategic_director_001",
                message_type="compliance_alert",
                content={
                    "item_id": item_id,
                    "status": status.value,
                    "issues": issues,
                    "risk_score": risk_score
                },
                priority=MessagePriority.CRITICAL
            )
            
        # Send response
        await self.send_message(
            recipient=message.sender,
            message_type="compliance_check_complete",
            content={"check": self._serialize_check(compliance_check)},
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
        return compliance_check
        
    async def handle_tax_calculation(self, message: AgentMessage):
        transaction_data = message.content
        transaction_type = transaction_data.get("type")  # purchase, sale
        
        if transaction_type == "purchase":
            tax_record = await self.tax_calculator.calculate_purchase_tax(
                transaction_data
            )
        elif transaction_type == "sale":
            tax_record = await self.tax_calculator.calculate_sales_tax(
                transaction_data
            )
        else:
            tax_record = None
            
        if tax_record:
            self.tax_records.append(tax_record)
            
            await self.send_message(
                recipient=message.sender,
                message_type="tax_calculated",
                content={"tax_record": self._serialize_tax_record(tax_record)},
                priority=MessagePriority.MEDIUM,
                correlation_id=message.correlation_id
            )
        else:
            await self.send_message(
                recipient=message.sender,
                message_type="tax_error",
                content={"error": "Invalid transaction type"},
                priority=MessagePriority.MEDIUM,
                correlation_id=message.correlation_id
            )
            
    async def handle_fraud_detection(self, message: AgentMessage):
        transaction_data = message.content
        
        # Run fraud detection
        fraud_result = await self.fraud_detector.analyze_transaction(
            transaction_data
        )
        
        if fraud_result["risk_level"] == "high":
            # Send immediate alert
            await self.send_message(
                recipient="strategic_director_001",
                message_type="fraud_alert",
                content={
                    "transaction": transaction_data,
                    "risk_indicators": fraud_result["indicators"],
                    "recommended_action": fraud_result["action"]
                },
                priority=MessagePriority.CRITICAL
            )
            
        await self.send_message(
            recipient=message.sender,
            message_type="fraud_check_complete",
            content=fraud_result,
            priority=MessagePriority.HIGH,
            correlation_id=message.correlation_id
        )
        
    async def handle_report_generation(self, message: AgentMessage):
        report_type = message.content.get("type")
        timeframe = message.content.get("timeframe", "monthly")
        
        if report_type == "compliance_summary":
            report = await self._generate_compliance_report(timeframe)
        elif report_type == "tax_summary":
            report = await self._generate_tax_report(timeframe)
        elif report_type == "risk_assessment":
            report = await self._generate_risk_report()
        else:
            report = {"error": "Unknown report type"}
            
        await self.send_message(
            recipient=message.sender,
            message_type="report_generated",
            content={"report": report},
            priority=MessagePriority.MEDIUM,
            correlation_id=message.correlation_id
        )
        
    async def handle_policy_update(self, message: AgentMessage):
        updates = message.content.get("policy_updates", {})
        
        # Update restricted categories
        if "restricted_categories" in updates:
            self.restricted_categories.update(updates["restricted_categories"])
            
        # Update tax rates
        if "tax_rates" in updates:
            self.tax_calculator.update_rates(updates["tax_rates"])
            
        # Update fraud indicators
        if "fraud_indicators" in updates:
            self.fraud_detector.update_indicators(updates["fraud_indicators"])
            
        await self.send_message(
            recipient=message.sender,
            message_type="policies_updated",
            content={"updated_sections": list(updates.keys())},
            priority=MessagePriority.LOW,
            correlation_id=message.correlation_id
        )
        
    def _check_category_restrictions(self, category: str, 
                                   title: str) -> Dict[str, Any]:
        issues = []
        recommendations = []
        risk = 0.0
        
        # Check if category is prohibited
        for prohibited in self.restricted_categories["prohibited"]:
            if prohibited in category.lower() or prohibited in title.lower():
                issues.append(f"Prohibited category/item: {prohibited}")
                recommendations.append("Do not list this item")
                risk = 1.0
                break
                
        # Check if category is restricted
        if risk < 1.0:
            for restricted in self.restricted_categories["restricted"]:
                if restricted in category.lower() or restricted in title.lower():
                    issues.append(f"Restricted category: {restricted}")
                    recommendations.append("Ensure proper licensing/certification")
                    risk = max(risk, 0.6)
                    
        # Check age restrictions
        for age_restricted in self.restricted_categories["age_restricted"]:
            if age_restricted in category.lower() or age_restricted in title.lower():
                issues.append(f"Age-restricted item: {age_restricted}")
                recommendations.append("Enable age verification")
                risk = max(risk, 0.3)
                
        return {
            "restricted": len(issues) > 0,
            "issues": issues,
            "recommendations": recommendations,
            "risk": risk
        }
        
    def _check_pricing_compliance(self, price: float, category: str) -> Dict[str, Any]:
        issues = []
        
        # Check for price manipulation
        if price < 0.01:
            issues.append("Price too low - possible fee avoidance")
        elif price > 100000:
            issues.append("Unusually high price - verify listing")
            
        # Category-specific price checks
        category_limits = {
            "gift_cards": 500,
            "electronics": 10000,
            "collectibles": 50000
        }
        
        limit = category_limits.get(category.lower())
        if limit and price > limit:
            issues.append(f"Price exceeds typical range for {category}")
            
        return {"issues": issues}
        
    async def _generate_compliance_report(self, timeframe: str) -> Dict[str, Any]:
        # Calculate date range
        if timeframe == "daily":
            start_date = datetime.utcnow() - timedelta(days=1)
        elif timeframe == "weekly":
            start_date = datetime.utcnow() - timedelta(days=7)
        else:
            start_date = datetime.utcnow() - timedelta(days=30)
            
        # Analyze compliance checks
        recent_checks = [
            check for check in self.compliance_history.values()
            if check.checked_at >= start_date
        ]
        
        # Count by status
        status_counts = {}
        total_risk = 0.0
        common_issues = {}
        
        for check in recent_checks:
            status = check.status.value
            status_counts[status] = status_counts.get(status, 0) + 1
            total_risk += check.risk_score
            
            for issue in check.issues:
                common_issues[issue] = common_issues.get(issue, 0) + 1
                
        # Sort common issues
        top_issues = sorted(
            common_issues.items(), 
            key=lambda x: x[1], 
            reverse=True
        )[:5]
        
        return {
            "timeframe": timeframe,
            "total_checks": len(recent_checks),
            "status_breakdown": status_counts,
            "average_risk_score": total_risk / len(recent_checks) if recent_checks else 0,
            "compliance_rate": status_counts.get("compliant", 0) / len(recent_checks) if recent_checks else 0,
            "top_issues": top_issues
        }
        
    async def _generate_tax_report(self, timeframe: str) -> Dict[str, Any]:
        # Calculate date range
        if timeframe == "quarterly":
            start_date = datetime.utcnow() - timedelta(days=90)
        elif timeframe == "yearly":
            start_date = datetime.utcnow() - timedelta(days=365)
        else:
            start_date = datetime.utcnow() - timedelta(days=30)
            
        # Filter tax records
        recent_records = [
            record for record in self.tax_records
            if record.date >= start_date
        ]
        
        # Calculate totals
        total_purchases = sum(
            r.amount for r in recent_records if r.type == "purchase"
        )
        total_sales = sum(
            r.amount for r in recent_records if r.type == "sale"
        )
        total_tax_collected = sum(
            r.tax_amount for r in recent_records if r.type == "sale"
        )
        total_tax_paid = sum(
            r.tax_amount for r in recent_records if r.type == "purchase"
        )
        
        # Category breakdown
        category_sales = {}
        for record in recent_records:
            if record.type == "sale":
                cat = record.category
                category_sales[cat] = category_sales.get(cat, 0) + record.amount
                
        return {
            "timeframe": timeframe,
            "total_purchases": total_purchases,
            "total_sales": total_sales,
            "gross_profit": total_sales - total_purchases,
            "tax_collected": total_tax_collected,
            "tax_paid": total_tax_paid,
            "net_tax_liability": total_tax_collected - total_tax_paid,
            "sales_by_category": category_sales
        }
        
    async def _generate_risk_report(self) -> Dict[str, Any]:
        # Analyze current risk factors
        high_risk_items = []
        
        for item_id, check in self.compliance_history.items():
            if check.risk_score >= 0.6:
                high_risk_items.append({
                    "item_id": item_id,
                    "category": check.category,
                    "risk_score": check.risk_score,
                    "main_issue": check.issues[0] if check.issues else "Unknown"
                })
                
        # Sort by risk
        high_risk_items.sort(key=lambda x: x["risk_score"], reverse=True)
        
        # Category risk analysis
        category_risks = {}
        for check in self.compliance_history.values():
            cat = check.category
            if cat not in category_risks:
                category_risks[cat] = []
            category_risks[cat].append(check.risk_score)
            
        avg_category_risks = {
            cat: sum(risks) / len(risks)
            for cat, risks in category_risks.items()
        }
        
        return {
            "high_risk_items": high_risk_items[:10],
            "category_risk_scores": avg_category_risks,
            "overall_risk_level": self._calculate_overall_risk(),
            "recommendations": self._generate_risk_recommendations(avg_category_risks)
        }
        
    def _calculate_overall_risk(self) -> str:
        if not self.compliance_history:
            return "unknown"
            
        avg_risk = sum(
            check.risk_score for check in self.compliance_history.values()
        ) / len(self.compliance_history)
        
        if avg_risk >= 0.6:
            return "high"
        elif avg_risk >= 0.3:
            return "medium"
        else:
            return "low"
            
    def _generate_risk_recommendations(self, 
                                     category_risks: Dict[str, float]) -> List[str]:
        recommendations = []
        
        for category, risk in category_risks.items():
            if risk >= 0.5:
                recommendations.append(
                    f"Avoid or carefully review {category} listings"
                )
            elif risk >= 0.3:
                recommendations.append(
                    f"Enhanced monitoring recommended for {category}"
                )
                
        if not recommendations:
            recommendations.append("Current risk levels are acceptable")
            
        return recommendations
        
    def _generate_check_id(self) -> str:
        import uuid
        return f"CHK-{datetime.utcnow().strftime('%Y%m%d')}-{str(uuid.uuid4())[:8]}"
        
    def _serialize_check(self, check: ComplianceCheck) -> Dict[str, Any]:
        return {
            "check_id": check.check_id,
            "item_id": check.item_id,
            "category": check.category,
            "status": check.status.value,
            "issues": check.issues,
            "recommendations": check.recommendations,
            "risk_score": check.risk_score,
            "checked_at": check.checked_at.isoformat()
        }
        
    def _serialize_tax_record(self, record: TaxRecord) -> Dict[str, Any]:
        return {
            "transaction_id": record.transaction_id,
            "date": record.date.isoformat(),
            "type": record.type,
            "amount": record.amount,
            "tax_amount": record.tax_amount,
            "category": record.category,
            "description": record.description
        }


class PolicyChecker:
    async def check_vero_compliance(self, brand: str, title: str, 
                                  description: str) -> Dict[str, Any]:
        # List of known VERO brands
        vero_brands = [
            "nike", "adidas", "apple", "samsung", "sony", "microsoft",
            "louis vuitton", "gucci", "chanel", "rolex", "omega"
        ]
        
        text_to_check = f"{brand} {title} {description}".lower()
        
        for vero_brand in vero_brands:
            if vero_brand in text_to_check:
                return {
                    "potential_violation": True,
                    "reason": f"Contains VERO brand: {vero_brand}",
                    "brand": vero_brand
                }
                
        return {"potential_violation": False}
        
    async def check_content_compliance(self, title: str, 
                                     description: str) -> Dict[str, Any]:
        issues = []
        recommendations = []
        risk = 0.0
        
        # Prohibited terms
        prohibited_terms = [
            "replica", "fake", "copy", "inspired by", "style",
            "not authentic", "oem", "compatible", "generic"
        ]
        
        text = f"{title} {description}".lower()
        
        for term in prohibited_terms:
            if term in text:
                issues.append(f"Prohibited term found: '{term}'")
                recommendations.append(f"Remove term '{term}' from listing")
                risk += 0.2
                
        # Check for keyword manipulation
        if len(title) > 80:
            issues.append("Title too long - possible keyword stuffing")
            recommendations.append("Shorten title to under 80 characters")
            risk += 0.1
            
        return {
            "issues": issues,
            "recommendations": recommendations,
            "risk": min(risk, 1.0)
        }


class TaxCalculator:
    def __init__(self):
        self.sales_tax_rates = {
            "CA": 0.0725,
            "NY": 0.08,
            "TX": 0.0625,
            "FL": 0.06,
            "DEFAULT": 0.07
        }
        
    async def calculate_purchase_tax(self, transaction: Dict[str, Any]) -> TaxRecord:
        amount = transaction.get("amount", 0)
        state = transaction.get("state", "DEFAULT")
        
        # No sales tax on purchases for resale (with resale certificate)
        tax_amount = 0.0
        
        return TaxRecord(
            transaction_id=transaction.get("id"),
            date=datetime.utcnow(),
            type="purchase",
            amount=amount,
            tax_amount=tax_amount,
            category=transaction.get("category", "unknown"),
            description=f"Purchase: {transaction.get('item_title', 'N/A')}"
        )
        
    async def calculate_sales_tax(self, transaction: Dict[str, Any]) -> TaxRecord:
        amount = transaction.get("amount", 0)
        buyer_state = transaction.get("buyer_state", "DEFAULT")
        
        # Calculate sales tax
        tax_rate = self.sales_tax_rates.get(buyer_state, self.sales_tax_rates["DEFAULT"])
        tax_amount = amount * tax_rate
        
        return TaxRecord(
            transaction_id=transaction.get("id"),
            date=datetime.utcnow(),
            type="sale",
            amount=amount,
            tax_amount=tax_amount,
            category=transaction.get("category", "unknown"),
            description=f"Sale to {buyer_state}: {transaction.get('item_title', 'N/A')}"
        )
        
    def update_rates(self, new_rates: Dict[str, float]):
        self.sales_tax_rates.update(new_rates)


class FraudDetector:
    def __init__(self):
        self.risk_indicators = {
            "new_account": 0.3,
            "high_value_first_purchase": 0.4,
            "shipping_billing_mismatch": 0.3,
            "multiple_failed_payments": 0.5,
            "unusual_quantity": 0.2,
            "rapid_purchases": 0.3
        }
        
    async def analyze_transaction(self, transaction: Dict[str, Any]) -> Dict[str, Any]:
        indicators = []
        total_risk = 0.0
        
        # Check account age
        account_age_days = transaction.get("account_age_days", 365)
        if account_age_days < 30:
            indicators.append("new_account")
            total_risk += self.risk_indicators["new_account"]
            
        # Check transaction value
        amount = transaction.get("amount", 0)
        avg_transaction = transaction.get("buyer_avg_purchase", 100)
        if amount > avg_transaction * 3 and account_age_days < 90:
            indicators.append("high_value_first_purchase")
            total_risk += self.risk_indicators["high_value_first_purchase"]
            
        # Check addresses
        if transaction.get("shipping_zip") != transaction.get("billing_zip"):
            indicators.append("shipping_billing_mismatch")
            total_risk += self.risk_indicators["shipping_billing_mismatch"]
            
        # Determine risk level
        if total_risk >= 0.7:
            risk_level = "high"
            action = "manual_review"
        elif total_risk >= 0.4:
            risk_level = "medium"
            action = "enhanced_verification"
        else:
            risk_level = "low"
            action = "proceed"
            
        return {
            "risk_level": risk_level,
            "risk_score": total_risk,
            "indicators": indicators,
            "action": action
        }
        
    def update_indicators(self, new_indicators: Dict[str, float]):
        self.risk_indicators.update(new_indicators)
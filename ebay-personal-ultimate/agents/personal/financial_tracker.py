"""
Financial Tracker with Tax Features
Comprehensive financial tracking and tax preparation for eBay arbitrage
"""

import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta, date
from dataclasses import dataclass, field
from decimal import Decimal
import logging
from collections import defaultdict
import csv
import json
from enum import Enum

from base_agent import BaseAgent, AgentMessage, MessagePriority
from database.connection import DatabaseSession
from database.models import Item, Order, Expense


class ExpenseCategory(Enum):
    """Categories for business expenses"""
    INVENTORY = "inventory"
    SHIPPING = "shipping"
    SUPPLIES = "supplies"
    EBAY_FEES = "ebay_fees"
    ADVERTISING = "advertising"
    MILEAGE = "mileage"
    HOME_OFFICE = "home_office"
    SOFTWARE = "software"
    EQUIPMENT = "equipment"
    OTHER = "other"


@dataclass
class TaxSummary:
    """Tax summary for a period"""
    period_start: date
    period_end: date
    gross_income: Decimal
    total_expenses: Decimal
    net_income: Decimal
    estimated_tax: Decimal
    quarterly_payment: Decimal
    expense_breakdown: Dict[ExpenseCategory, Decimal]
    deductions_available: List[Dict[str, Any]]


@dataclass
class FinancialMetrics:
    """Key financial metrics"""
    revenue: Decimal
    expenses: Decimal
    gross_profit: Decimal
    net_profit: Decimal
    roi: float
    profit_margin: float
    inventory_turnover: float
    cash_flow: Decimal
    outstanding_inventory_value: Decimal


@dataclass
class MonthlyStatement:
    """Monthly financial statement"""
    month: str
    year: int
    revenue: Decimal
    cost_of_goods_sold: Decimal
    gross_profit: Decimal
    operating_expenses: Decimal
    net_profit: Decimal
    items_sold: int
    average_sale_price: Decimal
    best_performing_category: str
    tax_liability: Decimal


class FinancialTrackerAgent(BaseAgent):
    """
    Comprehensive financial tracking and tax preparation agent
    """
    
    def __init__(self):
        super().__init__("financial_tracker", "Financial Tracker")
        self.logger = logging.getLogger(__name__)
        self.tax_rates = {
            "self_employment": 0.153,  # 15.3% SE tax
            "federal_income": 0.22,    # 22% bracket (adjustable)
            "state_income": 0.05,      # 5% state (adjustable)
            "quarterly_safe_harbor": 1.1  # 110% safe harbor
        }
        self.mileage_rate = 0.655  # 2023 IRS standard mileage rate
        self.home_office_percentage = 0.0  # User configurable
        
    async def initialize(self):
        """Initialize financial tracker"""
        self.logger.info("Initializing financial tracker with tax features")
        
        # Load user tax settings
        await self._load_tax_settings()
        
        # Start periodic reports
        asyncio.create_task(self._generate_periodic_reports())
        
    async def _load_tax_settings(self):
        """Load user's tax configuration"""
        # In production, load from database
        # For now, use defaults
        pass
        
    async def handle_message(self, message: AgentMessage) -> Optional[Dict[str, Any]]:
        """Handle incoming messages"""
        if message.message_type == "get_financial_summary":
            return await self._get_financial_summary(message.content)
        elif message.message_type == "calculate_taxes":
            return await self._calculate_taxes(message.content)
        elif message.message_type == "record_expense":
            return await self._record_expense(message.content)
        elif message.message_type == "generate_tax_report":
            return await self._generate_tax_report(message.content)
        elif message.message_type == "get_profit_loss":
            return await self._get_profit_loss_statement(message.content)
        elif message.message_type == "track_mileage":
            return await self._track_mileage(message.content)
        elif message.message_type == "export_for_accountant":
            return await self._export_for_accountant(message.content)
            
        return None
        
    async def _get_financial_summary(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Get comprehensive financial summary"""
        start_date = params.get("start_date", datetime.utcnow() - timedelta(days=30))
        end_date = params.get("end_date", datetime.utcnow())
        
        async with DatabaseSession() as session:
            # Get revenue
            orders = await self._get_orders_in_period(session, start_date, end_date)
            revenue = sum(Decimal(str(order.sale_price)) for order in orders)
            
            # Get COGS
            items_sold = await self._get_items_sold_in_period(session, start_date, end_date)
            cogs = sum(Decimal(str(item.purchase_price)) for item in items_sold)
            
            # Get expenses
            expenses = await self._get_expenses_in_period(session, start_date, end_date)
            total_expenses = sum(Decimal(str(exp.amount)) for exp in expenses)
            
            # Calculate fees
            ebay_fees = revenue * Decimal("0.13")  # Approximate 13% eBay fees
            
            # Get inventory value
            inventory_value = await self._calculate_inventory_value(session)
            
        # Calculate metrics
        gross_profit = revenue - cogs
        operating_expenses = total_expenses + ebay_fees
        net_profit = gross_profit - operating_expenses
        
        metrics = FinancialMetrics(
            revenue=revenue,
            expenses=operating_expenses,
            gross_profit=gross_profit,
            net_profit=net_profit,
            roi=float(net_profit / cogs * 100) if cogs > 0 else 0,
            profit_margin=float(net_profit / revenue * 100) if revenue > 0 else 0,
            inventory_turnover=float(cogs / inventory_value * 365 / (end_date - start_date).days) if inventory_value > 0 else 0,
            cash_flow=net_profit,  # Simplified
            outstanding_inventory_value=inventory_value
        )
        
        return {
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat()
            },
            "metrics": {
                "revenue": float(metrics.revenue),
                "expenses": float(metrics.expenses),
                "gross_profit": float(metrics.gross_profit),
                "net_profit": float(metrics.net_profit),
                "roi_percentage": metrics.roi,
                "profit_margin_percentage": metrics.profit_margin,
                "inventory_turnover": metrics.inventory_turnover,
                "cash_flow": float(metrics.cash_flow),
                "inventory_value": float(metrics.outstanding_inventory_value)
            },
            "breakdown": {
                "cogs": float(cogs),
                "ebay_fees": float(ebay_fees),
                "other_expenses": float(total_expenses)
            },
            "items_sold": len(items_sold),
            "average_sale_price": float(revenue / len(orders)) if orders else 0
        }
        
    async def _calculate_taxes(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate estimated taxes"""
        year = params.get("year", datetime.utcnow().year)
        quarter = params.get("quarter")  # Optional, calculate YTD if not specified
        
        # Get financial data
        if quarter:
            start_date, end_date = self._get_quarter_dates(year, quarter)
        else:
            start_date = datetime(year, 1, 1)
            end_date = datetime.utcnow() if year == datetime.utcnow().year else datetime(year, 12, 31)
            
        financial_data = await self._get_financial_summary({
            "start_date": start_date,
            "end_date": end_date
        })
        
        net_income = Decimal(str(financial_data["metrics"]["net_profit"]))
        
        # Calculate self-employment tax
        se_income = net_income * Decimal("0.9235")  # 92.35% of net income
        se_tax = se_income * Decimal(str(self.tax_rates["self_employment"]))
        
        # Calculate income tax
        # Simplified - in reality would use tax brackets
        taxable_income = net_income - (se_tax / 2)  # Deduct half of SE tax
        federal_tax = taxable_income * Decimal(str(self.tax_rates["federal_income"]))
        state_tax = taxable_income * Decimal(str(self.tax_rates["state_income"]))
        
        total_tax = se_tax + federal_tax + state_tax
        
        # Calculate quarterly payments
        if quarter:
            quarterly_payment = total_tax
        else:
            # Estimate full year and divide by 4
            days_elapsed = (datetime.utcnow() - start_date).days
            days_in_year = 365
            projected_annual_income = net_income * Decimal(days_in_year) / Decimal(days_elapsed)
            projected_annual_tax = total_tax * Decimal(days_in_year) / Decimal(days_elapsed)
            quarterly_payment = projected_annual_tax / 4
            
        # Get deductions
        deductions = await self._calculate_deductions(start_date, end_date)
        
        return {
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "quarter": quarter,
                "year": year
            },
            "income": {
                "gross": float(financial_data["metrics"]["revenue"]),
                "net": float(net_income),
                "se_income": float(se_income)
            },
            "taxes": {
                "self_employment": float(se_tax),
                "federal_income": float(federal_tax),
                "state_income": float(state_tax),
                "total": float(total_tax),
                "effective_rate": float(total_tax / net_income * 100) if net_income > 0 else 0
            },
            "quarterly_payment": float(quarterly_payment),
            "deductions": deductions,
            "tax_savings_available": sum(d["tax_savings"] for d in deductions),
            "recommendations": self._get_tax_recommendations(financial_data, deductions)
        }
        
    def _get_quarter_dates(self, year: int, quarter: int) -> Tuple[datetime, datetime]:
        """Get start and end dates for a quarter"""
        quarters = {
            1: (datetime(year, 1, 1), datetime(year, 3, 31)),
            2: (datetime(year, 4, 1), datetime(year, 6, 30)),
            3: (datetime(year, 7, 1), datetime(year, 9, 30)),
            4: (datetime(year, 10, 1), datetime(year, 12, 31))
        }
        return quarters[quarter]
        
    async def _calculate_deductions(self, start_date: datetime, end_date: datetime) -> List[Dict[str, Any]]:
        """Calculate available tax deductions"""
        deductions = []
        
        async with DatabaseSession() as session:
            # Home office deduction
            if self.home_office_percentage > 0:
                # Simplified method: $5 per sq ft, max 300 sq ft
                home_office_deduction = min(self.home_office_percentage * 1500, 1500)  # Max $1,500
                deductions.append({
                    "type": "home_office",
                    "description": "Home Office Deduction (Simplified Method)",
                    "amount": home_office_deduction,
                    "tax_savings": home_office_deduction * self.tax_rates["federal_income"]
                })
                
            # Mileage deduction
            mileage_expenses = await self._get_mileage_expenses(session, start_date, end_date)
            if mileage_expenses:
                total_miles = sum(exp.quantity for exp in mileage_expenses)
                mileage_deduction = total_miles * self.mileage_rate
                deductions.append({
                    "type": "mileage",
                    "description": f"Business Mileage ({total_miles} miles @ ${self.mileage_rate}/mile)",
                    "amount": float(mileage_deduction),
                    "tax_savings": float(mileage_deduction * self.tax_rates["federal_income"])
                })
                
            # Equipment depreciation
            equipment_expenses = await self._get_equipment_expenses(session, start_date, end_date)
            if equipment_expenses:
                # Section 179 deduction for equipment under $2,700
                equipment_total = sum(exp.amount for exp in equipment_expenses if exp.amount < 2700)
                deductions.append({
                    "type": "section_179",
                    "description": "Section 179 Equipment Deduction",
                    "amount": float(equipment_total),
                    "tax_savings": float(equipment_total * self.tax_rates["federal_income"])
                })
                
            # Software subscriptions
            software_expenses = await self._get_software_expenses(session, start_date, end_date)
            if software_expenses:
                software_total = sum(exp.amount for exp in software_expenses)
                deductions.append({
                    "type": "software",
                    "description": "Software and Subscriptions",
                    "amount": float(software_total),
                    "tax_savings": float(software_total * self.tax_rates["federal_income"])
                })
                
        return deductions
        
    async def _record_expense(self, expense_data: Dict[str, Any]) -> Dict[str, Any]:
        """Record a business expense"""
        async with DatabaseSession() as session:
            expense = Expense(
                category=expense_data["category"],
                amount=Decimal(str(expense_data["amount"])),
                description=expense_data.get("description", ""),
                date=expense_data.get("date", datetime.utcnow()),
                receipt_url=expense_data.get("receipt_url"),
                is_deductible=expense_data.get("is_deductible", True),
                quantity=expense_data.get("quantity", 1),  # For mileage
                metadata=expense_data.get("metadata", {})
            )
            
            session.add(expense)
            await session.commit()
            
            return {
                "status": "success",
                "expense_id": expense.id,
                "category": expense.category,
                "amount": float(expense.amount),
                "tax_deductible": expense.is_deductible
            }
            
    async def _generate_tax_report(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Generate comprehensive tax report"""
        year = params.get("year", datetime.utcnow().year - 1)
        report_type = params.get("type", "schedule_c")  # schedule_c, quarterly, annual
        
        # Get full year data
        start_date = datetime(year, 1, 1)
        end_date = datetime(year, 12, 31)
        
        financial_summary = await self._get_financial_summary({
            "start_date": start_date,
            "end_date": end_date
        })
        
        tax_calculation = await self._calculate_taxes({
            "year": year
        })
        
        # Get expense categories for Schedule C
        expense_breakdown = await self._get_expense_breakdown_by_category(start_date, end_date)
        
        if report_type == "schedule_c":
            return {
                "form": "Schedule C",
                "year": year,
                "business_name": "eBay Reselling Business",
                "principal_business": "Online Retail",
                "business_code": "454110",  # Electronic Shopping
                "gross_receipts": float(financial_summary["metrics"]["revenue"]),
                "returns_allowances": 0,  # Track returns separately if needed
                "cogs": float(financial_summary["breakdown"]["cogs"]),
                "gross_income": float(financial_summary["metrics"]["gross_profit"]),
                "expenses": {
                    "advertising": float(expense_breakdown.get(ExpenseCategory.ADVERTISING, 0)),
                    "car_truck": float(expense_breakdown.get(ExpenseCategory.MILEAGE, 0)),
                    "commissions_fees": float(financial_summary["breakdown"]["ebay_fees"]),
                    "insurance": 0,  # Track if applicable
                    "legal_professional": 0,  # Track if applicable
                    "office_expense": float(expense_breakdown.get(ExpenseCategory.SUPPLIES, 0)),
                    "supplies": float(expense_breakdown.get(ExpenseCategory.SUPPLIES, 0)),
                    "travel": 0,  # Track if applicable
                    "utilities": float(expense_breakdown.get(ExpenseCategory.HOME_OFFICE, 0) * 0.2),  # Portion of home office
                    "other": float(expense_breakdown.get(ExpenseCategory.OTHER, 0))
                },
                "total_expenses": float(financial_summary["metrics"]["expenses"]),
                "net_profit": float(financial_summary["metrics"]["net_profit"]),
                "deductions": tax_calculation["deductions"],
                "notes": [
                    "Home office deduction calculated using simplified method",
                    "Mileage tracked using standard mileage rate",
                    "All receipts and documentation available upon request"
                ]
            }
            
        elif report_type == "quarterly":
            quarterly_data = []
            for quarter in range(1, 5):
                q_start, q_end = self._get_quarter_dates(year, quarter)
                q_tax = await self._calculate_taxes({
                    "year": year,
                    "quarter": quarter
                })
                quarterly_data.append({
                    "quarter": quarter,
                    "income": q_tax["income"]["net"],
                    "estimated_tax": q_tax["quarterly_payment"],
                    "due_date": self._get_quarterly_due_date(year, quarter)
                })
                
            return {
                "type": "Quarterly Estimated Tax",
                "year": year,
                "quarters": quarterly_data,
                "total_estimated_tax": sum(q["estimated_tax"] for q in quarterly_data),
                "payment_vouchers": [f"1040-ES Voucher {q}" for q in range(1, 5)]
            }
            
        return {}
        
    def _get_quarterly_due_date(self, year: int, quarter: int) -> str:
        """Get quarterly tax payment due date"""
        due_dates = {
            1: f"{year}-04-15",
            2: f"{year}-06-15",
            3: f"{year}-09-15",
            4: f"{year + 1}-01-15"
        }
        return due_dates[quarter]
        
    async def _get_profit_loss_statement(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Generate profit & loss statement"""
        start_date = params.get("start_date", datetime.utcnow().replace(day=1))
        end_date = params.get("end_date", datetime.utcnow())
        
        # Get financial data
        summary = await self._get_financial_summary({
            "start_date": start_date,
            "end_date": end_date
        })
        
        # Get detailed expense breakdown
        expense_breakdown = await self._get_expense_breakdown_by_category(start_date, end_date)
        
        return {
            "statement_period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat()
            },
            "income": {
                "gross_sales": summary["metrics"]["revenue"],
                "returns_allowances": 0,  # Track if needed
                "net_sales": summary["metrics"]["revenue"]
            },
            "cogs": {
                "beginning_inventory": 0,  # Track if using accrual
                "purchases": summary["breakdown"]["cogs"],
                "ending_inventory": 0,  # Track if using accrual
                "total_cogs": summary["breakdown"]["cogs"]
            },
            "gross_profit": summary["metrics"]["gross_profit"],
            "operating_expenses": {
                "ebay_fees": summary["breakdown"]["ebay_fees"],
                "shipping": float(expense_breakdown.get(ExpenseCategory.SHIPPING, 0)),
                "supplies": float(expense_breakdown.get(ExpenseCategory.SUPPLIES, 0)),
                "advertising": float(expense_breakdown.get(ExpenseCategory.ADVERTISING, 0)),
                "software": float(expense_breakdown.get(ExpenseCategory.SOFTWARE, 0)),
                "other": float(expense_breakdown.get(ExpenseCategory.OTHER, 0)),
                "total": summary["metrics"]["expenses"]
            },
            "net_income": summary["metrics"]["net_profit"],
            "metrics": {
                "gross_margin": (summary["metrics"]["gross_profit"] / summary["metrics"]["revenue"] * 100) if summary["metrics"]["revenue"] > 0 else 0,
                "net_margin": summary["metrics"]["profit_margin_percentage"],
                "expense_ratio": (summary["metrics"]["expenses"] / summary["metrics"]["revenue"] * 100) if summary["metrics"]["revenue"] > 0 else 0
            }
        }
        
    async def _track_mileage(self, mileage_data: Dict[str, Any]) -> Dict[str, Any]:
        """Track business mileage"""
        # Record as expense with mileage category
        expense_data = {
            "category": ExpenseCategory.MILEAGE.value,
            "amount": mileage_data["miles"] * self.mileage_rate,
            "quantity": mileage_data["miles"],
            "description": f"Business mileage: {mileage_data.get('purpose', 'Sourcing')}",
            "date": mileage_data.get("date", datetime.utcnow()),
            "metadata": {
                "start_location": mileage_data.get("start_location"),
                "end_location": mileage_data.get("end_location"),
                "purpose": mileage_data.get("purpose"),
                "miles": mileage_data["miles"]
            }
        }
        
        result = await self._record_expense(expense_data)
        
        return {
            **result,
            "miles": mileage_data["miles"],
            "deduction_amount": float(expense_data["amount"]),
            "mileage_rate": self.mileage_rate
        }
        
    async def _export_for_accountant(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Export financial data for accountant"""
        year = params.get("year", datetime.utcnow().year)
        format_type = params.get("format", "csv")  # csv, quickbooks, json
        
        # Gather all financial data
        start_date = datetime(year, 1, 1)
        end_date = datetime(year, 12, 31)
        
        async with DatabaseSession() as session:
            # Get all transactions
            orders = await self._get_orders_in_period(session, start_date, end_date)
            expenses = await self._get_expenses_in_period(session, start_date, end_date)
            items = await self._get_items_sold_in_period(session, start_date, end_date)
            
        if format_type == "csv":
            # Create CSV files
            files_created = []
            
            # Sales CSV
            sales_file = f"ebay_sales_{year}.csv"
            with open(sales_file, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(["Date", "Order ID", "Item", "Sale Price", "eBay Fees", "Net Amount"])
                for order in orders:
                    fees = float(order.sale_price) * 0.13
                    writer.writerow([
                        order.sale_date.strftime("%Y-%m-%d"),
                        order.id,
                        order.item.title if order.item else "Unknown",
                        order.sale_price,
                        f"{fees:.2f}",
                        f"{order.sale_price - fees:.2f}"
                    ])
            files_created.append(sales_file)
            
            # Expenses CSV
            expenses_file = f"ebay_expenses_{year}.csv"
            with open(expenses_file, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(["Date", "Category", "Description", "Amount", "Tax Deductible"])
                for expense in expenses:
                    writer.writerow([
                        expense.date.strftime("%Y-%m-%d"),
                        expense.category,
                        expense.description,
                        expense.amount,
                        "Yes" if expense.is_deductible else "No"
                    ])
            files_created.append(expenses_file)
            
            # Inventory CSV
            inventory_file = f"ebay_inventory_{year}.csv"
            with open(inventory_file, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(["Purchase Date", "Item", "Purchase Price", "Sale Date", "Sale Price", "Profit"])
                for item in items:
                    writer.writerow([
                        item.purchase_date.strftime("%Y-%m-%d"),
                        item.title,
                        item.purchase_price,
                        item.sale_date.strftime("%Y-%m-%d") if item.sale_date else "Not Sold",
                        item.sale_price or 0,
                        (item.sale_price or 0) - item.purchase_price
                    ])
            files_created.append(inventory_file)
            
            return {
                "status": "success",
                "format": "csv",
                "files_created": files_created,
                "instructions": "CSV files created for import into accounting software"
            }
            
        elif format_type == "quickbooks":
            # Create QuickBooks IIF format
            iif_file = f"ebay_quickbooks_{year}.iif"
            # Simplified IIF example - in production would be complete
            with open(iif_file, 'w') as f:
                f.write("!TRNS\tTRNSTYPE\tDATE\tACCNT\tAMOUNT\tMEMO\n")
                for order in orders:
                    f.write(f"TRNS\tCASH SALE\t{order.sale_date.strftime('%m/%d/%Y')}\tSales\t{order.sale_price}\teBay Sale\n")
                    f.write("SPL\tCASH SALE\t\tUndeposited Funds\t{order.sale_price}\t\n")
                    f.write("ENDTRNS\n")
                    
            return {
                "status": "success",
                "format": "quickbooks",
                "file_created": iif_file,
                "instructions": "Import IIF file into QuickBooks using File > Import > IIF Files"
            }
            
        elif format_type == "json":
            # Create comprehensive JSON export
            export_data = {
                "year": year,
                "business_info": {
                    "name": "eBay Reselling Business",
                    "type": "Sole Proprietorship",
                    "ein": "Pending"  # User should update
                },
                "summary": await self._get_financial_summary({
                    "start_date": start_date,
                    "end_date": end_date
                }),
                "tax_summary": await self._calculate_taxes({"year": year}),
                "monthly_statements": [],
                "transactions": {
                    "sales": [
                        {
                            "date": order.sale_date.isoformat(),
                            "amount": float(order.sale_price),
                            "description": f"Sale of {order.item.title if order.item else 'item'}"
                        }
                        for order in orders
                    ],
                    "expenses": [
                        {
                            "date": expense.date.isoformat(),
                            "category": expense.category,
                            "amount": float(expense.amount),
                            "description": expense.description,
                            "deductible": expense.is_deductible
                        }
                        for expense in expenses
                    ]
                }
            }
            
            # Add monthly summaries
            for month in range(1, 13):
                month_start = datetime(year, month, 1)
                month_end = datetime(year, month + 1, 1) if month < 12 else datetime(year + 1, 1, 1)
                month_summary = await self._get_financial_summary({
                    "start_date": month_start,
                    "end_date": month_end
                })
                export_data["monthly_statements"].append({
                    "month": month,
                    "summary": month_summary
                })
                
            json_file = f"ebay_financial_export_{year}.json"
            with open(json_file, 'w') as f:
                json.dump(export_data, f, indent=2, default=str)
                
            return {
                "status": "success",
                "format": "json",
                "file_created": json_file,
                "data_included": list(export_data.keys())
            }
            
        return {
            "status": "error",
            "message": f"Unsupported format: {format_type}"
        }
        
    async def _get_expense_breakdown_by_category(self, 
                                               start_date: datetime, 
                                               end_date: datetime) -> Dict[ExpenseCategory, Decimal]:
        """Get expense totals by category"""
        async with DatabaseSession() as session:
            expenses = await self._get_expenses_in_period(session, start_date, end_date)
            
        breakdown = defaultdict(Decimal)
        for expense in expenses:
            try:
                category = ExpenseCategory(expense.category)
                breakdown[category] += Decimal(str(expense.amount))
            except ValueError:
                breakdown[ExpenseCategory.OTHER] += Decimal(str(expense.amount))
                
        return dict(breakdown)
        
    def _get_tax_recommendations(self, 
                                financial_data: Dict[str, Any], 
                                deductions: List[Dict[str, Any]]) -> List[str]:
        """Generate tax saving recommendations"""
        recommendations = []
        
        # Check if maximizing deductions
        total_deductions = sum(d["amount"] for d in deductions)
        if total_deductions < financial_data["metrics"]["net_profit"] * 0.2:
            recommendations.append("Consider tracking more business expenses to maximize deductions")
            
        # Home office deduction
        if not any(d["type"] == "home_office" for d in deductions):
            recommendations.append("Set up home office deduction if you work from home")
            
        # Retirement contributions
        recommendations.append("Consider SEP-IRA or Solo 401(k) to reduce taxable income")
        
        # Quarterly payments
        if financial_data["metrics"]["net_profit"] > 5000:
            recommendations.append("Make quarterly estimated tax payments to avoid penalties")
            
        # Record keeping
        recommendations.append("Maintain detailed records and receipts for all business expenses")
        
        return recommendations
        
    async def _generate_periodic_reports(self):
        """Generate periodic financial reports"""
        while True:
            try:
                # Generate monthly report on the 1st
                if datetime.utcnow().day == 1:
                    last_month = datetime.utcnow().replace(day=1) - timedelta(days=1)
                    await self._generate_monthly_report(last_month.year, last_month.month)
                    
                # Generate quarterly report
                if datetime.utcnow().day == 1 and datetime.utcnow().month in [1, 4, 7, 10]:
                    quarter = (datetime.utcnow().month - 1) // 3
                    await self._generate_quarterly_report(datetime.utcnow().year, quarter)
                    
                # Sleep until next day
                await asyncio.sleep(86400)  # 24 hours
                
            except Exception as e:
                self.logger.error(f"Error generating periodic reports: {e}")
                await asyncio.sleep(3600)  # Retry in 1 hour
                
    async def _generate_monthly_report(self, year: int, month: int):
        """Generate monthly financial report"""
        # Send to dashboard and email
        month_start = datetime(year, month, 1)
        month_end = datetime(year, month + 1, 1) if month < 12 else datetime(year + 1, 1, 1)
        
        summary = await self._get_financial_summary({
            "start_date": month_start,
            "end_date": month_end
        })
        
        # Notify other agents
        await self.send_message(
            "dashboard",
            "monthly_financial_report",
            {
                "year": year,
                "month": month,
                "summary": summary
            }
        )
        
    async def _generate_quarterly_report(self, year: int, quarter: int):
        """Generate quarterly tax report"""
        tax_data = await self._calculate_taxes({
            "year": year,
            "quarter": quarter
        })
        
        # Notify user about quarterly taxes
        await self.send_message(
            "notification_manager",
            "quarterly_tax_reminder",
            {
                "quarter": quarter,
                "year": year,
                "amount_due": tax_data["quarterly_payment"],
                "due_date": self._get_quarterly_due_date(year, quarter)
            },
            priority=MessagePriority.HIGH
        )
        
    # Database helper methods
    async def _get_orders_in_period(self, session, start_date: datetime, end_date: datetime):
        """Get orders in date range"""
        from sqlalchemy import select, and_
        
        stmt = select(Order).where(
            and_(
                Order.sale_date >= start_date,
                Order.sale_date <= end_date
            )
        )
        
        result = await session.execute(stmt)
        return result.scalars().all()
        
    async def _get_items_sold_in_period(self, session, start_date: datetime, end_date: datetime):
        """Get items sold in date range"""
        from sqlalchemy import select, and_
        
        stmt = select(Item).where(
            and_(
                Item.sale_date >= start_date,
                Item.sale_date <= end_date,
                Item.status == "sold"
            )
        )
        
        result = await session.execute(stmt)
        return result.scalars().all()
        
    async def _get_expenses_in_period(self, session, start_date: datetime, end_date: datetime):
        """Get expenses in date range"""
        from sqlalchemy import select, and_
        
        stmt = select(Expense).where(
            and_(
                Expense.date >= start_date,
                Expense.date <= end_date
            )
        )
        
        result = await session.execute(stmt)
        return result.scalars().all()
        
    async def _get_mileage_expenses(self, session, start_date: datetime, end_date: datetime):
        """Get mileage expenses"""
        from sqlalchemy import select, and_
        
        stmt = select(Expense).where(
            and_(
                Expense.date >= start_date,
                Expense.date <= end_date,
                Expense.category == ExpenseCategory.MILEAGE.value
            )
        )
        
        result = await session.execute(stmt)
        return result.scalars().all()
        
    async def _get_equipment_expenses(self, session, start_date: datetime, end_date: datetime):
        """Get equipment expenses"""
        from sqlalchemy import select, and_
        
        stmt = select(Expense).where(
            and_(
                Expense.date >= start_date,
                Expense.date <= end_date,
                Expense.category == ExpenseCategory.EQUIPMENT.value
            )
        )
        
        result = await session.execute(stmt)
        return result.scalars().all()
        
    async def _get_software_expenses(self, session, start_date: datetime, end_date: datetime):
        """Get software expenses"""
        from sqlalchemy import select, and_
        
        stmt = select(Expense).where(
            and_(
                Expense.date >= start_date,
                Expense.date <= end_date,
                Expense.category == ExpenseCategory.SOFTWARE.value
            )
        )
        
        result = await session.execute(stmt)
        return result.scalars().all()
        
    async def _calculate_inventory_value(self, session):
        """Calculate current inventory value"""
        from sqlalchemy import select, and_
        
        stmt = select(Item).where(
            Item.status.in_(["listed", "purchased", "in_transit"])
        )
        
        result = await session.execute(stmt)
        items = result.scalars().all()
        
        return sum(Decimal(str(item.purchase_price)) for item in items)
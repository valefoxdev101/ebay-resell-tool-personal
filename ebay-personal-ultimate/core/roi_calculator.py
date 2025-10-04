"""
ROI Calculator - Ensures 40% minimum ROI requirement
"""
from decimal import Decimal
from typing import Dict, Tuple


class ROICalculator:
    """Calculate Return on Investment with 40% minimum threshold."""
    
    MIN_ROI_PERCENT = Decimal("40.0")
    
    @staticmethod
    def calculate_roi(
        product_cost: Decimal,
        shipping_cost: Decimal,
        selling_price: Decimal,
        ebay_fee_percent: Decimal = Decimal("0.10"),
        payment_fee_percent: Decimal = Decimal("0.03")
    ) -> Dict[str, Decimal]:
        """
        Calculate ROI and profit metrics.
        
        Args:
            product_cost: Cost of the product
            shipping_cost: Shipping cost to customer
            selling_price: Price to sell on eBay
            ebay_fee_percent: eBay fees as percentage (default 10%)
            payment_fee_percent: Payment processing fees (default 3%)
            
        Returns:
            Dict with roi, profit, margin, and profitability flag
        """
        # Calculate total fees
        total_fee_percent = ebay_fee_percent + payment_fee_percent
        total_fees = selling_price * total_fee_percent
        
        # Calculate total cost and profit
        total_cost = product_cost + shipping_cost + total_fees
        profit = selling_price - total_cost
        
        # Calculate ROI and profit margin
        roi = (profit / total_cost) * 100 if total_cost > 0 else Decimal("0")
        profit_margin = (profit / selling_price) * 100 if selling_price > 0 else Decimal("0")
        
        return {
            'roi': roi,
            'profit': profit,
            'profit_margin': profit_margin,
            'total_cost': total_cost,
            'total_fees': total_fees,
            'meets_minimum': roi >= ROICalculator.MIN_ROI_PERCENT
        }
    
    @staticmethod
    def calculate_minimum_price(
        product_cost: Decimal,
        shipping_cost: Decimal,
        ebay_fee_percent: Decimal = Decimal("0.10"),
        payment_fee_percent: Decimal = Decimal("0.03"),
        return_rate: Decimal = Decimal("0.02")
    ) -> Decimal:
        """
        Calculate minimum selling price to achieve 40% ROI.
        
        Args:
            product_cost: Cost of the product
            shipping_cost: Shipping cost to customer  
            ebay_fee_percent: eBay fees as percentage
            payment_fee_percent: Payment processing fees
            return_rate: Expected return rate (default 2%)
            
        Returns:
            Minimum selling price for 40% ROI
        """
        # Adjust costs for expected returns
        base_cost = product_cost + shipping_cost
        effective_cost = base_cost / (1 - return_rate)
        
        # Calculate minimum price for 40% ROI
        # Formula: price = (cost * (1 + ROI)) / (1 - total_fee_rate)
        total_fee_rate = ebay_fee_percent + payment_fee_percent
        target_roi = ROICalculator.MIN_ROI_PERCENT / 100  # Convert to decimal
        
        min_price = (effective_cost * (1 + target_roi)) / (1 - total_fee_rate)
        
        return min_price.quantize(Decimal("0.01"))  # Round to cents
    
    @staticmethod
    def is_profitable(
        product_cost: Decimal,
        shipping_cost: Decimal,
        market_price: Decimal,
        ebay_fee_percent: Decimal = Decimal("0.10"),
        payment_fee_percent: Decimal = Decimal("0.03")
    ) -> Tuple[bool, Dict[str, Decimal]]:
        """
        Check if a product meets profitability requirements at market price.
        
        Args:
            product_cost: Cost of the product
            shipping_cost: Shipping cost to customer
            market_price: Current market selling price
            ebay_fee_percent: eBay fees as percentage
            payment_fee_percent: Payment processing fees
            
        Returns:
            Tuple of (is_profitable, metrics_dict)
        """
        metrics = ROICalculator.calculate_roi(
            product_cost, shipping_cost, market_price,
            ebay_fee_percent, payment_fee_percent
        )
        
        min_price = ROICalculator.calculate_minimum_price(
            product_cost, shipping_cost,
            ebay_fee_percent, payment_fee_percent
        )
        
        metrics['minimum_price'] = min_price
        metrics['price_difference'] = market_price - min_price
        
        is_profitable = metrics['meets_minimum'] and market_price >= min_price
        
        return is_profitable, metrics
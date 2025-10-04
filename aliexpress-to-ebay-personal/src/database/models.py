"""
Simple database models for personal dropshipping tool
Using SQLAlchemy with SQLite for local storage
"""

from sqlalchemy import create_engine, Column, String, Float, Integer, DateTime, Boolean, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import json

Base = declarative_base()


class Product(Base):
    """Track products listed from AliExpress to eBay"""
    __tablename__ = 'products'
    
    id = Column(Integer, primary_key=True)
    aliexpress_id = Column(String(50), unique=True, nullable=False)
    aliexpress_url = Column(Text, nullable=False)
    ebay_item_id = Column(String(50), unique=True)
    
    # Product info
    title = Column(String(200), nullable=False)
    aliexpress_price = Column(Float, nullable=False)
    ebay_price = Column(Float)
    quantity_available = Column(Integer, default=0)
    
    # Status
    active = Column(Boolean, default=True)
    last_checked = Column(DateTime, default=datetime.utcnow)
    last_updated = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Metrics
    views = Column(Integer, default=0)
    watchers = Column(Integer, default=0)
    sold_quantity = Column(Integer, default=0)
    total_profit = Column(Float, default=0.0)
    
    # Additional data
    images = Column(JSON)  # List of image URLs
    variations = Column(JSON)  # Product variations data
    specifications = Column(JSON)  # Product specs
    

class Order(Base):
    """Track orders that need fulfillment"""
    __tablename__ = 'orders'
    
    id = Column(Integer, primary_key=True)
    ebay_order_id = Column(String(50), unique=True, nullable=False)
    ebay_item_id = Column(String(50), nullable=False)
    aliexpress_id = Column(String(50), nullable=False)
    
    # Order details
    buyer_username = Column(String(100))
    buyer_email = Column(String(200))
    quantity = Column(Integer, nullable=False)
    sale_price = Column(Float, nullable=False)
    shipping_cost = Column(Float, default=0.0)
    
    # Fulfillment
    status = Column(String(50), default='pending')  # pending, ordered, shipped, delivered, cancelled
    aliexpress_order_id = Column(String(100))
    tracking_number = Column(String(100))
    
    # Shipping address
    ship_to_name = Column(String(200))
    ship_to_address = Column(Text)
    ship_to_city = Column(String(100))
    ship_to_state = Column(String(50))
    ship_to_zip = Column(String(20))
    ship_to_country = Column(String(50))
    
    # Dates
    order_date = Column(DateTime, nullable=False)
    paid_date = Column(DateTime)
    shipped_date = Column(DateTime)
    estimated_delivery = Column(DateTime)
    
    # Financial
    aliexpress_cost = Column(Float)
    ebay_fees = Column(Float)
    paypal_fees = Column(Float)
    profit = Column(Float)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PriceHistory(Base):
    """Track price changes on AliExpress"""
    __tablename__ = 'price_history'
    
    id = Column(Integer, primary_key=True)
    aliexpress_id = Column(String(50), nullable=False)
    price = Column(Float, nullable=False)
    currency = Column(String(10), default='USD')
    recorded_at = Column(DateTime, default=datetime.utcnow)
    
    # Optional tracking
    shipping_cost = Column(Float)
    discount_percentage = Column(Float)
    

class Setting(Base):
    """Store application settings"""
    __tablename__ = 'settings'
    
    id = Column(Integer, primary_key=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ActivityLog(Base):
    """Log important activities"""
    __tablename__ = 'activity_logs'
    
    id = Column(Integer, primary_key=True)
    activity_type = Column(String(50), nullable=False)  # listing_created, order_placed, price_updated, etc.
    description = Column(Text)
    metadata = Column(JSON)
    success = Column(Boolean, default=True)
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


# Database initialization
def init_database(db_path: str = "personal_dropshipping.db"):
    """Initialize the database"""
    engine = create_engine(f'sqlite:///{db_path}', echo=False)
    Base.metadata.create_all(engine)
    return engine


def get_session(engine):
    """Get a database session"""
    Session = sessionmaker(bind=engine)
    return Session()


# Helper functions
def get_or_create_setting(session, key: str, default_value: str = None):
    """Get a setting or create it with default value"""
    setting = session.query(Setting).filter_by(key=key).first()
    if not setting and default_value is not None:
        setting = Setting(key=key, value=default_value)
        session.add(setting)
        session.commit()
    return setting


def log_activity(session, activity_type: str, description: str, 
                 metadata: dict = None, success: bool = True, error: str = None):
    """Log an activity"""
    log = ActivityLog(
        activity_type=activity_type,
        description=description,
        metadata=metadata,
        success=success,
        error_message=error
    )
    session.add(log)
    session.commit()
    return log
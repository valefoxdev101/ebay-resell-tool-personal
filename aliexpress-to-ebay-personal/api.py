#!/usr/bin/env python
"""
REST API for Personal AliExpress to eBay Dropshipping Tool
Provides web endpoints for all functionality
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import os
import sys
import logging
import json
from functools import wraps
import threading
import time

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from main import PersonalDropshippingBot
from src.database.models import (
    init_database, get_session, Product, Order, PriceHistory, 
    Setting, ActivityLog, log_activity
)
from sqlalchemy import func, desc, and_, or_
from config.personal_config import *

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'your-secret-key-here')
app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{DATABASE_PATH}'
CORS(app, supports_credentials=True)

# Initialize login manager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Logger setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize database
engine = init_database(DATABASE_PATH)
db_session = get_session(engine)

# Global bot instance
bot = None
bot_lock = threading.Lock()

# Simple user model for authentication
class User(UserMixin):
    def __init__(self, id):
        self.id = id

# Single user for personal use
USERS = {
    'admin': generate_password_hash('changeme123')  # Change this password!
}

@login_manager.user_loader
def load_user(user_id):
    if user_id in USERS:
        return User(user_id)
    return None

def get_bot():
    """Get or create bot instance"""
    global bot
    with bot_lock:
        if bot is None:
            bot = PersonalDropshippingBot()
    return bot

def handle_errors(f):
    """Decorator for consistent error handling"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except Exception as e:
            logger.error(f"Error in {f.__name__}: {str(e)}")
            return jsonify({
                'success': False,
                'error': str(e)
            }), 500
    return decorated_function

# Authentication endpoints
@app.route('/api/auth/login', methods=['POST'])
@handle_errors
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    if username in USERS and check_password_hash(USERS[username], password):
        user = User(username)
        login_user(user, remember=True)
        return jsonify({
            'success': True,
            'user': {'username': username}
        })
    
    return jsonify({
        'success': False,
        'error': 'Invalid credentials'
    }), 401

@app.route('/api/auth/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    return jsonify({'success': True})

@app.route('/api/auth/check', methods=['GET'])
def check_auth():
    if current_user.is_authenticated:
        return jsonify({
            'authenticated': True,
            'user': {'username': current_user.id}
        })
    return jsonify({'authenticated': False})

# Dashboard endpoints
@app.route('/api/dashboard/stats', methods=['GET'])
@login_required
@handle_errors
def dashboard_stats():
    # Get statistics
    total_products = db_session.query(Product).count()
    active_products = db_session.query(Product).filter_by(active=True).count()
    total_orders = db_session.query(Order).count()
    pending_orders = db_session.query(Order).filter_by(status='pending').count()
    
    # Revenue calculations
    total_revenue = db_session.query(
        func.sum(Order.sale_price * Order.quantity)
    ).scalar() or 0
    
    total_profit = db_session.query(
        func.sum(Order.profit)
    ).scalar() or 0
    
    # Recent activity
    recent_activities = db_session.query(ActivityLog).order_by(
        desc(ActivityLog.created_at)
    ).limit(10).all()
    
    return jsonify({
        'success': True,
        'stats': {
            'totalProducts': total_products,
            'activeProducts': active_products,
            'totalOrders': total_orders,
            'pendingOrders': pending_orders,
            'totalRevenue': float(total_revenue),
            'totalProfit': float(total_profit),
            'recentActivities': [{
                'id': a.id,
                'type': a.activity_type,
                'description': a.description,
                'success': a.success,
                'createdAt': a.created_at.isoformat()
            } for a in recent_activities]
        }
    })

# Product endpoints
@app.route('/api/products', methods=['GET'])
@login_required
@handle_errors
def get_products():
    # Get query parameters
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    search = request.args.get('search', '')
    active_only = request.args.get('active', 'true').lower() == 'true'
    sort_by = request.args.get('sort_by', 'created_at')
    sort_order = request.args.get('sort_order', 'desc')
    
    # Build query
    query = db_session.query(Product)
    
    if active_only:
        query = query.filter_by(active=True)
    
    if search:
        query = query.filter(
            or_(
                Product.title.contains(search),
                Product.aliexpress_id.contains(search),
                Product.ebay_item_id.contains(search)
            )
        )
    
    # Apply sorting
    if sort_order == 'desc':
        query = query.order_by(desc(getattr(Product, sort_by)))
    else:
        query = query.order_by(getattr(Product, sort_by))
    
    # Paginate
    total = query.count()
    products = query.offset((page - 1) * per_page).limit(per_page).all()
    
    return jsonify({
        'success': True,
        'products': [{
            'id': p.id,
            'aliexpressId': p.aliexpress_id,
            'aliexpressUrl': p.aliexpress_url,
            'ebayItemId': p.ebay_item_id,
            'title': p.title,
            'aliexpressPrice': p.aliexpress_price,
            'ebayPrice': p.ebay_price,
            'quantityAvailable': p.quantity_available,
            'active': p.active,
            'views': p.views,
            'watchers': p.watchers,
            'soldQuantity': p.sold_quantity,
            'totalProfit': p.total_profit,
            'images': p.images,
            'lastChecked': p.last_checked.isoformat() if p.last_checked else None,
            'createdAt': p.created_at.isoformat()
        } for p in products],
        'pagination': {
            'page': page,
            'perPage': per_page,
            'total': total,
            'pages': (total + per_page - 1) // per_page
        }
    })

@app.route('/api/products/<int:product_id>', methods=['GET'])
@login_required
@handle_errors
def get_product(product_id):
    product = db_session.query(Product).get(product_id)
    if not product:
        return jsonify({'success': False, 'error': 'Product not found'}), 404
    
    # Get price history
    price_history = db_session.query(PriceHistory).filter_by(
        aliexpress_id=product.aliexpress_id
    ).order_by(desc(PriceHistory.recorded_at)).limit(30).all()
    
    return jsonify({
        'success': True,
        'product': {
            'id': product.id,
            'aliexpressId': product.aliexpress_id,
            'aliexpressUrl': product.aliexpress_url,
            'ebayItemId': product.ebay_item_id,
            'title': product.title,
            'aliexpressPrice': product.aliexpress_price,
            'ebayPrice': product.ebay_price,
            'quantityAvailable': product.quantity_available,
            'active': product.active,
            'views': product.views,
            'watchers': product.watchers,
            'soldQuantity': product.sold_quantity,
            'totalProfit': product.total_profit,
            'images': product.images,
            'variations': product.variations,
            'specifications': product.specifications,
            'lastChecked': product.last_checked.isoformat() if product.last_checked else None,
            'createdAt': product.created_at.isoformat(),
            'priceHistory': [{
                'price': h.price,
                'recordedAt': h.recorded_at.isoformat()
            } for h in price_history]
        }
    })

@app.route('/api/products/list', methods=['POST'])
@login_required
@handle_errors
def list_product():
    data = request.get_json()
    aliexpress_url = data.get('url')
    
    if not aliexpress_url:
        return jsonify({'success': False, 'error': 'URL is required'}), 400
    
    # Run in background to avoid timeout
    def list_product_task():
        bot = get_bot()
        success = bot.find_and_list_product(aliexpress_url)
        if success:
            log_activity(
                db_session,
                'api_listing_created',
                f'Product listed via API: {aliexpress_url}',
                {'url': aliexpress_url}
            )
    
    thread = threading.Thread(target=list_product_task)
    thread.start()
    
    return jsonify({
        'success': True,
        'message': 'Product listing started. Check dashboard for status.'
    })

@app.route('/api/products/<int:product_id>/update-price', methods=['POST'])
@login_required
@handle_errors
def update_product_price(product_id):
    product = db_session.query(Product).get(product_id)
    if not product:
        return jsonify({'success': False, 'error': 'Product not found'}), 404
    
    data = request.get_json()
    new_price = data.get('price')
    
    if new_price is None:
        return jsonify({'success': False, 'error': 'Price is required'}), 400
    
    bot = get_bot()
    success = bot.ebay_client.revise_listing(
        product.ebay_item_id,
        {'StartPrice': str(new_price)}
    )
    
    if success:
        product.ebay_price = new_price
        db_session.commit()
        
        log_activity(
            db_session,
            'price_updated_manual',
            f'Manual price update for {product.title}',
            {'old_price': product.ebay_price, 'new_price': new_price}
        )
        
        return jsonify({'success': True})
    
    return jsonify({'success': False, 'error': 'Failed to update eBay listing'}), 500

@app.route('/api/products/<int:product_id>/end', methods=['POST'])
@login_required
@handle_errors
def end_listing(product_id):
    product = db_session.query(Product).get(product_id)
    if not product:
        return jsonify({'success': False, 'error': 'Product not found'}), 404
    
    data = request.get_json()
    reason = data.get('reason', 'NotAvailable')
    
    bot = get_bot()
    success = bot.ebay_client.end_listing(product.ebay_item_id, reason)
    
    if success:
        product.active = False
        db_session.commit()
        
        log_activity(
            db_session,
            'listing_ended_manual',
            f'Manually ended listing for {product.title}',
            {'reason': reason}
        )
        
        return jsonify({'success': True})
    
    return jsonify({'success': False, 'error': 'Failed to end listing'}), 500

# Order endpoints
@app.route('/api/orders', methods=['GET'])
@login_required
@handle_errors
def get_orders():
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    status = request.args.get('status', '')
    search = request.args.get('search', '')
    
    query = db_session.query(Order)
    
    if status:
        query = query.filter_by(status=status)
    
    if search:
        query = query.filter(
            or_(
                Order.ebay_order_id.contains(search),
                Order.buyer_username.contains(search),
                Order.tracking_number.contains(search)
            )
        )
    
    query = query.order_by(desc(Order.order_date))
    
    total = query.count()
    orders = query.offset((page - 1) * per_page).limit(per_page).all()
    
    return jsonify({
        'success': True,
        'orders': [{
            'id': o.id,
            'ebayOrderId': o.ebay_order_id,
            'ebayItemId': o.ebay_item_id,
            'aliexpressId': o.aliexpress_id,
            'buyerUsername': o.buyer_username,
            'buyerEmail': o.buyer_email,
            'quantity': o.quantity,
            'salePrice': o.sale_price,
            'shippingCost': o.shipping_cost,
            'status': o.status,
            'trackingNumber': o.tracking_number,
            'shipTo': {
                'name': o.ship_to_name,
                'address': o.ship_to_address,
                'city': o.ship_to_city,
                'state': o.ship_to_state,
                'zip': o.ship_to_zip,
                'country': o.ship_to_country
            },
            'orderDate': o.order_date.isoformat(),
            'paidDate': o.paid_date.isoformat() if o.paid_date else None,
            'shippedDate': o.shipped_date.isoformat() if o.shipped_date else None,
            'profit': o.profit
        } for o in orders],
        'pagination': {
            'page': page,
            'perPage': per_page,
            'total': total,
            'pages': (total + per_page - 1) // per_page
        }
    })

@app.route('/api/orders/<int:order_id>', methods=['GET'])
@login_required
@handle_errors
def get_order(order_id):
    order = db_session.query(Order).get(order_id)
    if not order:
        return jsonify({'success': False, 'error': 'Order not found'}), 404
    
    # Get associated product
    product = db_session.query(Product).filter_by(
        ebay_item_id=order.ebay_item_id
    ).first()
    
    return jsonify({
        'success': True,
        'order': {
            'id': order.id,
            'ebayOrderId': order.ebay_order_id,
            'ebayItemId': order.ebay_item_id,
            'aliexpressId': order.aliexpress_id,
            'aliexpressOrderId': order.aliexpress_order_id,
            'buyerUsername': order.buyer_username,
            'buyerEmail': order.buyer_email,
            'quantity': order.quantity,
            'salePrice': order.sale_price,
            'shippingCost': order.shipping_cost,
            'status': order.status,
            'trackingNumber': order.tracking_number,
            'shipTo': {
                'name': order.ship_to_name,
                'address': order.ship_to_address,
                'city': order.ship_to_city,
                'state': order.ship_to_state,
                'zip': order.ship_to_zip,
                'country': order.ship_to_country
            },
            'orderDate': order.order_date.isoformat(),
            'paidDate': order.paid_date.isoformat() if order.paid_date else None,
            'shippedDate': order.shipped_date.isoformat() if order.shipped_date else None,
            'estimatedDelivery': order.estimated_delivery.isoformat() if order.estimated_delivery else None,
            'aliexpressCost': order.aliexpress_cost,
            'ebayFees': order.ebay_fees,
            'paypalFees': order.paypal_fees,
            'profit': order.profit,
            'product': {
                'title': product.title if product else 'Unknown',
                'aliexpressUrl': product.aliexpress_url if product else None
            }
        }
    })

@app.route('/api/orders/<int:order_id>/status', methods=['PUT'])
@login_required
@handle_errors
def update_order_status(order_id):
    order = db_session.query(Order).get(order_id)
    if not order:
        return jsonify({'success': False, 'error': 'Order not found'}), 404
    
    data = request.get_json()
    new_status = data.get('status')
    tracking_number = data.get('trackingNumber')
    aliexpress_order_id = data.get('aliexpressOrderId')
    
    if new_status:
        order.status = new_status
    
    if tracking_number:
        order.tracking_number = tracking_number
    
    if aliexpress_order_id:
        order.aliexpress_order_id = aliexpress_order_id
    
    if new_status == 'shipped' and not order.shipped_date:
        order.shipped_date = datetime.utcnow()
        order.estimated_delivery = datetime.utcnow() + timedelta(days=20)
    
    db_session.commit()
    
    log_activity(
        db_session,
        'order_status_updated',
        f'Order {order.ebay_order_id} status updated to {new_status}',
        {'order_id': order_id, 'new_status': new_status}
    )
    
    return jsonify({'success': True})

# Tools endpoints
@app.route('/api/tools/check-orders', methods=['POST'])
@login_required
@handle_errors
def trigger_check_orders():
    def check_orders_task():
        bot = get_bot()
        bot.check_new_orders()
    
    thread = threading.Thread(target=check_orders_task)
    thread.start()
    
    return jsonify({
        'success': True,
        'message': 'Order check started'
    })

@app.route('/api/tools/update-prices', methods=['POST'])
@login_required
@handle_errors
def trigger_update_prices():
    def update_prices_task():
        bot = get_bot()
        bot.check_and_update_prices()
    
    thread = threading.Thread(target=update_prices_task)
    thread.start()
    
    return jsonify({
        'success': True,
        'message': 'Price update started'
    })

@app.route('/api/tools/search-products', methods=['POST'])
@login_required
@handle_errors
def search_aliexpress():
    data = request.get_json()
    keyword = data.get('keyword')
    max_results = data.get('maxResults', 10)
    
    if not keyword:
        return jsonify({'success': False, 'error': 'Keyword is required'}), 400
    
    bot = get_bot()
    products = bot.scraper.search_products(keyword, max_results)
    
    # Calculate profit for each
    results = []
    for p in products:
        price = p.get('price', 0)
        ebay_price = round(price * PRICE_MULTIPLIER, 2)
        profit = ebay_price - price
        margin = (profit / ebay_price * 100) if ebay_price > 0 else 0
        
        results.append({
            'title': p.get('title'),
            'url': p.get('url'),
            'image': p.get('image'),
            'aliexpressPrice': price,
            'ebayPrice': ebay_price,
            'profit': profit,
            'profitMargin': margin
        })
    
    return jsonify({
        'success': True,
        'results': results
    })

# Settings endpoints
@app.route('/api/settings', methods=['GET'])
@login_required
@handle_errors
def get_settings():
    settings = db_session.query(Setting).all()
    return jsonify({
        'success': True,
        'settings': {s.key: s.value for s in settings}
    })

@app.route('/api/settings', methods=['PUT'])
@login_required
@handle_errors
def update_settings():
    data = request.get_json()
    
    for key, value in data.items():
        setting = db_session.query(Setting).filter_by(key=key).first()
        if setting:
            setting.value = str(value)
        else:
            setting = Setting(key=key, value=str(value))
            db_session.add(setting)
    
    db_session.commit()
    
    return jsonify({'success': True})

# Analytics endpoints
@app.route('/api/analytics/sales', methods=['GET'])
@login_required
@handle_errors
def sales_analytics():
    days = int(request.args.get('days', 30))
    start_date = datetime.utcnow() - timedelta(days=days)
    
    # Daily sales
    daily_sales = db_session.query(
        func.date(Order.order_date).label('date'),
        func.count(Order.id).label('orders'),
        func.sum(Order.sale_price * Order.quantity).label('revenue'),
        func.sum(Order.profit).label('profit')
    ).filter(
        Order.order_date >= start_date
    ).group_by(
        func.date(Order.order_date)
    ).all()
    
    # Top products
    top_products = db_session.query(
        Product.title,
        Product.ebay_item_id,
        func.sum(Order.quantity).label('sold'),
        func.sum(Order.sale_price * Order.quantity).label('revenue')
    ).join(
        Order, Product.ebay_item_id == Order.ebay_item_id
    ).filter(
        Order.order_date >= start_date
    ).group_by(
        Product.id
    ).order_by(
        desc('revenue')
    ).limit(10).all()
    
    return jsonify({
        'success': True,
        'analytics': {
            'dailySales': [{
                'date': sale.date,
                'orders': sale.orders,
                'revenue': float(sale.revenue or 0),
                'profit': float(sale.profit or 0)
            } for sale in daily_sales],
            'topProducts': [{
                'title': p.title,
                'ebayItemId': p.ebay_item_id,
                'sold': p.sold,
                'revenue': float(p.revenue)
            } for p in top_products]
        }
    })

# WebSocket support for real-time updates
from flask_socketio import SocketIO, emit, join_room, leave_room

socketio = SocketIO(app, cors_allowed_origins="*")

@socketio.on('connect')
def handle_connect():
    if current_user.is_authenticated:
        join_room(f'user_{current_user.id}')
        emit('connected', {'status': 'Connected to real-time updates'})

@socketio.on('disconnect')
def handle_disconnect():
    if current_user.is_authenticated:
        leave_room(f'user_{current_user.id}')

# Activity log streaming
def stream_activity(activity_type, description, metadata=None):
    """Send real-time activity updates"""
    if current_user.is_authenticated:
        socketio.emit('activity', {
            'type': activity_type,
            'description': description,
            'metadata': metadata,
            'timestamp': datetime.utcnow().isoformat()
        }, room=f'user_{current_user.id}')

if __name__ == '__main__':
    # Run with WebSocket support
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)
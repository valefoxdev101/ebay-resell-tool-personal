# Personal AliExpress to eBay Dropshipping Tool

A simplified personal automation tool for listing AliExpress products on eBay and managing orders.

## Quick Start

### 1. Installation

```bash
# Clone the repository
git clone https://github.com/valefoxdev101/aliexpress-to-ebay-personal.git
cd aliexpress-to-ebay-personal

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configuration

1. Copy your personal config:
   ```bash
   cp config/personal_config.py.example config/personal_config.py
   ```

2. Edit `config/personal_config.py` with your credentials:
   - eBay API credentials (get from https://developer.ebay.com)
   - Business rules (profit margins, pricing)
   - Database settings

### 3. Get eBay Token

```bash
python scripts/get_ebay_token.py
```

Follow the URL to authorize and get your user token.

### 4. Run the Bot

```bash
# Run with scheduled tasks
python main.py

# Or run specific commands
python scripts/list_product.py https://www.aliexpress.com/item/1234567890.html
```

## Features

- **Automated Listing**: Scrape AliExpress products and list on eBay
- **Price Monitoring**: Track price changes and update listings
- **Order Management**: Monitor new orders and prepare for fulfillment
- **Simple Database**: SQLite for local storage
- **Scheduled Tasks**: Automatic price updates and order checks

## Project Structure

```
├── config/
│   └── personal_config.py    # Your credentials and settings
├── src/
│   ├── scrapers/            # AliExpress scraping
│   ├── ebay_api/           # eBay API integration
│   └── database/           # Database models
├── scripts/                # Utility scripts
├── logs/                   # Application logs
└── main.py                # Main application
```

## Usage Examples

### List a Single Product

```python
from main import PersonalDropshippingBot

bot = PersonalDropshippingBot()
bot.find_and_list_product("https://www.aliexpress.com/item/1234567890.html")
```

### Check Orders

```python
bot.check_new_orders()
```

### Update Prices

```python
bot.check_and_update_prices()
```

## Database

The tool uses SQLite to store:
- Products (AliExpress URL, eBay ID, prices)
- Orders (buyer info, status, tracking)
- Price history
- Activity logs

View data:
```bash
sqlite3 personal_dropshipping.db
.tables
SELECT * FROM products;
```

## Troubleshooting

1. **Selenium Issues**: Install Chrome/Chromium browser
2. **eBay API Errors**: Check token expiration (renew every 18 months)
3. **Scraping Failures**: Update selectors in `aliexpress_scraper.py`

## Security Notes

- Never commit `personal_config.py` with real credentials
- Use `.gitignore` to exclude sensitive files
- Keep your eBay token secure
- Monitor your API usage limits

## Frontend Application

This tool now includes a complete web interface! See [frontend/README.md](frontend/README.md) for details.

### Quick Start with Frontend

1. Start the backend API:
   ```bash
   python api.py
   ```

2. Start the frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

3. Open http://localhost:3000 and login with:
   - Username: `admin`
   - Password: `changeme123`

### Features
- Modern React dashboard
- Real-time order tracking
- Analytics and charts
- Product research tools
- Settings management

## Disclaimer

This tool is for personal use only. Always comply with:
- eBay's selling policies
- AliExpress terms of service
- Local business regulations
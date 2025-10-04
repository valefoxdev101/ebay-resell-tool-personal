"""
Simplified AliExpress scraper for personal use
Uses Selenium for reliable data extraction
"""

import time
import random
from typing import Dict, List, Optional
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import undetected_chromedriver as uc
from decimal import Decimal
import re
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class PersonalAliExpressScraper:
    """Simplified scraper for personal use - no complex anti-detection needed"""
    
    def __init__(self, headless: bool = True):
        self.headless = headless
        self.driver = None
        
    def setup_driver(self):
        """Setup Chrome driver with basic options"""
        options = uc.ChromeOptions()
        if self.headless:
            options.add_argument('--headless')
        
        # Basic options for stability
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        
        self.driver = uc.Chrome(options=options)
        self.driver.implicitly_wait(10)
        
    def close(self):
        """Close the driver"""
        if self.driver:
            self.driver.quit()
            
    def random_delay(self, min_seconds: float = 1, max_seconds: float = 3):
        """Add random delay to appear more human"""
        time.sleep(random.uniform(min_seconds, max_seconds))
        
    def get_product_details(self, url: str) -> Optional[Dict]:
        """
        Scrape product details from AliExpress URL
        
        Returns:
            Dict with product details or None if failed
        """
        if not self.driver:
            self.setup_driver()
            
        try:
            logger.info(f"Scraping product: {url}")
            self.driver.get(url)
            self.random_delay(2, 4)
            
            # Wait for page to load
            WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.CLASS_NAME, "product-title"))
            )
            
            product = {}
            
            # Get title
            try:
                title_elem = self.driver.find_element(By.CLASS_NAME, "product-title")
                product['title'] = title_elem.text.strip()
            except NoSuchElementException:
                logger.warning("Could not find product title")
                product['title'] = "Unknown Product"
            
            # Get price
            product['price'] = self._extract_price()
            
            # Get images
            product['images'] = self._extract_images()
            
            # Get description/specifications
            product['description'] = self._extract_description()
            
            # Get shipping info
            product['shipping'] = self._extract_shipping_info()
            
            # Get seller info
            product['seller'] = self._extract_seller_info()
            
            # Get variations if any
            product['variations'] = self._extract_variations()
            
            # Get item specifics
            product['specifics'] = self._extract_specifications()
            
            # Add metadata
            product['url'] = url
            product['product_id'] = self._extract_product_id(url)
            
            return product
            
        except TimeoutException:
            logger.error(f"Timeout while loading {url}")
            return None
        except Exception as e:
            logger.error(f"Error scraping {url}: {str(e)}")
            return None
    
    def _extract_price(self) -> Dict[str, float]:
        """Extract price information"""
        price_info = {
            'current': 0.0,
            'original': 0.0,
            'currency': 'USD'
        }
        
        try:
            # Try multiple selectors for price
            price_selectors = [
                ".product-price-value",
                ".uniform-banner-box-price",
                ".price-now",
                "[class*='Price']"
            ]
            
            for selector in price_selectors:
                try:
                    price_elem = self.driver.find_element(By.CSS_SELECTOR, selector)
                    price_text = price_elem.text
                    
                    # Extract numeric price
                    price_match = re.search(r'[\d,]+\.?\d*', price_text)
                    if price_match:
                        price_info['current'] = float(price_match.group().replace(',', ''))
                        break
                except:
                    continue
                    
        except Exception as e:
            logger.warning(f"Could not extract price: {e}")
            
        return price_info
    
    def _extract_images(self) -> List[str]:
        """Extract product images"""
        images = []
        
        try:
            # Main image
            main_image = self.driver.find_element(By.CSS_SELECTOR, ".magnifier-image")
            if main_image:
                images.append(main_image.get_attribute('src'))
            
            # Thumbnail images
            thumbnails = self.driver.find_elements(By.CSS_SELECTOR, ".images-view-item img")
            for thumb in thumbnails[:10]:  # Limit to 10 images
                img_url = thumb.get_attribute('src')
                if img_url:
                    # Convert thumbnail to full size
                    full_url = img_url.replace('_50x50.jpg', '')
                    images.append(full_url)
                    
        except Exception as e:
            logger.warning(f"Could not extract images: {e}")
            
        return list(set(images))  # Remove duplicates
    
    def _extract_description(self) -> str:
        """Extract product description"""
        description = ""
        
        try:
            # Try to find and click description tab
            desc_tab = self.driver.find_element(By.XPATH, "//div[contains(text(), 'Description')]")
            desc_tab.click()
            self.random_delay(1, 2)
            
            # Get description content
            desc_elem = self.driver.find_element(By.CSS_SELECTOR, ".product-description")
            description = desc_elem.text
            
        except:
            # Fallback: try to get any visible description
            try:
                desc_elem = self.driver.find_element(By.CSS_SELECTOR, "[class*='description']")
                description = desc_elem.text
            except:
                logger.warning("Could not extract description")
                
        return description
    
    def _extract_shipping_info(self) -> Dict:
        """Extract shipping information"""
        shipping = {
            'free_shipping': False,
            'estimated_days_min': 15,
            'estimated_days_max': 30,
            'cost': 0.0
        }
        
        try:
            shipping_elem = self.driver.find_element(By.CSS_SELECTOR, ".dynamic-shipping")
            shipping_text = shipping_elem.text.lower()
            
            if 'free shipping' in shipping_text or 'free' in shipping_text:
                shipping['free_shipping'] = True
                
            # Extract delivery time
            days_match = re.search(r'(\d+)-(\d+)\s*days', shipping_text)
            if days_match:
                shipping['estimated_days_min'] = int(days_match.group(1))
                shipping['estimated_days_max'] = int(days_match.group(2))
                
        except Exception as e:
            logger.warning(f"Could not extract shipping info: {e}")
            
        return shipping
    
    def _extract_seller_info(self) -> Dict:
        """Extract seller information"""
        seller = {
            'name': 'Unknown',
            'rating': 0.0,
            'positive_feedback': 0.0
        }
        
        try:
            # Seller name
            seller_elem = self.driver.find_element(By.CSS_SELECTOR, ".shop-name")
            seller['name'] = seller_elem.text.strip()
            
            # Seller rating
            rating_elem = self.driver.find_element(By.CSS_SELECTOR, ".rating-value")
            seller['rating'] = float(rating_elem.text)
            
        except Exception as e:
            logger.warning(f"Could not extract seller info: {e}")
            
        return seller
    
    def _extract_variations(self) -> List[Dict]:
        """Extract product variations (color, size, etc.)"""
        variations = []
        
        try:
            # Find all SKU properties
            sku_props = self.driver.find_elements(By.CSS_SELECTOR, ".sku-property")
            
            for prop in sku_props:
                prop_name = prop.find_element(By.CSS_SELECTOR, ".sku-property-title").text
                
                # Get all options for this property
                options = []
                option_elems = prop.find_elements(By.CSS_SELECTOR, ".sku-property-item")
                
                for option in option_elems:
                    option_data = {
                        'name': option.get_attribute('title') or option.text,
                        'image': None
                    }
                    
                    # Check if option has image
                    try:
                        img = option.find_element(By.TAG_NAME, "img")
                        option_data['image'] = img.get_attribute('src')
                    except:
                        pass
                        
                    options.append(option_data)
                
                variations.append({
                    'name': prop_name,
                    'options': options
                })
                
        except Exception as e:
            logger.warning(f"Could not extract variations: {e}")
            
        return variations
    
    def _extract_specifications(self) -> Dict:
        """Extract product specifications"""
        specs = {}
        
        try:
            # Click on specifications tab if exists
            spec_tab = self.driver.find_element(By.XPATH, "//div[contains(text(), 'Specifications')]")
            spec_tab.click()
            self.random_delay(1, 2)
            
            # Get specification items
            spec_items = self.driver.find_elements(By.CSS_SELECTOR, ".product-property-item")
            
            for item in spec_items:
                try:
                    key = item.find_element(By.CSS_SELECTOR, ".property-title").text
                    value = item.find_element(By.CSS_SELECTOR, ".property-value").text
                    specs[key] = value
                except:
                    continue
                    
        except Exception as e:
            logger.warning(f"Could not extract specifications: {e}")
            
        return specs
    
    def _extract_product_id(self, url: str) -> str:
        """Extract product ID from URL"""
        match = re.search(r'/item/(\d+)\.html', url)
        if match:
            return match.group(1)
        return ""
    
    def search_products(self, keyword: str, max_results: int = 10) -> List[Dict]:
        """
        Search for products by keyword
        
        Args:
            keyword: Search term
            max_results: Maximum number of results to return
            
        Returns:
            List of product summaries
        """
        if not self.driver:
            self.setup_driver()
            
        products = []
        
        try:
            # Go to AliExpress
            self.driver.get("https://www.aliexpress.com")
            self.random_delay(2, 4)
            
            # Find search box and search
            search_box = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, "search-key"))
            )
            search_box.clear()
            search_box.send_keys(keyword)
            search_box.submit()
            
            self.random_delay(3, 5)
            
            # Wait for results
            WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "[class*='list--gallery']"))
            )
            
            # Get product items
            items = self.driver.find_elements(By.CSS_SELECTOR, "[class*='list--gallery'] > div")[:max_results]
            
            for item in items:
                try:
                    product = {}
                    
                    # Get link
                    link_elem = item.find_element(By.CSS_SELECTOR, "a")
                    product['url'] = link_elem.get_attribute('href')
                    
                    # Get title
                    title_elem = item.find_element(By.CSS_SELECTOR, "[class*='title']")
                    product['title'] = title_elem.text
                    
                    # Get price
                    price_elem = item.find_element(By.CSS_SELECTOR, "[class*='price']")
                    price_text = price_elem.text
                    price_match = re.search(r'[\d,]+\.?\d*', price_text)
                    if price_match:
                        product['price'] = float(price_match.group().replace(',', ''))
                    
                    # Get image
                    img_elem = item.find_element(By.TAG_NAME, "img")
                    product['image'] = img_elem.get_attribute('src')
                    
                    products.append(product)
                    
                except Exception as e:
                    logger.warning(f"Error parsing search result: {e}")
                    continue
                    
        except Exception as e:
            logger.error(f"Error searching for {keyword}: {e}")
            
        return products
#!/usr/bin/env python
"""
Setup script for personal dropshipping tool
Run this after installing requirements to set up the environment
"""

import os
import sys
import shutil


def setup_directories():
    """Create necessary directories"""
    dirs = [
        'logs',
        'product_images',
        'backups',
        'scripts',
        'src/scrapers',
        'src/ebay_api',
        'src/database',
        'config'
    ]
    
    for dir_path in dirs:
        os.makedirs(dir_path, exist_ok=True)
        print(f"✓ Created directory: {dir_path}")


def check_config():
    """Check if personal config exists"""
    config_path = 'config/personal_config.py'
    example_path = 'config/personal_config.py.example'
    
    if not os.path.exists(config_path):
        if os.path.exists(example_path):
            print("\n⚠️  Personal config not found!")
            print(f"Please copy {example_path} to {config_path}")
            print("and update with your credentials.")
            
            copy = input("\nCopy example config now? (y/n): ").strip().lower()
            if copy == 'y':
                shutil.copy(example_path, config_path)
                print(f"✓ Copied config template to {config_path}")
                print("⚠️  Remember to update it with your credentials!")
        else:
            print("✗ Config example not found!")
    else:
        print("✓ Personal config found")


def check_dependencies():
    """Check if required packages are installed"""
    required = [
        'selenium',
        'undetected_chromedriver',
        'ebaysdk',
        'sqlalchemy',
        'schedule',
        'click'
    ]
    
    missing = []
    for package in required:
        try:
            __import__(package.replace('-', '_'))
            print(f"✓ {package} installed")
        except ImportError:
            missing.append(package)
            print(f"✗ {package} not found")
    
    if missing:
        print(f"\n⚠️  Missing packages: {', '.join(missing)}")
        print("Run: pip install -r requirements.txt")
        return False
    return True


def test_chrome_driver():
    """Test if Chrome driver works"""
    print("\nTesting Chrome driver...")
    try:
        import undetected_chromedriver as uc
        driver = uc.Chrome(headless=True)
        driver.get("https://www.google.com")
        print("✓ Chrome driver working")
        driver.quit()
        return True
    except Exception as e:
        print(f"✗ Chrome driver error: {str(e)}")
        print("\nMake sure Chrome/Chromium is installed")
        return False


def main():
    print("=== Personal Dropshipping Tool Setup ===\n")
    
    # Create directories
    print("Setting up directories...")
    setup_directories()
    
    # Check config
    print("\nChecking configuration...")
    check_config()
    
    # Check dependencies
    print("\nChecking dependencies...")
    if not check_dependencies():
        sys.exit(1)
    
    # Test Chrome driver
    if not test_chrome_driver():
        print("\n⚠️  Chrome driver issues detected")
        print("The tool may not work properly for scraping")
    
    print("\n=== Setup Complete ===")
    print("\nNext steps:")
    print("1. Update config/personal_config.py with your credentials")
    print("2. Get eBay token: python scripts/get_ebay_token.py")
    print("3. Test listing: python scripts/list_product.py <url> --dry-run")
    print("4. Run bot: python main.py")


if __name__ == "__main__":
    main()
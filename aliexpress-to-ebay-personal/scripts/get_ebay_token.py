#!/usr/bin/env python
"""
Helper script to get eBay user token for API access
This will open a browser for you to authorize the app
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ebaysdk.trading import Connection
import webbrowser


def get_ebay_token():
    """
    Get eBay user token through OAuth process
    
    This is a simplified version - for production use,
    implement proper OAuth2 flow
    """
    
    print("=== eBay Token Generator ===\n")
    
    # Get credentials from user
    app_id = input("Enter your eBay App ID: ").strip()
    cert_id = input("Enter your eBay Cert ID: ").strip()
    dev_id = input("Enter your eBay Dev ID: ").strip()
    
    print("\nChoose environment:")
    print("1. Production")
    print("2. Sandbox")
    env_choice = input("Enter choice (1 or 2): ").strip()
    
    sandbox = env_choice == "2"
    
    # RuName (Redirect URL Name) - you need to set this up in your eBay developer account
    ru_name = input("\nEnter your RuName (from eBay developer account): ").strip()
    
    if sandbox:
        signin_url = f"https://signin.sandbox.ebay.com/authorize?client_id={app_id}&response_type=code&redirect_uri={ru_name}&scope=https://api.ebay.com/oauth/api_scope https://api.ebay.com/oauth/api_scope/sell.marketing.readonly https://api.ebay.com/oauth/api_scope/sell.marketing https://api.ebay.com/oauth/api_scope/sell.inventory.readonly https://api.ebay.com/oauth/api_scope/sell.inventory https://api.ebay.com/oauth/api_scope/sell.account.readonly https://api.ebay.com/oauth/api_scope/sell.account https://api.ebay.com/oauth/api_scope/sell.fulfillment.readonly https://api.ebay.com/oauth/api_scope/sell.fulfillment https://api.ebay.com/oauth/api_scope/sell.analytics.readonly"
    else:
        signin_url = f"https://auth.ebay.com/oauth2/authorize?client_id={app_id}&response_type=code&redirect_uri={ru_name}&scope=https://api.ebay.com/oauth/api_scope https://api.ebay.com/oauth/api_scope/sell.marketing.readonly https://api.ebay.com/oauth/api_scope/sell.marketing https://api.ebay.com/oauth/api_scope/sell.inventory.readonly https://api.ebay.com/oauth/api_scope/sell.inventory https://api.ebay.com/oauth/api_scope/sell.account.readonly https://api.ebay.com/oauth/api_scope/sell.account https://api.ebay.com/oauth/api_scope/sell.fulfillment.readonly https://api.ebay.com/oauth/api_scope/sell.fulfillment https://api.ebay.com/oauth/api_scope/sell.analytics.readonly"
    
    print(f"\nOpening browser to: {signin_url}")
    print("\n1. Sign in to eBay")
    print("2. Grant permissions to your app")
    print("3. You'll be redirected to your RuName URL")
    print("4. Copy the 'code' parameter from the URL")
    
    webbrowser.open(signin_url)
    
    auth_code = input("\nEnter the authorization code from the URL: ").strip()
    
    # Now exchange the auth code for a user token
    # This is simplified - in production, implement proper token exchange
    
    print("\n=== Next Steps ===")
    print("1. Use the eBay developer portal to exchange this code for a User Token")
    print("2. Or implement OAuth2 token exchange in your application")
    print("3. User tokens are valid for 18 months")
    print("\nFor the Trading API, you can also use the Auth & Auth token from:")
    print("https://developer.ebay.com/my/auth/?env=production&index=0")
    
    # Save config template
    config_template = f"""
# eBay API Credentials
EBAY_APP_ID = "{app_id}"
EBAY_CERT_ID = "{cert_id}"
EBAY_DEV_ID = "{dev_id}"
EBAY_TOKEN = "YOUR_USER_TOKEN_HERE"  # Get from eBay developer portal

# Copy these to your config/personal_config.py
"""
    
    print("\n=== Configuration Template ===")
    print(config_template)
    
    save_choice = input("\nSave this template to config_template.txt? (y/n): ").strip().lower()
    if save_choice == 'y':
        with open('config_template.txt', 'w') as f:
            f.write(config_template)
        print("Template saved to config_template.txt")


if __name__ == "__main__":
    get_ebay_token()
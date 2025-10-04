#!/usr/bin/env python3
"""
Ultimate eBay Personal Tool - 18 Agents Working 24/7
Combines the best of ebayreselltool + aliexpresstoebay
"""
import asyncio
import sys
from ai.unified_controller import UnifiedAIController
from loguru import logger

async def main():
    """Start the ultimate eBay automation system."""
    logger.info("🚀 Starting Ultimate eBay Personal Tool")
    logger.info("📊 18 Agents | 40-65% ROI | 24/7 Operation")
    
    # Initialize the unified controller
    controller = UnifiedAIController()
    await controller.initialize()
    
    # Start interactive mode
    logger.info("✅ System ready! Type 'help' for commands")
    
    while True:
        try:
            command = input("\n> ")
            if command.lower() in ['exit', 'quit']:
                break
                
            result = await controller.process_command(command)
            print(result)
            
        except KeyboardInterrupt:
            break
        except Exception as e:
            logger.error(f"Error: {e}")
    
    logger.info("👋 Shutting down...")

if __name__ == "__main__":
    asyncio.run(main())

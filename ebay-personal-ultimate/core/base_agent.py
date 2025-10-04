from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from datetime import datetime
import asyncio
import json
import logging
from dataclasses import dataclass
from enum import Enum


class MessagePriority(Enum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


@dataclass
class AgentMessage:
    sender: str
    recipient: str
    message_type: str
    content: Dict[str, Any]
    priority: MessagePriority
    timestamp: datetime
    correlation_id: Optional[str] = None


class BaseAgent(ABC):
    def __init__(self, agent_id: str, name: str):
        self.agent_id = agent_id
        self.name = name
        self.message_queue = asyncio.Queue()
        self.logger = logging.getLogger(f"{self.__class__.__name__}.{agent_id}")
        self.running = False
        self.message_handlers = {}
        self._register_handlers()
    
    @abstractmethod
    def _register_handlers(self):
        pass
    
    @abstractmethod
    async def process_message(self, message: AgentMessage):
        pass
    
    async def send_message(self, recipient: str, message_type: str, 
                          content: Dict[str, Any], priority: MessagePriority = MessagePriority.MEDIUM,
                          correlation_id: Optional[str] = None):
        message = AgentMessage(
            sender=self.agent_id,
            recipient=recipient,
            message_type=message_type,
            content=content,
            priority=priority,
            timestamp=datetime.utcnow(),
            correlation_id=correlation_id
        )
        
        from .message_broker import MessageBroker
        broker = MessageBroker.get_instance()
        await broker.route_message(message)
    
    async def receive_message(self, message: AgentMessage):
        await self.message_queue.put(message)
    
    async def start(self):
        self.running = True
        self.logger.info(f"Agent {self.name} started")
        
        while self.running:
            try:
                message = await asyncio.wait_for(
                    self.message_queue.get(), 
                    timeout=1.0
                )
                await self.process_message(message)
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                self.logger.error(f"Error processing message: {e}")
    
    async def stop(self):
        self.running = False
        self.logger.info(f"Agent {self.name} stopped")
    
    def register_handler(self, message_type: str, handler):
        self.message_handlers[message_type] = handler
    
    async def handle_message(self, message: AgentMessage):
        handler = self.message_handlers.get(message.message_type)
        if handler:
            return await handler(message)
        else:
            self.logger.warning(f"No handler for message type: {message.message_type}")
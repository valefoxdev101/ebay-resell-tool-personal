import asyncio
from typing import Dict, Optional
import logging
from base_agent import AgentMessage, BaseAgent


class MessageBroker:
    _instance: Optional['MessageBroker'] = None
    
    @classmethod
    def get_instance(cls) -> 'MessageBroker':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    def __init__(self):
        self.agents: Dict[str, BaseAgent] = {}
        self.message_log = []
        self.logger = logging.getLogger(__name__)
    
    def register_agent(self, agent: BaseAgent):
        self.agents[agent.agent_id] = agent
        self.logger.info(f"Registered agent: {agent.name} ({agent.agent_id})")
    
    def unregister_agent(self, agent_id: str):
        if agent_id in self.agents:
            del self.agents[agent_id]
            self.logger.info(f"Unregistered agent: {agent_id}")
    
    async def route_message(self, message: AgentMessage):
        self.message_log.append(message)
        
        if message.recipient == "BROADCAST":
            tasks = []
            for agent_id, agent in self.agents.items():
                if agent_id != message.sender:
                    tasks.append(agent.receive_message(message))
            await asyncio.gather(*tasks)
        elif message.recipient in self.agents:
            await self.agents[message.recipient].receive_message(message)
        else:
            self.logger.error(f"Unknown recipient: {message.recipient}")
    
    def get_message_history(self, limit: int = 100):
        return self.message_log[-limit:]
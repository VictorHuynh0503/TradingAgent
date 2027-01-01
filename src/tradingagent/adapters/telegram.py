# ==================== telegram_bot.py ====================
"""
Telegram bot functionality - handles all Telegram operations
Single responsibility: Telegram communication and command handling
"""

import requests
import threading
import time
import os
import logging
from typing import Optional, List, Callable, Dict, Any

logger = logging.getLogger(__name__)

class TelegramBot:
    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{bot_token}"
        self.last_update_id = 0
        self.listening = False
        self.command_handlers: Dict[str, Callable] = {}
        
        # Setup default commands
        self.setup_default_commands()
    
    def setup_default_commands(self):
        """Setup default command handlers"""
        self.add_command_handler('/start', self.handle_start)
        self.add_command_handler('/help', self.handle_help)
    
    def add_command_handler(self, command: str, handler: Callable):
        """Add a command handler"""
        self.command_handlers[command] = handler
    
    def send_message(self, msg: str) -> Optional[Dict]:
        """Send message to Telegram"""
        url = f"{self.base_url}/sendMessage"
        params = {
            'chat_id': self.chat_id,
            'text': msg,
            'parse_mode': 'HTML'
        }
        try:
            r = requests.get(url, params=params)
            return r.json()
        except Exception as e:
            logger.error(f"Error sending message: {e}", exc_info=True)
            return None
    
    def send_photo(self, photo_path: str, caption: str = "") -> bool:
        """Send photo to Telegram"""
        try:
            url = f"{self.base_url}/sendPhoto"
            with open(photo_path, "rb") as f:
                files = {"photo": f}
                data = {"chat_id": self.chat_id, "caption": caption}
                response = requests.post(url, files=files, data=data)
                return response.status_code == 200
        except Exception as e:
            logger.error(f"Error sending photo: {e}", exc_info=True)
            return False
    
    def get_updates(self) -> Optional[Dict]:
        """Get updates from Telegram"""
        url = f"{self.base_url}/getUpdates"
        params = {
            'offset': self.last_update_id + 1,
            'timeout': 10,
            'allowed_updates': ['message']
        }
        try:
            r = requests.get(url, params=params)
            return r.json()
        except Exception as e:
            logger.error(f"Error getting updates: {e}", exc_info=True)
            return None
    
    def process_message(self, message: Dict):
        """Process incoming messages"""
        if 'text' in message:
            text = message['text'].strip()
            chat_id = message['chat']['id']
            
            # Only respond to messages from the configured chat.
            # Match the first whitespace-delimited token exactly so /stopalgo
            # does not run the /start handler. The message keeps its full text.
            if str(chat_id) == str(self.chat_id) and text:
                token = text.split(maxsplit=1)[0].lower()
                handler = None
                for command, candidate in self.command_handlers.items():
                    if command.lower() == token:
                        handler = candidate
                        break
                if handler is not None:
                    try:
                        handler(message)
                    except Exception as e:
                        self.send_message(f"❌ Error executing command: {e}")
    
    def handle_start(self, message: Dict):
        """Default start command handler"""
        msg = "🤖 Bot is ready!\n\n"
        msg += "Available commands:\n"
        for command in self.command_handlers.keys():
            msg += f"{command}\n"
        self.send_message(msg)
    
    def handle_help(self, message: Dict):
        """Default help command handler"""
        msg = "📋 Available commands:\n"
        for command in self.command_handlers.keys():
            msg += f"{command}\n"
        self.send_message(msg)
    
    def start_listening(self):
        """Start listening for messages in a separate thread"""
        if not self.listening:
            self.listening = True
            self.listen_thread = threading.Thread(target=self._listen_loop, daemon=True)
            self.listen_thread.start()
            logger.info("Telegram bot started listening...")
    
    def stop_listening(self):
        """Stop listening for messages"""
        self.listening = False
        logger.info("Telegram bot stopped listening...")
    
    def _listen_loop(self):
        """Main listening loop"""
        while self.listening:
            try:
                updates = self.get_updates()
                if updates and updates.get('ok'):
                    for update in updates.get('result', []):
                        self.last_update_id = update['update_id']
                        if 'message' in update:
                            self.process_message(update['message'])
                
                time.sleep(1)

            except Exception as e:
                logger.error(f"Error in listen loop: {e}", exc_info=True)
                time.sleep(5)

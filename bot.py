from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
import json
import os
from datetime import datetime, timedelta
import threading
import time
import asyncio

BOT_TOKEN = "8262588818:AAH-r1F42VDY5tMyi0g9V5aqBmVjbnzTGNQ"

# ========== DATA MANAGEMENT ==========
class DataManager:
    def __init__(self, filename="reminders.json"):
        self.filename = filename
        self._ensure_data_file()
    
    def _ensure_data_file(self):
        """Create data file if it doesn't exist"""
        if not os.path.exists(self.filename):
            with open(self.filename, 'w') as f:
                json.dump({}, f)
            print(f"📁 Created new data file: {self.filename}")
    
    def load_reminders(self):
        """Load all reminders from JSON file"""
        try:
            with open(self.filename, 'r') as f:
                data = json.load(f)
                print(f"📥 Loaded {len(data)} reminders from {self.filename}")
                return data
        except Exception as e:
            print(f"❌ Error loading data: {e}")
            return {}
    
    def save_reminders(self, reminders):
        """Save reminders to JSON file"""
        try:
            with open(self.filename, 'w') as f:
                json.dump(reminders, f, indent=2)
            print(f"💾 Saved {len(reminders)} reminders to {self.filename}")
        except Exception as e:
            print(f"❌ Error saving data: {e}")

# ========== REMINDER SYSTEM ==========
class ReminderSystem:
    def __init__(self, application):
        self.application = application
        self.data_manager = DataManager()
        self.reminders = self.data_manager.load_reminders()
        self.running = True
        
        # Start background checker
        self.thread = threading.Thread(target=self._check_reminders)
        self.thread.daemon = True
        self.thread.start()
        
        print("🔄 Background reminder checker started")
    
    def _get_next_id(self):
        """Get the next available reminder ID"""
        if not self.reminders:
            return 1
        return max(int(key) for key in self.reminders.keys()) + 1
    
    def add_reminder(self, user_id, reminder_text, minutes_from_now):
        """Add a new reminder and return its ID"""
        reminder_time = datetime.now() + timedelta(minutes=minutes_from_now)
        reminder_id = self._get_next_id()
        
        reminder = {
            'id': reminder_id,
            'user_id': user_id,
            'text': reminder_text,
            'minutes': minutes_from_now,
            'time': reminder_time.isoformat(),
            'created': datetime.now().isoformat(),
            'sent': False
        }
        
        # Add to reminders dictionary
        self.reminders[str(reminder_id)] = reminder
        self.data_manager.save_reminders(self.reminders)
        
        print(f"✅ Added reminder #{reminder_id} for user {user_id}")
        return reminder_id
    
    def get_user_reminders(self, user_id):
        """Get all active reminders for a user"""
        active_reminders = []
        
        for reminder_id, reminder in self.reminders.items():
            if (reminder['user_id'] == user_id and 
                not reminder['sent'] and 
                datetime.fromisoformat(reminder['time']) > datetime.now()):
                active_reminders.append(reminder)
        
        # Sort by time (soonest first)
        active_reminders.sort(key=lambda x: x['time'])
        return active_reminders
    
    def delete_reminder(self, user_id, reminder_id):
        """Delete a specific reminder"""
        reminder_key = str(reminder_id)
        
        if (reminder_key in self.reminders and 
            self.reminders[reminder_key]['user_id'] == user_id):
            
            del self.reminders[reminder_key]
            self.data_manager.save_reminders(self.reminders)
            print(f"🗑️ Deleted reminder #{reminder_id} for user {user_id}")
            return True
        
        return False
    
    def _check_reminders(self):
        """Background thread to check and send due reminders"""
        while self.running:
            try:
                now = datetime.now()
                reminders_to_send = []
                needs_save = False
                
                # Check each reminder
                for reminder_id, reminder in self.reminders.items():
                    if (not reminder['sent'] and 
                        datetime.fromisoformat(reminder['time']) <= now):
                        
                        reminders_to_send.append(reminder)
                        reminder['sent'] = True
                        needs_save = True
                        print(f"⏰ Sending reminder #{reminder_id} to user {reminder['user_id']}")
                
                # Send due reminders
                for reminder in reminders_to_send:
                    asyncio.run_coroutine_threadsafe(
                        self._send_reminder(reminder),
                        self.application.loop
                    )
                
                # Save if any changes were made
                if needs_save:
                    self.data_manager.save_reminders(self.reminders)
                
            except Exception as e:
                print(f"❌ Error in reminder checker: {e}")
            
            time.sleep(30)  # Check every 30 seconds
    
    async def _send_reminder(self, reminder):
        """Send reminder message to user"""
        try:
            await self.application.bot.send_message(
                chat_id=reminder['user_id'],
                text=f"⏰ **REMINDER** ⏰\n\n{reminder['text']}"
            )
            print(f"📨 Sent reminder #{reminder['id']} to user {reminder['user_id']}")
        except Exception as e:
            print(f"❌ Failed to send reminder #{reminder['id']}: {e}")

# ========== COMMAND HANDLERS ==========
class CommandHandlers:
    def __init__(self, reminder_system):
        self.reminder_system = reminder_system
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Welcome message"""
        welcome_text = """
⏰ **Simple Reminder Bot** 🚀

**Commands:**
`/min 15 Call John` - Reminder in minutes
`/hour 2 Meeting` - Reminder in hours  
`/day 3 Pay bills` - Reminder in days
`/view` - See all reminders
`/delete 5` - Delete reminder #5

**Features:**
✅ Works in background
✅ Data saved automatically  
✅ Multiple users supported
✅ Simple time conversion
        """
        await update.message.reply_text(welcome_text, parse_mode='Markdown')
    
    async def remind_minutes(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Set reminder in minutes"""
        if len(context.args) < 2:
            await update.message.reply_text("❌ Usage: `/min 15 Your reminder text`", parse_mode='Markdown')
            return
        
        try:
            minutes = int(context.args[0])
            if minutes <= 0:
                await update.message.reply_text("❌ Please use positive minutes!")
                return
            
            reminder_text = " ".join(context.args[1:])
            user_id = update.message.from_user.id
            
            reminder_id = self.reminder_system.add_reminder(user_id, reminder_text, minutes)
            reminder_time = datetime.now() + timedelta(minutes=minutes)
            
            response = (
                f"✅ **Reminder Set!**\n\n"
                f"📝 **What:** {reminder_text}\n"
                f"⏰ **When:** {reminder_time.strftime('%H:%M')} (in {minutes} minutes)\n"
                f"🔢 **ID:** #{reminder_id}"
            )
            
            await update.message.reply_text(response, parse_mode='Markdown')
            
        except ValueError:
            await update.message.reply_text("❌ Please provide valid minutes!")
    
    async def remind_hours(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Set reminder in hours"""
        if len(context.args) < 2:
            await update.message.reply_text("❌ Usage: `/hour 2 Your reminder text`", parse_mode='Markdown')
            return
        
        try:
            hours = int(context.args[0])
            if hours <= 0:
                await update.message.reply_text("❌ Please use positive hours!")
                return
            
            reminder_text = " ".join(context.args[1:])
            user_id = update.message.from_user.id
            
            minutes = hours * 60
            reminder_id = self.reminder_system.add_reminder(user_id, reminder_text, minutes)
            reminder_time = datetime.now() + timedelta(hours=hours)
            
            response = (
                f"✅ **Reminder Set!**\n\n"
                f"📝 **What:** {reminder_text}\n"
                f"⏰ **When:** {reminder_time.strftime('%H:%M')} (in {hours} hours)\n"
                f"⏱️ **Minutes:** {minutes}\n"
                f"🔢 **ID:** #{reminder_id}"
            )
            
            await update.message.reply_text(response, parse_mode='Markdown')
            
        except ValueError:
            await update.message.reply_text("❌ Please provide valid hours!")
    
    async def remind_days(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Set reminder in days"""
        if len(context.args) < 2:
            await update.message.reply_text("❌ Usage: `/day 3 Your reminder text`", parse_mode='Markdown')
            return
        
        try:
            days = int(context.args[0])
            if days <= 0:
                await update.message.reply_text("❌ Please use positive days!")
                return
            
            reminder_text = " ".join(context.args[1:])
            user_id = update.message.from_user.id
            
            minutes = days * 24 * 60
            reminder_id = self.reminder_system.add_reminder(user_id, reminder_text, minutes)
            reminder_time = datetime.now() + timedelta(days=days)
            
            response = (
                f"✅ **Reminder Set!**\n\n"
                f"📝 **What:** {reminder_text}\n"
                f"⏰ **When:** {reminder_time.strftime('%Y-%m-%d %H:%M')} (in {days} days)\n"
                f"⏱️ **Minutes:** {minutes}\n"
                f"🔢 **ID:** #{reminder_id}"
            )
            
            await update.message.reply_text(response, parse_mode='Markdown')
            
        except ValueError:
            await update.message.reply_text("❌ Please provide valid days!")
    
    async def view_reminders(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """View all reminders"""
        user_id = update.message.from_user.id
        reminders = self.reminder_system.get_user_reminders(user_id)
        
        if not reminders:
            await update.message.reply_text("📭 No pending reminders!")
            return
        
        response = "⏰ **Your Reminders:**\n\n"
        
        for reminder in reminders:
            reminder_time = datetime.fromisoformat(reminder['time'])
            time_left = reminder_time - datetime.now()
            
            days = time_left.days
            hours = time_left.seconds // 3600
            minutes = (time_left.seconds % 3600) // 60
            
            time_left_str = f"{days}d {hours}h {minutes}m" if days > 0 else f"{hours}h {minutes}m"
            
            response += (
                f"🔢 **ID:** #{reminder['id']}\n"
                f"📝 **What:** {reminder['text']}\n"
                f"⏰ **When:** {reminder_time.strftime('%Y-%m-%d %H:%M')}\n"
                f"🕒 **Time left:** {time_left_str}\n"
                f"────────────────\n"
            )
        
        await update.message.reply_text(response, parse_mode='Markdown')
    
    async def delete_reminder(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Delete a reminder"""
        if not context.args:
            await update.message.reply_text("❌ Usage: `/delete 5`", parse_mode='Markdown')
            return
        
        try:
            reminder_id = int(context.args[0])
            user_id = update.message.from_user.id
            
            if self.reminder_system.delete_reminder(user_id, reminder_id):
                await update.message.reply_text(f"✅ Reminder #{reminder_id} deleted!")
            else:
                await update.message.reply_text(f"❌ Reminder #{reminder_id} not found!")
                
        except ValueError:
            await update.message.reply_text("❌ Please provide a valid reminder ID!")

# ========== MAIN APPLICATION ==========
def main():
    print("🚀 Starting Telegram Reminder Bot...")
    
    # Create application
    app = Application.builder().token(BOT_TOKEN).build()
    
    # Initialize systems
    reminder_system = ReminderSystem(app)
    handlers = CommandHandlers(reminder_system)
    
    # Register command handlers
    app.add_handler(CommandHandler("start", handlers.start))
    app.add_handler(CommandHandler("min", handlers.remind_minutes))
    app.add_handler(CommandHandler("hour", handlers.remind_hours))
    app.add_handler(CommandHandler("day", handlers.remind_days))
    app.add_handler(CommandHandler("view", handlers.view_reminders))
    app.add_handler(CommandHandler("delete", handlers.delete_reminder))
    app.add_handler(CommandHandler("help", handlers.start))
    
    print("✅ Bot is ready!")
    print("📁 Data file: reminders.json")
    print("🔄 Background checker: Active")
    print("🤖 Commands: /min, /hour, /day, /view, /delete")
    
    # Start bot
    app.run_polling()

if __name__ == '__main__':
    main()
"""
Database management with connection pooling and context managers
"""
import sqlite3
import logging
from contextlib import contextmanager
from typing import Optional
from config import DATABASE_PATH

logger = logging.getLogger(__name__)

@contextmanager
def get_db_connection():
    """Context manager for database connections"""
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row  # Return rows as dict-like objects
        yield conn
        conn.commit()
    except Exception as e:
        if conn:
            conn.rollback()
        logger.error(f"Database error: {e}")
        raise
    finally:
        if conn:
            conn.close()

def init_crm_database():
    """Initialize CRM database with all tables"""
    try:
        with get_db_connection() as conn:
            c = conn.cursor()
            
            # LEADS table
            c.execute('''CREATE TABLE IF NOT EXISTS leads
                         (id INTEGER PRIMARY KEY AUTOINCREMENT,
                          username TEXT UNIQUE,
                          user_id TEXT,
                          full_name TEXT,
                          bio TEXT,
                          followers INTEGER,
                          website TEXT,
                          
                          -- Lead scoring
                          lead_score INTEGER DEFAULT 0,
                          lead_grade TEXT,
                          engagement_score INTEGER DEFAULT 0,
                          intent_score INTEGER DEFAULT 0,
                          authority_score INTEGER DEFAULT 0,
                          timing_score INTEGER DEFAULT 0,
                          
                          -- Stage tracking
                          stage TEXT DEFAULT 'DISCOVERED',
                          stage_updated_at TEXT,
                          
                          -- Engagement tracking
                          first_seen TEXT,
                          last_engagement TEXT,
                          our_replies_count INTEGER DEFAULT 0,
                          their_engagements_count INTEGER DEFAULT 0,
                          dm_sent INTEGER DEFAULT 0,
                          dm_sent_at TEXT,
                          dm_response INTEGER DEFAULT 0,
                          dm_response_at TEXT,
                          
                          -- Opportunity tracking
                          estimated_deal_size INTEGER,
                          actual_deal_size INTEGER,
                          close_probability REAL,
                          expected_close_date TEXT,
                          
                          -- Notes
                          notes TEXT,
                          tags TEXT,
                          
                          created_at TEXT,
                          updated_at TEXT)''')
            
            # INTERACTIONS table
            c.execute('''CREATE TABLE IF NOT EXISTS interactions
                         (id INTEGER PRIMARY KEY AUTOINCREMENT,
                          lead_id INTEGER,
                          interaction_type TEXT,
                          content TEXT,
                          tweet_id TEXT,
                          our_content TEXT,
                          sentiment TEXT,
                          created_at TEXT,
                          FOREIGN KEY(lead_id) REFERENCES leads(id))''')
            
            # DM_CONVERSATIONS table
            c.execute('''CREATE TABLE IF NOT EXISTS dm_conversations
                         (id INTEGER PRIMARY KEY AUTOINCREMENT,
                          lead_id INTEGER,
                          message_from TEXT,
                          message_text TEXT,
                          ai_generated INTEGER DEFAULT 0,
                          human_reviewed INTEGER DEFAULT 0,
                          sent_at TEXT,
                          FOREIGN KEY(lead_id) REFERENCES leads(id))''')
            
            # OPPORTUNITIES table
            c.execute('''CREATE TABLE IF NOT EXISTS opportunities
                         (id INTEGER PRIMARY KEY AUTOINCREMENT,
                          lead_id INTEGER,
                          deal_name TEXT,
                          deal_size INTEGER,
                          probability REAL,
                          expected_close_date TEXT,
                          actual_close_date TEXT,
                          stage TEXT,
                          notes TEXT,
                          created_at TEXT,
                          updated_at TEXT,
                          FOREIGN KEY(lead_id) REFERENCES leads(id))''')
            
            # PIPELINE_FORECAST table
            c.execute('''CREATE TABLE IF NOT EXISTS pipeline_forecast
                         (date TEXT PRIMARY KEY,
                          total_leads INTEGER,
                          qualified_leads INTEGER,
                          opportunities INTEGER,
                          total_pipeline_value INTEGER,
                          weighted_pipeline_value INTEGER,
                          forecasted_revenue INTEGER,
                          actual_revenue INTEGER)''')
            
            # ACTIONS_QUEUE table
            c.execute('''CREATE TABLE IF NOT EXISTS actions_queue
                         (id INTEGER PRIMARY KEY AUTOINCREMENT,
                          lead_id INTEGER,
                          action_type TEXT,
                          action_description TEXT,
                          priority INTEGER DEFAULT 5,
                          due_date TEXT,
                          completed INTEGER DEFAULT 0,
                          completed_at TEXT,
                          created_at TEXT,
                          FOREIGN KEY(lead_id) REFERENCES leads(id))''')
            
            # Create indexes for performance
            c.execute('CREATE INDEX IF NOT EXISTS idx_leads_stage ON leads(stage)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_leads_username ON leads(username)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_interactions_lead_id ON interactions(lead_id)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_actions_queue_lead_id ON actions_queue(lead_id)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_actions_queue_completed ON actions_queue(completed)')
            
            logger.info("✅ CRM database initialized successfully")
            
    except Exception as e:
        logger.error(f"❌ Failed to initialize database: {e}")
        raise


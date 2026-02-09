"""
Configuration management for Celvios Lead Generation System
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Project root
PROJECT_ROOT = Path(__file__).parent

# X/Twitter API Configuration
X_API_KEY = os.getenv('X_API_KEY', '')
X_API_SECRET = os.getenv('X_API_SECRET', '')
X_ACCESS_TOKEN = os.getenv('X_ACCESS_TOKEN', '')
X_ACCESS_TOKEN_SECRET = os.getenv('X_ACCESS_TOKEN_SECRET', '')
X_BEARER_TOKEN = os.getenv('X_BEARER_TOKEN', '')

# Anthropic Claude API
ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY', '')

# Flask Configuration
FLASK_SECRET_KEY = os.getenv('FLASK_SECRET_KEY', 'dev-secret-key-change-in-production')
FLASK_HOST = os.getenv('FLASK_HOST', '127.0.0.1')
FLASK_PORT = int(os.getenv('FLASK_PORT', '5000'))

# Database
DATABASE_PATH = os.getenv('DATABASE_PATH', str(PROJECT_ROOT / 'celvios_crm.db'))

# Rate Limiting
MAX_REPLIES_PER_HOUR = int(os.getenv('MAX_REPLIES_PER_HOUR', '50'))
MAX_DMS_PER_DAY = int(os.getenv('MAX_DMS_PER_DAY', '20'))

# Company Info
COMPANY_NAME = os.getenv('COMPANY_NAME', 'SAMARITAN 1.0')
COMPANY_DESCRIPTION = os.getenv('COMPANY_DESCRIPTION', 'Agentic DeFi builders')

# Logging
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
LOG_FILE = os.getenv('LOG_FILE', str(PROJECT_ROOT / 'logs' / 'celvios.log'))

# Claude Model
CLAUDE_MODEL = os.getenv('CLAUDE_MODEL', 'claude-opus-4-5-20251101')

# VIP Accounts (First Mover Advantage)
VIP_USERS = [
    'ElonMusk',
    'VitalikButerin',
    'Naval',
    'CDixon',
    'Balajis'
]

# X Premium Tier Configuration
# Options: "none", "basic", "premium", "premium+"
X_PREMIUM_TIER = os.getenv('X_PREMIUM_TIER', 'premium+')

# Premium tier configurations
PREMIUM_CONFIGS = {
    "none": {
        "max_replies_day": 30,
        "min_interval_sec": 180,
        "visibility_multiplier": 1.0,
        "credibility_boost": 1.0,
        "max_spam_risk": 0.25,
        "reply_boost": 1.0,
    },
    "basic": {
        "max_replies_day": 40,
        "min_interval_sec": 150,
        "visibility_multiplier": 1.2,
        "credibility_boost": 1.1,
        "max_spam_risk": 0.28,
        "reply_boost": 1.2,
    },
    "premium": {
        "max_replies_day": 50,
        "min_interval_sec": 120,
        "visibility_multiplier": 2.0,
        "credibility_boost": 1.5,
        "max_spam_risk": 0.30,
        "reply_boost": 2.0,
    },
    "premium+": {
        "max_replies_day": 70,
        "min_interval_sec": 90,
        "visibility_multiplier": 3.0,
        "credibility_boost": 1.8,
        "max_spam_risk": 0.35,
        "reply_boost": 3.0,
    },
}

# Get current premium config
PREMIUM_CONFIG = PREMIUM_CONFIGS.get(X_PREMIUM_TIER, PREMIUM_CONFIGS["none"])

# Validate required credentials
def validate_config():
    """Validate that required configuration is present"""
    required = {
        'X_API_KEY': X_API_KEY,
        'X_API_SECRET': X_API_SECRET,
        'X_ACCESS_TOKEN': X_ACCESS_TOKEN,
        'X_ACCESS_TOKEN_SECRET': X_ACCESS_TOKEN_SECRET,
        'ANTHROPIC_API_KEY': ANTHROPIC_API_KEY,
    }
    
    missing = [key for key, value in required.items() if not value]
    if missing:
        raise ValueError(f"Missing required configuration: {', '.join(missing)}")
    
    return True


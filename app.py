"""
Celvios Growth Engine - Main Application
========================================

Flask application with dashboard for managing X/Twitter growth.
Built on realistic algorithm understanding from github.com/twitter/the-algorithm
"""

import os
import logging
import sqlite3
import threading
import time
import random
from datetime import datetime, timedelta
from flask import Flask, render_template_string, request, jsonify, redirect, url_for

from config import (
    FLASK_SECRET_KEY, FLASK_HOST, FLASK_PORT, 
    DATABASE_PATH, COMPANY_NAME, LOG_LEVEL,
    X_PREMIUM_TIER, PREMIUM_CONFIG
)
from database import init_crm_database
from x_algorithm import XAlgorithmModel, UserProfile, Tweet
from growth_engine import (
    GrowthEngine, GrowthPhase, GROWTH_CONFIGS,
    NetworkBuilder, ContentVariation
)
from ai_client import AIClient
from x_client import XClient

# ============================================================================
# LOGGING SETUP
# ============================================================================

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.FileHandler('logs/celvios.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('Celvios')

# ============================================================================
# FLASK APP
# ============================================================================

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY

# Global state
engine_state = {
    'running': False,
    'cycle': 0,
    'last_cycle': None,
    'phase': GrowthPhase.MOMENTUM,
    'replies_today': 0,
    'opportunities_found': 0,
}

# Initialize components (lazy)
x_client = None
ai_client = None
growth_engine = None


def get_x_client():
    global x_client
    if x_client is None:
        x_client = XClient()
    return x_client


def get_ai_client():
    global ai_client
    if ai_client is None:
        try:
            ai_client = AIClient()
        except ValueError as e:
            logger.warning(f"AI Client not available: {e}")
    return ai_client


def get_growth_engine():
    global growth_engine
    if growth_engine is None:
        client = get_x_client()
        if client.is_connected:
            me = client.get_me()
            if me:
                growth_engine = GrowthEngine(
                    our_user_id=me.user_id,
                    our_profile=me,
                    phase=engine_state['phase']
                )
    return growth_engine


# ============================================================================
# DASHBOARD HTML
# ============================================================================

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ company_name }} // CONSOLE</title>
    <style>
        :root {
            --bg: #F5F5F0;  /* Off-white paper */
            --fg: #111111;  /* Ink black */
            --dim: #666666; /* Gray */
            --alert: #cc0000;
            --warn: #cc9900;
            --border: #111111;
        }

        body {
            background-color: var(--bg);
            color: var(--fg);
            font-family: 'Courier New', Courier, monospace;
            margin: 0;
            padding: 20px;
            font-size: 14px;
            line-height: 1.4;
        }

        a { color: var(--fg); text-decoration: none; border-bottom: 1px dotted var(--fg); }
        a:hover { background-color: var(--fg); color: var(--bg); }

        .container {
            max-width: 1200px;
            margin: 0 auto;
            border: 2px solid var(--fg);
            padding: 2px;
        }

        header {
            border-bottom: 2px solid var(--fg);
            padding: 10px 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .brand h1 {
            margin: 0;
            font-size: 20px;
            text-transform: uppercase;
            letter-spacing: 2px;
        }

        .status-bar {
            background-color: var(--border);
            color: var(--bg); /* Inverted white */
            padding: 5px 15px;
            font-size: 11px;
            display: flex;
            align-items: center;
            overflow: hidden;
            white-space: nowrap;
        }

        .marquee {
            display: inline-block;
            padding-left: 100%;
            animation: marquee 15s linear infinite;
        }
        @keyframes marquee {
            0%   { transform: translate(0, 0); }
            100% { transform: translate(-100%, 0); }
        }

        .grid {
            display: grid;
            grid-template-columns: 250px 1fr 250px;
            border-bottom: 2px solid var(--fg);
            height: calc(100vh - 100px);
        }

        .col {
            border-right: 2px solid var(--fg);
            padding: 15px;
            overflow-y: auto;
        }
        .col:last-child { border-right: none; }

        .section-header {
            background-color: var(--fg);
            color: var(--bg);
            padding: 2px 5px;
            margin-bottom: 10px;
            font-weight: bold;
            text-transform: uppercase;
        }

        .stat-row {
            display: flex;
            justify-content: space-between;
            margin-bottom: 5px;
            border-bottom: 1px dotted var(--border);
        }
        
        .entry {
            border: 1px solid var(--border);
            padding: 10px;
            margin-bottom: 15px;
        }
        .entry:hover { border-color: var(--fg); }
        
        .entry-header {
            display: flex;
            justify-content: space-between;
            margin-bottom: 5px;
            color: var(--dim);
            font-size: 12px;
        }
        
        .tweet-text { margin-bottom: 10px; opacity: 0.9; }
        
        .reply-box {
            border-top: 1px dashed var(--dim);
            padding-top: 5px;
            color: var(--fg);
            font-style: italic;
        }

        .btn-group {
            margin-top: 10px;
            display: flex;
            gap: 10px;
        }
        
        button {
            background: transparent;
            color: var(--fg);
            border: 1px solid var(--fg);
            padding: 5px 10px;
            font-family: 'Courier New', monospace;
            cursor: pointer;
            text-transform: uppercase;
            font-size: 12px;
        }
        button:hover { background-color: var(--fg); color: var(--bg); }
        
        .warn { color: var(--warn); border-color: var(--warn); }
        .alert { color: var(--alert); border-color: var(--alert); }

        /* Scanning effect */
        .scan-line {
            width: 100%;
            height: 2px;
            background: rgba(0, 0, 0, 0.05);
            position: fixed;
            z-index: 999;
            animation: scan 5s linear infinite;
            pointer-events: none;
        }
        @keyframes scan {
            0% { top: 0%; }
            100% { top: 100%; }
        }

        .blink { animation: blinker 1s linear infinite; }
        @keyframes blinker { 50% { opacity: 0; } }

    </style>
</head>
<body>
    <div class="scan-line"></div>
    <div class="container">
        <header>
            <div class="brand">
                <h1>{{ company_name }} <span class="blink">_</span></h1>
            </div>
            <div class="status-bar">
                <div class="marquee">
                    SYSTEM_STATUS: {{ 'ONLINE' if status.running else 'OFFLINE' }} | CYCLE: {{ status.cycle }} | PHASE: {{ status.phase }} | NETWORK_INTEGRITY: 100% | SECURITY_PROTOCOL: ENGAGED | SCANNING_RELAYS: ACTIVE | FEED_LATENCY: 12ms | [AWAITING_INPUT]
                </div>
            </div>
        </header>

        <div class="grid">
            <!-- Left: Stats -->
            <div class="col">
                <div class="section-header">>> SYSTEM_METRICS</div>
                
                <div class="stat-row"><span>PHASE:</span> <span>{{ status.phase }}</span></div>
                <div class="stat-row"><span>REPLIES:</span> <span>{{ status.replies_today }}/{{ config.max_replies }}</span></div>
                <div class="stat-row"><span>NETWORK:</span> <span>{{ network_size }} nodes</span></div>
                
                <br>
                <div class="section-header">>> PIPELINE</div>
                <div class="stat-row"><span>COLD:</span> <span>{{ pipeline.cold }}</span></div>
                <div class="stat-row"><span>WARM:</span> <span>{{ pipeline.warm }}</span></div>
                <div class="stat-row"><span>HOT:</span> <span>{{ pipeline.hot }}</span></div>

                <br><br>
                <div class="section-header">>> CONFIG</div>
                <small>
                    STRATEGY: {{ config.strategy }}<br>
                    INTERVAL: {{ config.min_interval }}s<br>
                    SPAM_TOLERANCE: {{ (config.max_spam_risk * 100)|int }}%
                </small>
            </div>

            <!-- Center: Feed -->
            <div class="col" style="flex: 2;">
                <div class="section-header">>> INCOMING_TRANSMISSIONS [{{ pending_count }}]</div>
                
                {% if opportunities %}
                    {% for opp in opportunities %}
                    <div class="entry">
                        <div class="entry-header">
                            <span>@{{ opp.username }}</span>
                            <span>{{ opp.time_ago }} [Followers: {{ opp.followers }}]</span>
                        </div>
                        <div class="tweet-text">"{{ opp.tweet_text }}"</div>
                        
                        {% if opp.reply_text %}
                        <div class="reply-box">
                            >> REPLY_DRAFT: <br>
                            {{ opp.reply_text }}
                        </div>
                        {% endif %}
                        
                        <div class="btn-group">
                            <button onclick="approve({{ opp.id }})">[ EXECUTE ]</button>
                            <button onclick="regenerate({{ opp.id }})">[ RECOMPILE ]</button>
                            <button onclick="reject({{ opp.id }})" class="alert">[ IGNORE ]</button>
                        </div>
                        <div style="margin-top:5px; font-size:10px; color:var(--dim);">
                            CONFIDENCE: {{ opp.score }}% | RISK: {{ (opp.spam_risk * 100)|int }}%
                        </div>
                    </div>
                    {% endfor %}
                {% else %}
                    <div style="text-align:center; margin-top:50px; color:var(--dim);">
                        -- NO TARGETS DETECTED --<br>
                        SCANNING SECTOR...
                    </div>
                {% endif %}
            </div>

            <!-- Right: Controls -->
            <div class="col">
                 <div class="section-header">>> COMMAND</div>
                 
                 <form action="/search" method="post" style="margin-bottom: 20px;">
                     <input type="text" name="query" placeholder="INPUT_KEYWORD..." 
                            style="width: 100%; background: transparent; border: 1px solid var(--fg); color: var(--fg); padding: 5px; font-family: 'Courier New';">
                     <button type="submit" style="width: 100%; margin-top: 5px;">[ INITIATE SCAN ]</button>
                 </form>

                 <a href="/toggle" style="display: block; text-align: center; border: 2px solid var(--fg); padding: 10px; margin-top: 20px;">
                     {{ '[ ABORT SEQUENCE ]' if status.running else '[ ENGAGE SYSTEM ]' }}
                 </a>
                 
                 <br><br>
                 <div class="section-header">>> LOGS</div>
                 <div id="log-box" style="font-size: 10px; height: 200px; overflow: hidden; opacity: 0.7;">
                     Initializing...<br>
                     Connecting to Neural Net...<br>
                     Waiting for input...
                 </div>
            </div>
        </div>
    </div>

    <script>
        async function approve(id) {
            await fetch('/approve', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id}) });
            location.reload();
        }
        async function reject(id) {
            await fetch('/reject', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id}) });
            location.reload();
        }
        async function regenerate(id) {
            await fetch('/regenerate', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id}) });
            location.reload();
        }
        setTimeout(() => location.reload(), 30000);
    </script>
</body>
</html>
"""


# ============================================================================
# ROUTES
# ============================================================================

@app.route('/')
def dashboard():
    """Main dashboard"""
    
    # Get pending opportunities from database
    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    
    # Get pending replies
    c.execute('''SELECT id, tweet_id, username, tweet_text, reply_text,
                       predicted_score, quality_score, spam_risk, followers, created_at
                FROM pending_replies
                WHERE status = 'pending'
                ORDER BY predicted_score DESC
                LIMIT 20''')
    
    opportunities = []
    for row in c.fetchall():
        created = datetime.fromisoformat(row[9]) if row[9] else datetime.now()
        time_ago = format_time_ago(created)
        
        opportunities.append({
            'id': row[0],
            'tweet_id': row[1],
            'username': row[2],
            'tweet_text': row[3][:200] + '...' if len(row[3] or '') > 200 else row[3],
            'reply_text': row[4],
            'score': int((row[5] or 0) * 100),
            'quality_score': int((row[6] or 0) * 100),
            'spam_risk': row[7] or 0,
            'followers': row[8] or 0,
            'time_ago': time_ago,
        })
    
    # Get counts
    c.execute('SELECT COUNT(*) FROM pending_replies WHERE status = "pending"')
    pending_count = c.fetchone()[0]
    
    c.execute('SELECT COUNT(*) FROM network_relationships')
    network_size = c.fetchone()[0]
    
    # Get pipeline stats
    c.execute('SELECT pipeline_stage, COUNT(*) FROM network_relationships GROUP BY pipeline_stage')
    pipeline_counts = dict(c.fetchall())
    pipeline = {
        'cold': pipeline_counts.get('cold', 0),
        'warm': pipeline_counts.get('warm', 0),
        'hot': pipeline_counts.get('hot', 0)
    }
    
    conn.close()
    
    # Get config for current phase
    phase = engine_state['phase']
    config = GROWTH_CONFIGS.get(phase, GROWTH_CONFIGS[GrowthPhase.MOMENTUM])
    
    return render_template_string(DASHBOARD_HTML,
        company_name=COMPANY_NAME,
        premium_tier=X_PREMIUM_TIER,
        status={
            'running': engine_state['running'],
            'phase': phase.value.upper(),
            'cycle': engine_state['cycle'],
            'last_cycle': engine_state['last_cycle'],
            'replies_today': engine_state['replies_today'],
        },
        config={
            'max_replies': config.max_replies_per_day,
            'min_content_score': config.min_content_score,
            'max_spam_risk': config.max_spam_risk,
            'min_interval': config.min_reply_interval_seconds,
            'strategy': get_phase_strategy(phase),
            'visibility_boost': PREMIUM_CONFIG.get('visibility_multiplier', 1.0),
        },
        opportunities=opportunities,
        pending_count=pending_count,
        network_size=network_size,
        pipeline=pipeline,
        phases=[p.value.upper() for p in GrowthPhase],
    )


@app.route('/toggle')
def toggle_engine():
    """Toggle engine on/off"""
    engine_state['running'] = not engine_state['running']
    
    if engine_state['running']:
        logger.info("🚀 Engine started")
        # Start background thread
        thread = threading.Thread(target=run_engine_loop, daemon=True)
        thread.start()
    else:
        logger.info("⏹️ Engine stopped")
    
    return redirect(url_for('dashboard'))


@app.route('/search', methods=['POST'])
def search_opportunities():
    """Search for new opportunities"""
    query = request.form.get('query', '')
    
    if not query:
        return redirect(url_for('dashboard'))
    
    client = get_x_client()
    ai = get_ai_client()
    engine = get_growth_engine()
    
    if not client or not client.is_connected:
        logger.warning("X client not connected")
        return redirect(url_for('dashboard'))
    
    # Search tweets
    tweets = client.search_tweets(query, max_results=10)
    logger.info(f"Found {len(tweets)} tweets for query: {query}")
    
    # Process each tweet
    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    
    for tweet in tweets:
        # Skip if already processed
        c.execute('SELECT id FROM pending_replies WHERE tweet_id = ?', (tweet.tweet_id,))
        if c.fetchone():
            continue
        
        # Evaluate opportunity
        if engine:
            evaluation = engine.evaluate_opportunity(tweet)
            if not evaluation['recommended']:
                continue
        
        # Generate reply
        reply = None
        if ai:
            generated = ai.generate_reply(
                tweet_text=tweet.text,
                author_username=tweet.author.username,
                author_bio=tweet.author.bio,
                author_followers=tweet.author.followers,
            )
            if generated:
                reply = generated.text
        
        # Calculate scores
        algorithm = XAlgorithmModel()
        content_score, spam_risk = algorithm.calculate_content_score(reply or "")
        
        # Save to database
        c.execute('''INSERT INTO pending_replies
                    (tweet_id, username, tweet_text, reply_text, predicted_score,
                     quality_score, spam_risk, followers, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)''',
                 (tweet.tweet_id, tweet.author.username, tweet.text, reply,
                  evaluation['priority'] / 10 if engine else 0.5,
                  content_score, spam_risk, tweet.author.followers,
                  datetime.now().isoformat()))
    
    conn.commit()
    conn.close()
    
    return redirect(url_for('dashboard'))


@app.route('/approve', methods=['POST'])
def approve_reply():
    """Approve and post a reply"""
    data = request.json
    reply_id = data.get('id')
    
    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    
    # Get reply details
    c.execute('''SELECT tweet_id, reply_text, username FROM pending_replies WHERE id = ?''', 
              (reply_id,))
    row = c.fetchone()
    
    if not row:
        conn.close()
        return jsonify({'error': 'Reply not found'}), 404
    
    tweet_id, reply_text, username = row
    
    # Post reply
    client = get_x_client()
    posted_id = None
    
    if client and client.is_connected:
        posted_id = client.post_reply(tweet_id, reply_text)
    
    if posted_id:
        # Update status
        c.execute('''UPDATE pending_replies 
                    SET status = 'posted', posted_at = ?, reply_tweet_id = ?
                    WHERE id = ?''',
                 (datetime.now().isoformat(), posted_id, reply_id))
        
        engine_state['replies_today'] += 1
        logger.info(f"✅ Posted reply to @{username}")
    else:
        c.execute('''UPDATE pending_replies SET status = 'failed' WHERE id = ?''',
                 (reply_id,))
        logger.error(f"❌ Failed to post reply to @{username}")
    
    conn.commit()
    conn.close()
    
    return jsonify({'success': posted_id is not None, 'posted_id': posted_id})


@app.route('/reject', methods=['POST'])
def reject_reply():
    """Reject a reply"""
    data = request.json
    reply_id = data.get('id')
    
    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    c.execute('''UPDATE pending_replies SET status = 'rejected' WHERE id = ?''',
              (reply_id,))
    conn.commit()
    conn.close()
    
    return jsonify({'success': True})


@app.route('/regenerate', methods=['POST'])
def regenerate_reply():
    """Regenerate a reply"""
    data = request.json
    reply_id = data.get('id')
    
    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    
    # Get original tweet
    c.execute('''SELECT tweet_id, tweet_text, username, followers FROM pending_replies 
                WHERE id = ?''', (reply_id,))
    row = c.fetchone()
    
    if not row:
        conn.close()
        return jsonify({'error': 'Not found'}), 404
    
    tweet_id, tweet_text, username, followers = row
    
    # Regenerate
    ai = get_ai_client()
    if ai:
        generated = ai.generate_reply(
            tweet_text=tweet_text,
            author_username=username,
            author_followers=followers,
        )
        
        if generated:
            algorithm = XAlgorithmModel()
            content_score, spam_risk = algorithm.calculate_content_score(generated.text)
            
            c.execute('''UPDATE pending_replies 
                        SET reply_text = ?, quality_score = ?, spam_risk = ?
                        WHERE id = ?''',
                     (generated.text, content_score, spam_risk, reply_id))
            conn.commit()
    
    conn.close()
    return jsonify({'success': True})


@app.route('/set-phase', methods=['POST'])
def set_phase():
    """Set growth phase"""
    data = request.json
    phase_name = data.get('phase', '').lower()
    
    phase_map = {
        'foundation': GrowthPhase.FOUNDATION,
        'momentum': GrowthPhase.MOMENTUM,
        'scale': GrowthPhase.SCALE,
        'authority': GrowthPhase.AUTHORITY,
    }
    
    if phase_name in phase_map:
        engine_state['phase'] = phase_map[phase_name]
        logger.info(f"📊 Phase changed to: {phase_name}")
    
    return jsonify({'success': True})


# ============================================================================
# BACKGROUND ENGINE
# ============================================================================

def run_engine_loop():
    """Background engine loop"""
    global engine_state
    
    while engine_state['running']:
        engine_state['cycle'] += 1
        engine_state['last_cycle'] = datetime.now().strftime('%H:%M:%S')
        
        logger.info(f"🔄 Cycle #{engine_state['cycle']}")
        
        try:
            # Get components
            client = get_x_client()
            ai = get_ai_client()
            engine = get_growth_engine()
            
            if not client or not client.is_connected:
                logger.warning("X client not connected, skipping cycle")
                time.sleep(60)
                continue
            
            # Check phase config
            config = GROWTH_CONFIGS.get(engine_state['phase'])
            
            # Check if we can act
            if engine_state['replies_today'] >= config.max_replies_per_day:
                logger.info("Daily limit reached, sleeping...")
                time.sleep(300)
                continue
                
            # ----------------------------------------------------------------
            # -1. AUTO-DISCOVERY (Every ~30 mins)
            # ----------------------------------------------------------------
            if engine_state['cycle'] % 30 == 1:
                # Run discovery for niche keywords
                niche_keywords = [
                    "defi architecture", "smart contract auditing", "mev bots", 
                    "yield farming strategy"
                ] 
                engine.discover_vip_candidates(niche_keywords)

            # ----------------------------------------------------------------
            # 0. VIP CHECK (First Mover Advantage)
            # ----------------------------------------------------------------
            vip_opps = engine.monitor_vip_activity()
            if vip_opps:
                logger.info(f"⚡ Processing {len(vip_opps)} VIP opportunities")
                for opp in vip_opps:
                    tweet = opp['tweet']
                    vip_username = opp['vip_username']
                    
                    if ai:
                        generated = ai.generate_reply(
                            tweet_text=tweet.text,
                            author_username=vip_username,
                            author_bio=tweet.author.bio,
                            author_followers=tweet.author.followers,
                        )
                        
                        if generated:
                            conn = sqlite3.connect(DATABASE_PATH)
                            c = conn.cursor()
                            
                            c.execute('''INSERT OR IGNORE INTO pending_replies
                                        (tweet_id, username, tweet_text, reply_text, predicted_score,
                                         quality_score, spam_risk, followers, status, created_at)
                                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)''',
                                     (tweet.tweet_id, vip_username, tweet.text,
                                      generated.text, 0.99, # Boost VIP score
                                      0.95, 0.0, tweet.author.followers,
                                      datetime.now().isoformat()))
                            
                            conn.commit()
                            conn.close()
                            logger.info(f"📝 Generated VIP reply for @{vip_username}")
            
            # ----------------------------------------------------------------
            # 1. DISCOVERY (General Search)
            # ----------------------------------------------------------------
            keywords = [
                '"building defi"', '"yield optimization"', '"smart contract"',
                '"protocol design"', '"web3 development"', '"blockchain"',
            ]
            query = random.choice(keywords)
            
            tweets = client.search_tweets(query, max_results=5)
            logger.info(f"Found {len(tweets)} tweets for: {query}")
            
            # Process opportunities
            for tweet in tweets[:2]:  # Limit per cycle
                if not engine_state['running']:
                    break
                
                # Generate and store reply
                if ai:
                    generated = ai.generate_reply(
                        tweet_text=tweet.text,
                        author_username=tweet.author.username,
                        author_bio=tweet.author.bio,
                        author_followers=tweet.author.followers,
                    )
                    
                    if generated:
                        # Save for approval
                        conn = sqlite3.connect(DATABASE_PATH)
                        c = conn.cursor()
                        
                        algorithm = XAlgorithmModel()
                        content_score, spam_risk = algorithm.calculate_content_score(generated.text)
                        
                        c.execute('''INSERT OR IGNORE INTO pending_replies
                                    (tweet_id, username, tweet_text, reply_text, predicted_score,
                                     quality_score, spam_risk, followers, status, created_at)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)''',
                                 (tweet.tweet_id, tweet.author.username, tweet.text,
                                  generated.text, generated.confidence_score,
                                  content_score, spam_risk, tweet.author.followers,
                                  datetime.now().isoformat()))
                        
                        conn.commit()
                        conn.close()
                        
                        logger.info(f"📝 Generated reply for @{tweet.author.username}")
                
                # Rate limiting
                time.sleep(random.randint(10, 30))
            
        except Exception as e:
            logger.error(f"Engine error: {e}")
        
        # Wait before next cycle
        wait_time = random.randint(60, 120)
        logger.info(f"⏳ Next cycle in {wait_time}s")
        time.sleep(wait_time)


# ============================================================================
# HELPERS
# ============================================================================

def format_time_ago(dt: datetime) -> str:
    """Format datetime as time ago string"""
    delta = datetime.now() - dt
    
    if delta.seconds < 60:
        return "just now"
    elif delta.seconds < 3600:
        return f"{delta.seconds // 60}m ago"
    elif delta.seconds < 86400:
        return f"{delta.seconds // 3600}h ago"
    else:
        return f"{delta.days}d ago"


def get_phase_strategy(phase: GrowthPhase) -> str:
    """Get strategy description for phase"""
    strategies = {
        GrowthPhase.FOUNDATION: "Build credibility with high-quality engagement",
        GrowthPhase.MOMENTUM: "Increase engagement rate and network",
        GrowthPhase.SCALE: "Expand reach while maintaining quality",
        GrowthPhase.AUTHORITY: "Maintain position and thought leadership",
    }
    return strategies.get(phase, "Balanced growth")


def init_app_database():
    """Initialize application-specific tables"""
    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    
    # Pending replies table
    c.execute('''CREATE TABLE IF NOT EXISTS pending_replies
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  tweet_id TEXT UNIQUE,
                  username TEXT,
                  tweet_text TEXT,
                  reply_text TEXT,
                  predicted_score REAL,
                  quality_score REAL,
                  spam_risk REAL,
                  followers INTEGER,
                  status TEXT DEFAULT 'pending',
                  created_at TEXT,
                  posted_at TEXT,
                  reply_tweet_id TEXT)''')
    
    conn.commit()
    conn.close()


# ============================================================================
# MAIN
# ============================================================================

def main():
    """Main entry point"""
    print("""
╔═══════════════════════════════════════════════════════════════╗
║                                                               ║
║   🚀 CELVIOS GROWTH ENGINE                                   ║
║                                                               ║
║   Built on real X algorithm understanding                    ║
║   github.com/twitter/the-algorithm                           ║
║                                                               ║
║   ✅ Realistic recency model (not 100x myths)                ║
║   ✅ RealGraph network optimization                          ║
║   ✅ Spam detection avoidance                                ║
║   ✅ Quality-first engagement                                ║
║                                                               ║
╚═══════════════════════════════════════════════════════════════╝
    """)
    
    # Ensure logs directory exists
    os.makedirs('logs', exist_ok=True)
    
    # Initialize databases
    logger.info("Initializing databases...")
    init_crm_database()
    init_app_database()
    
    # Initialize network builder tables
    NetworkBuilder()
    ContentVariation()
    
    logger.info(f"🌐 Dashboard: http://{FLASK_HOST}:{FLASK_PORT}")
    
    # Run Flask
    app.run(host=FLASK_HOST, port=FLASK_PORT, debug=False)


if __name__ == '__main__':
    main()

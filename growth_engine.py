"""
Growth Engine - Sustainable X/Twitter Growth System
====================================================

This module implements sustainable growth tactics based on how X's
algorithm actually works. Focus on:

1. Quality engagement over quantity
2. Network building (RealGraph optimization)
3. Reputation building (TweepCred optimization)
4. Spam avoidance (Trust & Safety compliance)

Key principle: The algorithm rewards GENUINE engagement.
Shortcuts get detected and penalized.
"""

import sqlite3
import logging
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from x_algorithm import (
    XAlgorithmModel, GrowthOptimizer, AlgorithmPrediction,
    RealGraphScore, UserProfile, Tweet
)
from config import (
    DATABASE_PATH, MAX_REPLIES_PER_HOUR, MAX_DMS_PER_DAY,
    COMPANY_NAME, COMPANY_DESCRIPTION, X_PREMIUM_TIER, PREMIUM_CONFIG
)

logger = logging.getLogger(__name__)

# ============================================================================
# GROWTH STRATEGY CONFIGURATION
# ============================================================================

class GrowthPhase(Enum):
    """Account growth phases with different strategies"""
    FOUNDATION = "foundation"      # 0-1000 followers: Build credibility
    MOMENTUM = "momentum"          # 1000-5000: Increase engagement
    SCALE = "scale"                # 5000-25000: Expand reach
    AUTHORITY = "authority"        # 25000+: Maintain and monetize


@dataclass
class GrowthConfig:
    """Configuration for growth strategy"""
    phase: GrowthPhase
    
    # Daily limits (conservative to avoid spam detection)
    max_replies_per_day: int = 30
    max_new_follows_per_day: int = 20
    max_dms_per_day: int = 5
    
    # Quality thresholds
    min_content_score: float = 0.7
    max_spam_risk: float = 0.25
    min_opportunity_score: float = 0.4
    
    # Timing
    min_reply_interval_seconds: int = 180    # 3 minutes minimum between replies
    optimal_hours: List[int] = None          # Best hours to engage (UTC)
    
    # Network building
    prioritize_existing_network: bool = True
    dm_after_engagements: int = 5            # DM after 5 positive interactions
    
    def __post_init__(self):
        if self.optimal_hours is None:
            # Default: 9am-9pm in common timezones
            self.optimal_hours = [13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 0, 1]
        
        # Adjust limits by phase
        phase_multipliers = {
            GrowthPhase.FOUNDATION: 0.5,   # Start slow
            GrowthPhase.MOMENTUM: 1.0,
            GrowthPhase.SCALE: 1.5,
            GrowthPhase.AUTHORITY: 1.0,    # Quality over quantity at scale
        }
        
        mult = phase_multipliers.get(self.phase, 1.0)
        self.max_replies_per_day = int(self.max_replies_per_day * mult)


# Phase-specific configurations (adjusted for Premium tier)
# Premium+ gets ~2x the limits of standard accounts

def _get_premium_multiplier() -> float:
    """Get multiplier based on Premium tier"""
    multipliers = {"none": 1.0, "basic": 1.2, "premium": 1.6, "premium+": 2.0}
    return multipliers.get(X_PREMIUM_TIER, 1.0)

def _get_premium_interval_reduction() -> float:
    """Get interval reduction based on Premium tier"""
    reductions = {"none": 1.0, "basic": 0.85, "premium": 0.7, "premium+": 0.5}
    return reductions.get(X_PREMIUM_TIER, 1.0)

_pm = _get_premium_multiplier()
_ir = _get_premium_interval_reduction()

GROWTH_CONFIGS = {
    GrowthPhase.FOUNDATION: GrowthConfig(
        phase=GrowthPhase.FOUNDATION,
        max_replies_per_day=int(20 * _pm),           # 20 -> 40 with Premium+
        max_new_follows_per_day=int(15 * _pm),       # 15 -> 30
        max_dms_per_day=int(5 * _pm),                # 5 -> 10
        min_content_score=0.75,                       # Slightly relaxed with Premium
        max_spam_risk=PREMIUM_CONFIG['max_spam_risk'],
        min_opportunity_score=0.45,
        min_reply_interval_seconds=int(240 * _ir),   # 240 -> 120 with Premium+
    ),
    GrowthPhase.MOMENTUM: GrowthConfig(
        phase=GrowthPhase.MOMENTUM,
        max_replies_per_day=int(40 * _pm),           # 40 -> 80 with Premium+
        max_new_follows_per_day=int(25 * _pm),       # 25 -> 50
        max_dms_per_day=int(8 * _pm),                # 8 -> 16
        min_content_score=0.7,
        max_spam_risk=PREMIUM_CONFIG['max_spam_risk'],
        min_opportunity_score=0.4,
        min_reply_interval_seconds=int(150 * _ir),   # 150 -> 75 with Premium+
    ),
    GrowthPhase.SCALE: GrowthConfig(
        phase=GrowthPhase.SCALE,
        max_replies_per_day=int(60 * _pm),           # 60 -> 120 with Premium+
        max_new_follows_per_day=int(40 * _pm),       # 40 -> 80
        max_dms_per_day=int(15 * _pm),               # 15 -> 30
        min_content_score=0.65,
        max_spam_risk=PREMIUM_CONFIG['max_spam_risk'],
        min_opportunity_score=0.35,
        min_reply_interval_seconds=int(120 * _ir),   # 120 -> 60 with Premium+
    ),
    GrowthPhase.AUTHORITY: GrowthConfig(
        phase=GrowthPhase.AUTHORITY,
        max_replies_per_day=int(40 * _pm),           # 40 -> 80 with Premium+
        max_new_follows_per_day=int(20 * _pm),       # 20 -> 40
        max_dms_per_day=int(10 * _pm),               # 10 -> 20
        min_content_score=0.75,
        max_spam_risk=PREMIUM_CONFIG['max_spam_risk'] * 0.8,  # Still careful at scale
        min_opportunity_score=0.45,
        min_reply_interval_seconds=int(180 * _ir),   # 180 -> 90 with Premium+
    ),
}

logger.info(f"📊 Premium Tier: {X_PREMIUM_TIER.upper()} (multiplier: {_pm}x)")


# ============================================================================
# TARGET SELECTION
# ============================================================================

@dataclass
class TargetCriteria:
    """Criteria for selecting engagement targets"""
    
    # Follower range (target accounts in your growth zone)
    min_followers: int = 500
    max_followers: int = 100000
    
    # Engagement requirements
    min_tweet_likes: int = 5             # Tweet must have some traction
    max_tweet_age_hours: int = 6         # Fresh content only
    
    # Topic relevance
    keywords: List[str] = None
    exclude_keywords: List[str] = None
    
    # Account quality
    min_account_age_days: int = 90
    min_follower_ratio: float = 0.3      # followers/following
    
    def __post_init__(self):
        if self.keywords is None:
            self.keywords = []
        if self.exclude_keywords is None:
            self.exclude_keywords = ['giveaway', 'airdrop', 'scam', 'porn', 'nsfw']


class TargetSelector:
    """Selects optimal engagement targets"""
    
    def __init__(self, algorithm: XAlgorithmModel, config: GrowthConfig):
        self.algorithm = algorithm
        self.config = config
        self.criteria = self._get_phase_criteria()
    
    def _get_phase_criteria(self) -> TargetCriteria:
        """Get target criteria based on growth phase"""
        phase_criteria = {
            GrowthPhase.FOUNDATION: TargetCriteria(
                min_followers=1000,
                max_followers=50000,
                min_tweet_likes=10,
                max_tweet_age_hours=4,
            ),
            GrowthPhase.MOMENTUM: TargetCriteria(
                min_followers=500,
                max_followers=100000,
                min_tweet_likes=5,
                max_tweet_age_hours=6,
            ),
            GrowthPhase.SCALE: TargetCriteria(
                min_followers=100,
                max_followers=500000,
                min_tweet_likes=3,
                max_tweet_age_hours=8,
            ),
            GrowthPhase.AUTHORITY: TargetCriteria(
                min_followers=5000,
                max_followers=1000000,
                min_tweet_likes=20,
                max_tweet_age_hours=4,
            ),
        }
        return phase_criteria.get(self.config.phase, TargetCriteria())
    
    def evaluate_target(self, tweet: Tweet, 
                        relationship: Optional[RealGraphScore] = None) -> Dict:
        """
        Evaluate if a tweet is a good engagement target
        Returns evaluation with score and reasons
        """
        score = 0.0
        reasons = []
        disqualified = False
        
        # Check basic criteria
        if tweet.author.followers < self.criteria.min_followers:
            reasons.append(f"Too few followers ({tweet.author.followers})")
            disqualified = True
        elif tweet.author.followers > self.criteria.max_followers:
            reasons.append(f"Too many followers ({tweet.author.followers})")
            disqualified = True
        else:
            score += 0.2
        
        # Check tweet engagement
        if tweet.likes < self.criteria.min_tweet_likes:
            reasons.append(f"Low engagement ({tweet.likes} likes)")
            score -= 0.1
        else:
            score += 0.2
            reasons.append(f"Good engagement ({tweet.likes} likes)")
        
        # Check recency
        hours_old = (datetime.now() - tweet.created_at).total_seconds() / 3600
        if hours_old > self.criteria.max_tweet_age_hours:
            reasons.append(f"Tweet too old ({hours_old:.1f}h)")
            disqualified = True
        else:
            recency_bonus = 0.2 * (1 - hours_old / self.criteria.max_tweet_age_hours)
            score += recency_bonus
            reasons.append(f"Fresh content ({hours_old:.1f}h old)")
        
        # Check for excluded keywords
        text_lower = tweet.text.lower()
        for keyword in self.criteria.exclude_keywords:
            if keyword in text_lower:
                reasons.append(f"Contains excluded keyword: {keyword}")
                disqualified = True
                break
        
        # Relationship bonus
        if relationship is not None:
            rel_strength = relationship.relationship_strength
            if rel_strength > 0.3:
                score += 0.3
                reasons.append(f"Existing relationship (strength: {rel_strength:.2f})")
        
        # Author reputation
        author_rep = self.algorithm.calculate_author_reputation(tweet.author)
        score += author_rep * 0.2
        
        # Engagement velocity
        if tweet.engagement_velocity > 10:
            score += 0.15
            reasons.append(f"High velocity ({tweet.engagement_velocity:.1f}/h)")
        
        return {
            'tweet': tweet,
            'score': score,
            'reasons': reasons,
            'disqualified': disqualified,
            'recommended': not disqualified and score >= self.config.min_opportunity_score,
        }
    
    def rank_targets(self, tweets: List[Tweet],
                     relationships: Dict[str, RealGraphScore]) -> List[Dict]:
        """Rank and filter potential targets"""
        evaluations = []
        
        for tweet in tweets:
            relationship = relationships.get(tweet.author.user_id)
            evaluation = self.evaluate_target(tweet, relationship)
            
            if not evaluation['disqualified']:
                evaluations.append(evaluation)
        
        # Sort by score
        evaluations.sort(key=lambda x: x['score'], reverse=True)
        
        return evaluations


# ============================================================================
# ENGAGEMENT STRATEGY
# ============================================================================

class EngagementType(Enum):
    """Types of engagement actions"""
    REPLY = "reply"
    LIKE = "like"
    RETWEET = "retweet"
    QUOTE = "quote"
    FOLLOW = "follow"
    DM = "dm"


@dataclass
class EngagementAction:
    """Represents a planned engagement action"""
    action_type: EngagementType
    target_tweet: Optional[Tweet]
    target_user: UserProfile
    content: Optional[str] = None
    priority: int = 5                    # 1-10, higher = more important
    scheduled_at: Optional[datetime] = None
    
    # Algorithm predictions
    predicted_score: float = 0.0
    spam_risk: float = 0.0
    
    # Tracking
    executed: bool = False
    executed_at: Optional[datetime] = None
    result_tweet_id: Optional[str] = None


class EngagementStrategy:
    """
    Manages engagement strategy for sustainable growth
    """
    
    def __init__(self, algorithm: XAlgorithmModel, config: GrowthConfig):
        self.algorithm = algorithm
        self.config = config
        self.optimizer = GrowthOptimizer(algorithm)
        
        # Daily tracking
        self.actions_today: List[EngagementAction] = []
        self.last_action_time: Optional[datetime] = None
    
    def can_act(self) -> Tuple[bool, str]:
        """Check if we can take another action"""
        now = datetime.now()
        
        # Check time since last action
        if self.last_action_time:
            seconds_since = (now - self.last_action_time).total_seconds()
            if seconds_since < self.config.min_reply_interval_seconds:
                wait_time = self.config.min_reply_interval_seconds - seconds_since
                return False, f"Wait {wait_time:.0f}s before next action"
        
        # Check daily limits
        replies_today = sum(1 for a in self.actions_today 
                          if a.action_type == EngagementType.REPLY and a.executed)
        if replies_today >= self.config.max_replies_per_day:
            return False, f"Daily reply limit reached ({replies_today})"
        
        # Check if it's a good hour
        if now.hour not in self.config.optimal_hours:
            return False, f"Outside optimal hours (current: {now.hour})"
        
        return True, "Ready to engage"
    
    def plan_reply(self, tweet: Tweet, reply_text: str,
                   relationship: Optional[RealGraphScore] = None) -> EngagementAction:
        """
        Plan a reply action with algorithm prediction
        """
        # Get prediction
        prediction = self.algorithm.predict_engagement(tweet, reply_text, relationship)
        
        # Create action
        action = EngagementAction(
            action_type=EngagementType.REPLY,
            target_tweet=tweet,
            target_user=tweet.author,
            content=reply_text,
            predicted_score=prediction.ranking_score,
            spam_risk=prediction.spam_risk,
        )
        
        # Calculate priority based on multiple factors
        priority = 5
        if prediction.ranking_score > 0.6:
            priority += 2
        if relationship and relationship.relationship_strength > 0.3:
            priority += 2  # Prioritize existing network
        if tweet.likes > 50:
            priority += 1  # Higher visibility opportunity
        
        action.priority = min(10, priority)
        
        return action
    
    def validate_action(self, action: EngagementAction) -> Tuple[bool, str]:
        """Validate an action before execution"""
        
        # Check spam risk
        if action.spam_risk > self.config.max_spam_risk:
            return False, f"Spam risk too high ({action.spam_risk:.1%})"
        
        # Check content quality
        if action.content:
            content_score, _ = self.algorithm.calculate_content_score(action.content)
            if content_score < self.config.min_content_score:
                return False, f"Content quality too low ({content_score:.2f})"
        
        # Check predicted score
        if action.predicted_score < 0.2:
            return False, f"Predicted score too low ({action.predicted_score:.2f})"
        
        return True, "Action validated"
    
    def get_engagement_mix(self) -> Dict[EngagementType, float]:
        """
        Get optimal engagement mix for current phase
        Returns ratio of each action type
        """
        phase_mixes = {
            GrowthPhase.FOUNDATION: {
                EngagementType.REPLY: 0.6,
                EngagementType.LIKE: 0.25,
                EngagementType.RETWEET: 0.1,
                EngagementType.FOLLOW: 0.05,
            },
            GrowthPhase.MOMENTUM: {
                EngagementType.REPLY: 0.5,
                EngagementType.LIKE: 0.2,
                EngagementType.RETWEET: 0.15,
                EngagementType.QUOTE: 0.1,
                EngagementType.FOLLOW: 0.05,
            },
            GrowthPhase.SCALE: {
                EngagementType.REPLY: 0.4,
                EngagementType.LIKE: 0.2,
                EngagementType.RETWEET: 0.15,
                EngagementType.QUOTE: 0.15,
                EngagementType.FOLLOW: 0.1,
            },
            GrowthPhase.AUTHORITY: {
                EngagementType.REPLY: 0.5,
                EngagementType.QUOTE: 0.25,
                EngagementType.LIKE: 0.15,
                EngagementType.RETWEET: 0.1,
            },
        }
        return phase_mixes.get(self.config.phase, phase_mixes[GrowthPhase.MOMENTUM])


# ============================================================================
# NETWORK BUILDER
# ============================================================================

class NetworkBuilder:
    """
    Builds and maintains network relationships for RealGraph optimization
    """
    
    def __init__(self, db_path: str = DATABASE_PATH):
        self.db_path = db_path
        self._init_tables()
    
    def _init_tables(self):
        """Initialize network tracking tables"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        

        # Relationship tracking (Updated with Lead Scoring)
        c.execute('''CREATE TABLE IF NOT EXISTS network_relationships
                     (source_user_id TEXT,
                      target_user_id TEXT,
                      target_username TEXT,
                      likes_given INTEGER DEFAULT 0,
                      replies_given INTEGER DEFAULT 0,
                      retweets_given INTEGER DEFAULT 0,
                      dm_sent INTEGER DEFAULT 0,
                      follows INTEGER DEFAULT 0,
                      followed_by INTEGER DEFAULT 0,
                      mutual_followers INTEGER DEFAULT 0,
                      first_interaction TEXT,
                      last_interaction TEXT,
                      relationship_strength REAL DEFAULT 0,
                      lead_score REAL DEFAULT 0,
                      pipeline_stage TEXT DEFAULT 'cold',
                      PRIMARY KEY (source_user_id, target_user_id))''')
        
        # Engagement history
        c.execute('''CREATE TABLE IF NOT EXISTS engagement_history
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      target_user_id TEXT,
                      target_username TEXT,
                      engagement_type TEXT,
                      tweet_id TEXT,
                      our_content TEXT,
                      predicted_score REAL,
                      actual_likes INTEGER DEFAULT 0,
                      actual_replies INTEGER DEFAULT 0,
                      created_at TEXT)''')
        
        
        # VIP Candidates (Auto-Discovery)
        c.execute('''CREATE TABLE IF NOT EXISTS vip_candidates
                     (user_id TEXT PRIMARY KEY,
                      username TEXT,
                      followers INTEGER,
                      avg_engagement INTEGER,
                      niche_relevance_score REAL,
                      status TEXT DEFAULT 'candidate', -- candidate, approved, ignored
                      discovered_at TEXT)''')
        
        conn.commit()
        conn.close()
        logger.info("✅ Network tables initialized")
    
    def calculate_lead_score(self, relationship: RealGraphScore, 
                           recent_engagements: List[Dict]) -> float:
        """
        Calculate Lead Score (0-100) based on behavior and intent
        """
        score = 0.0
        
        # 1. Base Engagement (The "Warmth" Factor)
        score += relationship.likes_given * 2
        score += relationship.replies_given * 5  # Replies show higher interest
        score += relationship.retweets_given * 8 # RT is strong endorsement
        
        # 2. Reciprocity (The "Interest" Factor)
        if relationship.followed_by:
            score += 20
        if relationship.dm_history:
            score += 15
            
        # 3. Intent Signals (The "Need" Factor)
        # Scan recent interactions for keywords
        intent_keywords = ['hiring', 'building', 'stuck', 'help', 'looking for', 'budget']
        
        for interaction in recent_engagements:
            text = interaction.get('tweet_text', '').lower()
            if any(kw in text for kw in intent_keywords):
                score += 10
                break # Cap at one intent boost per scan
        
        return min(100.0, score)

    def update_pipeline_stage(self, lead_score: float) -> str:
        """Determines pipeline stage based on score"""
        if lead_score >= 50:
            return 'hot'
        elif lead_score >= 20:
            return 'warm'
        return 'cold'

    def get_relationship(self, our_user_id: str, target_user_id: str) -> Optional[RealGraphScore]:
        """Get existing relationship with a user"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''SELECT likes_given, replies_given, retweets_given,
                           dm_sent, follows, followed_by, mutual_followers,
                           last_interaction
                    FROM network_relationships
                    WHERE source_user_id = ? AND target_user_id = ?''',
                 (our_user_id, target_user_id))
        
        row = c.fetchone()
        conn.close()
        
        if not row:
            return None
        
        last_interaction = None
        if row[7]:
            last_interaction = datetime.fromisoformat(row[7])
        
        return RealGraphScore(
            source_user_id=our_user_id,
            target_user_id=target_user_id,
            likes_given=row[0],
            replies_given=row[1],
            retweets_given=row[2],
            dm_history=row[3] > 0,
            follows=row[4] > 0,
            followed_by=row[5] > 0,
            mutual_followers=row[6],
            last_interaction=last_interaction,
        )
    
    def update_relationship(self, our_user_id: str, target_user: UserProfile,
                           engagement_type: str, intent_signal: bool = False):
        """Update relationship and recalculate lead score"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        now = datetime.now().isoformat()
        
        # Get current stats (simplified read for update)
        c.execute('''SELECT likes_given, replies_given, retweets_given, 
                            dm_sent, follows, followed_by, lead_score 
                     FROM network_relationships
                     WHERE source_user_id = ? AND target_user_id = ?''',
                 (our_user_id, target_user.user_id))
        row = c.fetchone()
        
        if row:
            # Calculate new score logic would go here, simplified:
            # We just increment the counters and let a separate process or complex SQL handle scoring
            # For MVP, we boost score directly on engagement
            
            score_boost = 0
            if engagement_type == 'reply': score_boost = 5
            elif engagement_type == 'like': score_boost = 2
            
            if intent_signal: score_boost += 10
            
            field_map = {
                'like': 'likes_given',
                'reply': 'replies_given',
                'retweet': 'retweets_given',
                'dm': 'dm_sent',
                'follow': 'follows',
            }
            
            field = field_map.get(engagement_type)
            if field:
                c.execute(f'''UPDATE network_relationships
                             SET {field} = {field} + 1,
                                 last_interaction = ?,
                                 lead_score = lead_score + ?
                             WHERE source_user_id = ? AND target_user_id = ?''',
                         (now, score_boost, our_user_id, target_user.user_id))
                
                # Update stage
                current_score = row[6] + score_boost
                stage = 'hot' if current_score >= 50 else 'warm' if current_score >= 20 else 'cold'
                c.execute('''UPDATE network_relationships SET pipeline_stage = ? 
                             WHERE source_user_id = ? AND target_user_id = ?''', 
                             (stage, our_user_id, target_user.user_id))

        else:
            # Create new
            initial_score = 10 if intent_signal else 0
            # ... (Rest of insert logic similar to before but with lead columns)
            c.execute('''INSERT INTO network_relationships
                        (source_user_id, target_user_id, target_username,
                         first_interaction, last_interaction, lead_score, pipeline_stage)
                        VALUES (?, ?, ?, ?, ?, ?, 'cold')''',
                     (our_user_id, target_user.user_id, target_user.username,
                      now, now, initial_score))
            
            # Update specific field
            field_map = {
                'like': 'likes_given',
                'reply': 'replies_given',
                'retweet': 'retweets_given',
                'dm': 'dm_sent',
                'follow': 'follows',
            }
            field = field_map.get(engagement_type)
            if field:
                c.execute(f'''UPDATE network_relationships
                             SET {field} = 1
                             WHERE source_user_id = ? AND target_user_id = ?''',
                         (our_user_id, target_user.user_id))
        
        conn.commit()
        conn.close()
    
    def get_warm_targets(self, our_user_id: str, limit: int = 50) -> List[Dict]:
        """Get accounts we have existing relationships with"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''SELECT target_user_id, target_username,
                           likes_given + replies_given * 2 + retweets_given as engagement_score,
                           relationship_strength, last_interaction
                    FROM network_relationships
                    WHERE source_user_id = ?
                    ORDER BY engagement_score DESC
                    LIMIT ?''',
                 (our_user_id, limit))
        
        results = []
        for row in c.fetchall():
            results.append({
                'user_id': row[0],
                'username': row[1],
                'engagement_score': row[2],
                'relationship_strength': row[3],
                'last_interaction': row[4],
            })
        
        conn.close()
        return results
    
    
    def get_dm_candidates(self, our_user_id: str, 
                          min_score: int = 20) -> List[Dict]:
        """
        Get 'Warm' or 'Hot' leads ready for DM outreach
        Now prioritizes based on Lead Score logic, not just count
        """
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''SELECT target_user_id, target_username,
                           lead_score, pipeline_stage
                    FROM network_relationships
                    WHERE source_user_id = ?
                      AND dm_sent = 0
                      AND pipeline_stage IN ('warm', 'hot')
                    ORDER BY lead_score DESC
                    LIMIT 10''',
                 (our_user_id,))
        
        results = []
        for row in c.fetchall():
            results.append({
                'user_id': row[0],
                'username': row[1],
                'engagement_score': row[2],
                'stage': row[3]
            })
        
        conn.close()
        return results


# ============================================================================
# CONTENT VARIATION ENGINE
# ============================================================================

class ContentVariation:
    """
    Ensures content uniqueness to avoid spam detection
    """
    
    def __init__(self, db_path: str = DATABASE_PATH):
        self.db_path = db_path
        self._init_tables()
        
        # Sentence starters for variation
        self.starters = [
            "This resonates because",
            "What I've found is",
            "In my experience,",
            "The key insight here:",
            "Building on this,",
            "Something I've noticed:",
            "This aligns with",
            "One thing to add:",
            "From a technical perspective,",
            "What's interesting is",
        ]
        
        # Question templates
        self.questions = [
            "What's your take on {topic}?",
            "Have you considered {aspect}?",
            "How do you handle {challenge}?",
            "What's been your experience with {topic}?",
            "Curious - how does this compare to {alternative}?",
        ]
    
    def _init_tables(self):
        """Initialize content history tables"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''CREATE TABLE IF NOT EXISTS content_history
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      content_hash TEXT UNIQUE,
                      content TEXT,
                      created_at TEXT)''')
        
        conn.commit()
        conn.close()
    
    def calculate_similarity(self, text1: str, text2: str) -> float:
        """Calculate Jaccard similarity between texts"""
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union)
    
    def is_unique(self, content: str, threshold: float = 0.6) -> Tuple[bool, float]:
        """Check if content is sufficiently unique"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        # Get recent content
        c.execute('''SELECT content FROM content_history
                    ORDER BY created_at DESC LIMIT 50''')
        
        recent_content = [row[0] for row in c.fetchall()]
        conn.close()
        
        if not recent_content:
            return True, 0.0
        
        max_similarity = max(self.calculate_similarity(content, prev) 
                            for prev in recent_content)
        
        return max_similarity < threshold, max_similarity
    
    def record_content(self, content: str):
        """Record content in history"""
        import hashlib
        
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
        
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        try:
            c.execute('''INSERT INTO content_history (content_hash, content, created_at)
                        VALUES (?, ?, ?)''',
                     (content_hash, content, datetime.now().isoformat()))
            conn.commit()
        except sqlite3.IntegrityError:
            pass  # Duplicate content
        
        conn.close()
    
    def get_varied_starter(self) -> str:
        """Get a random varied sentence starter"""
        return random.choice(self.starters)
    
    def get_question_template(self) -> str:
        """Get a random question template"""
        return random.choice(self.questions)


# ============================================================================
# MAIN GROWTH ENGINE
# ============================================================================

class GrowthEngine:
    """
    Main orchestrator for sustainable X growth
    """
    
    def __init__(self, our_user_id: str, our_profile: UserProfile,
                 phase: GrowthPhase = GrowthPhase.MOMENTUM):
        self.our_user_id = our_user_id
        self.our_profile = our_profile
        
        # Initialize components
        self.config = GROWTH_CONFIGS[phase]
        self.algorithm = XAlgorithmModel()
        self.optimizer = GrowthOptimizer(self.algorithm)
        self.target_selector = TargetSelector(self.algorithm, self.config)
        self.engagement_strategy = EngagementStrategy(self.algorithm, self.config)
        self.network_builder = NetworkBuilder()
        self.content_variation = ContentVariation()
        
        logger.info(f"✅ Growth Engine initialized - Phase: {phase.value}")
        logger.info(f"   Max replies/day: {self.config.max_replies_per_day}")
        logger.info(f"   Min content score: {self.config.min_content_score}")
        logger.info(f"   Max spam risk: {self.config.max_spam_risk}")
    
    def evaluate_opportunity(self, tweet: Tweet) -> Dict:
        """
        Evaluate a tweet as an engagement opportunity
        Returns comprehensive evaluation
        """
        # Get existing relationship
        relationship = self.network_builder.get_relationship(
            self.our_user_id, tweet.author.user_id
        )
        
        # Target evaluation
        target_eval = self.target_selector.evaluate_target(tweet, relationship)
        
        # Algorithm prediction (with hypothetical reply)
        hypothetical_reply = "Relevant technical insight about this topic."
        prediction = self.algorithm.predict_engagement(
            tweet, hypothetical_reply, relationship, self.our_profile
        )
        
        return {
            'tweet': tweet,
            'target_evaluation': target_eval,
            'algorithm_prediction': prediction,
            'has_relationship': relationship is not None,
            'relationship_strength': relationship.relationship_strength if relationship else 0,
            'recommended': target_eval['recommended'] and prediction.spam_risk < self.config.max_spam_risk,
            'priority': self._calculate_priority(target_eval, prediction, relationship),
        }
    
    def _calculate_priority(self, target_eval: Dict, 
                           prediction: AlgorithmPrediction,
                           relationship: Optional[RealGraphScore]) -> int:
        """Calculate engagement priority (1-10)"""
        priority = 5
        
        # Boost for high-scoring targets
        if target_eval['score'] > 0.7:
            priority += 2
        elif target_eval['score'] > 0.5:
            priority += 1
        
        # Boost for existing relationships
        if relationship and relationship.relationship_strength > 0.3:
            priority += 2
        
        # Boost for good algorithm prediction
        if prediction.ranking_score > 0.5:
            priority += 1
        
        # Penalty for high spam risk
        if prediction.spam_risk > 0.2:
            priority -= 2
        
        return max(1, min(10, priority))
    
    
    def discover_vip_candidates(self, keywords: List[str] = None):
        """
        Auto-discover high-value accounts (VIPs) based on niche keywords.
        Finds accounts with high engagement and consistency.
        """
        if not keywords:
            keywords = ["building defi", "web3 engineering", "smart contracts"]
            
        logger.info("🔍 Running VIP Discovery Protocol...")
        
        candidates = {}
        
        for keyword in keywords:
            # Search for high-engagement tweets (min_faves:50 filters out noise)
            query = f"{keyword} min_faves:50 -is:retweet"
            tweets = self.client.search_tweets(query, max_results=20)
            
            for tweet in tweets:
                u = tweet.author
                
                # Filter for "Sweet Spot" VIPs (Not too big to ignore us, not too small)
                if 5000 < u.followers < 200000:
                    if u.username not in candidates:
                        candidates[u.username] = {
                            'user_id': u.user_id,
                            'username': u.username,
                            'followers': u.followers,
                            'total_engagement': 0,
                            'mentions': 0
                        }
                    
                    candidates[u.username]['total_engagement'] += tweet.likes
                    candidates[u.username]['mentions'] += 1
        
        # Store valid candidates
        conn = sqlite3.connect(self.network_builder.db_path)
        c = conn.cursor()
        
        new_vips = 0
        for username, data in candidates.items():
            # If they appeared multiple times or have high avg engagement
            avg_eng = data['total_engagement'] / data['mentions']
            
            if avg_eng > 50: # Threshold for "Consistent Engagement"
                try:
                    c.execute('''INSERT OR IGNORE INTO vip_candidates
                                (user_id, username, followers, avg_engagement, niche_relevance_score, status, discovered_at)
                                VALUES (?, ?, ?, ?, ?, 'approved', ?)''',
                             (data['user_id'], username, data['followers'], avg_eng, 0.9, 
                              datetime.now().isoformat()))
                    if c.rowcount > 0:
                        new_vips += 1
                        logger.info(f"🌟 Discovered new VIP: @{username} (Avg Likes: {avg_eng:.0f})")
                except Exception as e:
                    logger.error(f"Failed to store VIP {username}: {e}")
                    
        conn.commit()
        conn.close()
        return new_vips

    def monitor_vip_activity(self):
        """
        Poll VIP accounts for 'First Mover Advantage'.
        Checks both Config VIPs and Auto-Discovered VIPs.
        """
        from config import VIP_USERS
        
        # 1. Get Manual VIPs
        watchlist = set(VIP_USERS)
        
        # 2. Get Auto-Discovered VIPs
        conn = sqlite3.connect(self.network_builder.db_path)
        c = conn.cursor()
        c.execute("SELECT username FROM vip_candidates WHERE status = 'approved' ORDER BY avg_engagement DESC LIMIT 10")
        auto_vips = [row[0] for row in c.fetchall()]
        conn.close()
        
        watchlist.update(auto_vips)
        
        logger.info(f"👀 Checking VIP activity for {len(watchlist)} accounts ({len(auto_vips)} auto-discovered)...")
        
        found_opportunities = []
        
        for username in watchlist:
            try:
                # Get latest tweets (small batch to save API)
                tweets = self.client.get_user_tweets(username, max_results=3)
                
                if not tweets:
                    continue
                    
                for tweet in tweets:
                    # Check age
                    age = datetime.now() - tweet.created_at
                    
                    # If fresh (< 20 mins) and not already replied
                    if age < timedelta(minutes=20):
                        logger.info(f"🚨 FRESH VIP CONTENT found: @{username} ({int(age.total_seconds()/60)}m ago)")
                        
                        found_opportunities.append({
                            'tweet': tweet,
                            'is_vip': True,
                            'vip_username': username
                        })
                        
            except Exception as e:
                # If checking fails, just skip silently to not spam logs
                pass
                
        return found_opportunities

    def plan_engagement(self, tweet: Tweet, reply_text: str) -> Dict:
        """
        Plan an engagement with full validation
        """
        # Get relationship
        relationship = self.network_builder.get_relationship(
            self.our_user_id, tweet.author.user_id
        )
        
        # Check if we can act
        can_act, reason = self.engagement_strategy.can_act()
        if not can_act:
            return {
                'approved': False,
                'reason': reason,
            }
        
        # Check content uniqueness
        is_unique, similarity = self.content_variation.is_unique(reply_text)
        if not is_unique:
            return {
                'approved': False,
                'reason': f'Content too similar to recent posts ({similarity:.1%})',
            }
        
        # Create action
        action = self.engagement_strategy.plan_reply(tweet, reply_text, relationship)
        
        # Validate
        is_valid, validation_reason = self.engagement_strategy.validate_action(action)
        if not is_valid:
            return {
                'approved': False,
                'reason': validation_reason,
            }
        
        # Optimize reply
        optimization = self.optimizer.optimize_reply(tweet, reply_text)
        
        return {
            'approved': True,
            'action': action,
            'optimization': optimization,
            'predicted_score': action.predicted_score,
            'spam_risk': action.spam_risk,
            'suggestions': optimization['suggestions'],
        }
    
    def record_engagement(self, tweet: Tweet, engagement_type: str, content: str = None):
        """Record an engagement for tracking"""
        # Update network
        self.network_builder.update_relationship(
            self.our_user_id, tweet.author, engagement_type
        )
        
        # Record content
        if content:
            self.content_variation.record_content(content)
        
        # Update strategy tracking
        self.engagement_strategy.last_action_time = datetime.now()
    
    def get_status(self) -> Dict:
        """Get current growth engine status"""
        actions_today = self.engagement_strategy.actions_today
        
        replies_today = sum(1 for a in actions_today 
                          if a.action_type == EngagementType.REPLY and a.executed)
        
        can_act, reason = self.engagement_strategy.can_act()
        
        return {
            'phase': self.config.phase.value,
            'replies_today': replies_today,
            'max_replies': self.config.max_replies_per_day,
            'can_act': can_act,
            'status_reason': reason,
            'min_content_score': self.config.min_content_score,
            'max_spam_risk': self.config.max_spam_risk,
        }


# ============================================================================
# EXPORTS
# ============================================================================

__all__ = [
    'GrowthEngine',
    'GrowthPhase',
    'GrowthConfig',
    'GROWTH_CONFIGS',
    'TargetSelector',
    'EngagementStrategy',
    'NetworkBuilder',
    'ContentVariation',
    'EngagementType',
    'EngagementAction',
]


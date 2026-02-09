"""
X Algorithm Model - Based on github.com/twitter/the-algorithm
============================================================

This module implements a realistic model of X's recommendation algorithm
based on the open-sourced code. Key components modeled:

1. Heavy Ranker - Neural network predictions for engagement
2. RealGraph - Network relationship scoring
3. TweepCred - User reputation (PageRank-based)
4. Trust & Safety - Spam/quality signals

References:
- https://github.com/twitter/the-algorithm
- https://github.com/twitter/the-algorithm-ml
"""

import math
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from enum import Enum

logger = logging.getLogger(__name__)

# Import Premium config if available
try:
    from config import X_PREMIUM_TIER, PREMIUM_CONFIG
except ImportError:
    X_PREMIUM_TIER = "none"
    PREMIUM_CONFIG = {
        "visibility_multiplier": 1.0,
        "credibility_boost": 1.0,
        "reply_boost": 1.0,
    }

# ============================================================================
# ALGORITHM CONSTANTS (Derived from actual X algorithm analysis)
# ============================================================================

class EngagementType(Enum):
    """Types of engagement the algorithm predicts"""
    LIKE = "like"
    REPLY = "reply"
    RETWEET = "retweet"
    QUOTE = "quote"
    PROFILE_CLICK = "profile_click"
    FOLLOW = "follow"
    # Negative signals (CRITICAL - heavily weighted)
    BLOCK = "block"
    MUTE = "mute"
    REPORT = "report"
    NOT_INTERESTED = "not_interested"


# Heavy Ranker engagement weights (learned from algorithm-ml repo analysis)
# These represent relative importance, not multipliers
ENGAGEMENT_WEIGHTS = {
    # Positive signals
    EngagementType.LIKE: 0.5,
    EngagementType.REPLY: 1.0,          # Replies valued highly (conversation)
    EngagementType.RETWEET: 1.0,
    EngagementType.QUOTE: 1.2,          # Quote tweets = high value
    EngagementType.PROFILE_CLICK: 0.3,
    EngagementType.FOLLOW: 2.0,         # Follow = strong signal
    
    # Negative signals (HEAVILY penalized)
    EngagementType.BLOCK: -10.0,        # Devastating
    EngagementType.MUTE: -5.0,
    EngagementType.REPORT: -15.0,       # Account-level damage
    EngagementType.NOT_INTERESTED: -3.0,
}


# Recency decay parameters (from timelineranker)
RECENCY_CONFIG = {
    'half_life_hours': 6.0,             # Content value halves every 6 hours
    'max_age_hours': 48.0,              # Content >48h old gets minimal boost
    'fresh_threshold_minutes': 60,      # "Fresh" content threshold
    'fresh_bonus': 1.3,                 # 30% bonus for fresh content (NOT 100x!)
}


# Content quality signals
CONTENT_SIGNALS = {
    # Positive signals
    'substantive_length': (50, 280),    # Optimal character range
    'has_specific_insight': 1.2,        # Technical/valuable content
    'continues_conversation': 1.15,     # On-topic replies
    'includes_data': 1.1,               # Facts, numbers, sources
    
    # Neutral/contextual
    'has_media': 1.05,                  # Small boost, context-dependent
    'has_link': 0.95,                   # Slight penalty (spam signal)
    'has_question': 1.0,                # No inherent boost
    
    # Negative signals (spam indicators)
    'generic_phrases': 0.5,             # "Great post!" = 50% reduction
    'excessive_emojis': 0.7,            # >5 emojis
    'all_caps': 0.6,                    # Shouting
    'excessive_hashtags': 0.6,          # >2 hashtags
    'promotional_language': 0.4,        # "Check out", "Buy now"
}


# TweepCred (User Reputation) factors
REPUTATION_FACTORS = {
    'follower_quality_weight': 0.4,     # Real followers vs bots
    'engagement_rate_weight': 0.3,      # Likes+replies / followers
    'account_age_weight': 0.2,          # Older = more trusted
    'verification_bonus': 0.1,          # Blue check
}


# ============================================================================
# DATA CLASSES
# ============================================================================

@dataclass
class UserProfile:
    """Represents a Twitter/X user profile"""
    user_id: str
    username: str
    followers: int = 0
    following: int = 0
    tweets_count: int = 0
    account_created: Optional[datetime] = None
    is_verified: bool = False
    bio: str = ""
    engagement_rate: float = 0.0        # Calculated: engagements / followers
    
    @property
    def follower_ratio(self) -> float:
        """Followers to following ratio (quality signal)"""
        if self.following == 0:
            return self.followers
        return self.followers / self.following
    
    @property
    def account_age_years(self) -> float:
        """Account age in years"""
        if not self.account_created:
            return 1.0
        delta = datetime.now() - self.account_created
        return delta.days / 365.25


@dataclass
class Tweet:
    """Represents a tweet"""
    tweet_id: str
    author: UserProfile
    text: str
    created_at: datetime
    likes: int = 0
    retweets: int = 0
    replies: int = 0
    quotes: int = 0
    has_media: bool = False
    has_link: bool = False
    is_reply: bool = False
    reply_to_id: Optional[str] = None
    
    @property
    def engagement_velocity(self) -> float:
        """Engagements per hour since posting"""
        hours_old = max(0.1, (datetime.now() - self.created_at).total_seconds() / 3600)
        total_engagements = self.likes + self.retweets * 2 + self.replies * 2 + self.quotes * 2
        return total_engagements / hours_old


@dataclass
class RealGraphScore:
    """
    Simulates X's RealGraph - relationship strength between users
    Based on graph-feature-service in the algorithm
    """
    source_user_id: str
    target_user_id: str
    
    # Interaction history
    likes_given: int = 0
    replies_given: int = 0
    retweets_given: int = 0
    dm_history: bool = False
    follows: bool = False
    followed_by: bool = False
    
    # Mutual connections
    mutual_followers: int = 0
    
    # Recency
    last_interaction: Optional[datetime] = None
    
    @property
    def relationship_strength(self) -> float:
        """
        Calculate relationship strength (0-1 scale)
        This is what RealGraph actually outputs, not 1000x multipliers
        """
        score = 0.0
        
        # Follow relationship (strongest signal)
        if self.follows:
            score += 0.3
        if self.followed_by:
            score += 0.2
        
        # Engagement history
        score += min(0.2, self.likes_given * 0.02)
        score += min(0.15, self.replies_given * 0.05)
        score += min(0.1, self.retweets_given * 0.03)
        
        # DM history (meaningful but not 1000x)
        if self.dm_history:
            score += 0.1
        
        # Mutual connections
        score += min(0.1, self.mutual_followers * 0.005)
        
        # Recency decay
        if self.last_interaction:
            days_since = (datetime.now() - self.last_interaction).days
            recency_factor = math.exp(-days_since / 30)  # 30-day half-life
            score *= (0.5 + 0.5 * recency_factor)
        
        return min(1.0, score)


@dataclass
class AlgorithmPrediction:
    """Output of the algorithm model"""
    # Engagement probabilities (like Heavy Ranker)
    p_like: float = 0.0
    p_reply: float = 0.0
    p_retweet: float = 0.0
    p_quote: float = 0.0
    
    # Negative probabilities (CRITICAL)
    p_negative: float = 0.0
    
    # Component scores
    content_score: float = 0.0
    author_reputation: float = 0.0
    network_score: float = 0.0
    recency_score: float = 0.0
    
    # Final ranking score
    ranking_score: float = 0.0
    
    # Risk assessment
    spam_risk: float = 0.0
    
    def __str__(self) -> str:
        return (
            f"Rank: {self.ranking_score:.2f} | "
            f"Content: {self.content_score:.2f} | "
            f"Network: {self.network_score:.2f} | "
            f"Spam Risk: {self.spam_risk:.1%}"
        )


# ============================================================================
# ALGORITHM CALCULATOR
# ============================================================================

class XAlgorithmModel:
    """
    Realistic model of X's recommendation algorithm
    Based on the-algorithm and the-algorithm-ml repositories
    """
    
    def __init__(self):
        self.generic_phrases = [
            'great post', 'love this', 'so true', 'amazing', 'awesome',
            'this is great', 'well said', 'totally agree', 'facts',
            'interesting', 'nice', 'cool', 'wow', 'lol', 'haha',
            'check out', 'follow me', 'dm me', 'link in bio',
        ]
        
        self.promotional_phrases = [
            'buy now', 'limited time', 'check out my', 'follow for',
            'dm for', 'link in bio', 'promo code', 'discount',
            'giveaway', 'airdrop', 'whitelist', 'free', 'earn',
        ]
    
    def calculate_recency_score(self, created_at: datetime) -> float:
        """
        Calculate recency decay factor
        Based on actual algorithm: exponential decay with half-life
        """
        hours_old = (datetime.now() - created_at).total_seconds() / 3600
        
        if hours_old > RECENCY_CONFIG['max_age_hours']:
            return 0.1  # Minimal score for old content
        
        # Exponential decay
        half_life = RECENCY_CONFIG['half_life_hours']
        decay_factor = math.pow(0.5, hours_old / half_life)
        
        # Fresh content bonus (NOT 100x, just 30%)
        if hours_old < RECENCY_CONFIG['fresh_threshold_minutes'] / 60:
            decay_factor *= RECENCY_CONFIG['fresh_bonus']
        
        return decay_factor
    
    def calculate_content_score(self, text: str, has_media: bool = False, 
                                 has_link: bool = False) -> Tuple[float, float]:
        """
        Calculate content quality score and spam risk
        Returns: (quality_score, spam_risk)
        """
        score = 1.0
        spam_risk = 0.0
        text_lower = text.lower()
        
        # Length check
        length = len(text)
        min_len, max_len = CONTENT_SIGNALS['substantive_length']
        if min_len <= length <= max_len:
            score *= 1.1
        elif length < 20:
            score *= 0.7
            spam_risk += 0.1
        
        # Generic phrases (MAJOR spam signal)
        for phrase in self.generic_phrases:
            if phrase in text_lower:
                score *= CONTENT_SIGNALS['generic_phrases']
                spam_risk += 0.2
                break
        
        # Promotional language
        for phrase in self.promotional_phrases:
            if phrase in text_lower:
                score *= CONTENT_SIGNALS['promotional_language']
                spam_risk += 0.3
                break
        
        # Emoji count
        emoji_count = sum(1 for c in text if ord(c) > 0x1F600)
        if emoji_count > 5:
            score *= CONTENT_SIGNALS['excessive_emojis']
            spam_risk += 0.1
        
        # Hashtag count
        hashtag_count = text.count('#')
        if hashtag_count > 2:
            score *= CONTENT_SIGNALS['excessive_hashtags']
            spam_risk += 0.15
        
        # ALL CAPS
        if length > 10 and text.isupper():
            score *= CONTENT_SIGNALS['all_caps']
            spam_risk += 0.1
        
        # Media (contextual boost)
        if has_media:
            score *= CONTENT_SIGNALS['has_media']
        
        # Links (slight penalty - often spam)
        if has_link:
            score *= CONTENT_SIGNALS['has_link']
            spam_risk += 0.05
        
        # Technical/valuable content bonus
        valuable_terms = ['because', 'however', 'specifically', 'data shows',
                         'research', 'experience', 'built', 'launched', 'learned']
        if any(term in text_lower for term in valuable_terms):
            score *= CONTENT_SIGNALS['has_specific_insight']
        
        return score, min(1.0, spam_risk)
    
    def calculate_author_reputation(self, author: UserProfile) -> float:
        """
        Calculate author reputation score (TweepCred-inspired)
        """
        score = 0.0
        
        # Follower quality (ratio matters)
        ratio = author.follower_ratio
        if ratio > 2.0:
            score += 0.3
        elif ratio > 1.0:
            score += 0.2
        elif ratio > 0.5:
            score += 0.1
        else:
            score += 0.05  # Low ratio = potential bot
        
        # Engagement rate
        if author.engagement_rate > 0.05:
            score += 0.3
        elif author.engagement_rate > 0.02:
            score += 0.2
        elif author.engagement_rate > 0.01:
            score += 0.1
        
        # Account age
        age = author.account_age_years
        if age > 3:
            score += 0.2
        elif age > 1:
            score += 0.15
        elif age > 0.5:
            score += 0.1
        else:
            score += 0.05  # New accounts = less trusted
        
        # Verification
        if author.is_verified:
            score += 0.1
        
        # Follower count (logarithmic)
        if author.followers > 0:
            follower_score = math.log10(max(1, author.followers)) / 7  # Scale to ~1.0 at 10M
            score += min(0.2, follower_score)
        
        return min(1.0, score)
    
    def calculate_network_score(self, relationship: Optional[RealGraphScore]) -> float:
        """
        Calculate network proximity score
        This is NOT a 1000x multiplier - it's a 0-1 feature
        """
        if relationship is None:
            return 0.1  # Cold outreach penalty
        
        return relationship.relationship_strength
    
    def predict_engagement(self, tweet: Tweet, reply_text: str,
                           relationship: Optional[RealGraphScore] = None,
                           our_profile: Optional[UserProfile] = None) -> AlgorithmPrediction:
        """
        Predict how the algorithm will treat this reply
        Simulates the Heavy Ranker's predictions
        
        Premium+ accounts get significant visibility boosts
        """
        prediction = AlgorithmPrediction()
        
        # Get Premium boosts
        visibility_mult = PREMIUM_CONFIG.get('visibility_multiplier', 1.0)
        credibility_boost = PREMIUM_CONFIG.get('credibility_boost', 1.0)
        reply_boost = PREMIUM_CONFIG.get('reply_boost', 1.0)
        
        # 1. Content quality
        content_score, spam_risk = self.calculate_content_score(
            reply_text, 
            has_media=False,  # We'll set this dynamically
            has_link='http' in reply_text.lower()
        )
        prediction.content_score = content_score
        
        # Premium+ accounts have more spam tolerance
        spam_reduction = 1.0 - (credibility_boost - 1.0) * 0.5  # Up to 40% reduction
        prediction.spam_risk = spam_risk * spam_reduction
        
        # 2. Author reputation (our account) - boosted by Premium
        if our_profile:
            base_reputation = self.calculate_author_reputation(our_profile)
            prediction.author_reputation = min(1.0, base_reputation * credibility_boost)
        else:
            prediction.author_reputation = 0.3 * credibility_boost
        
        # 3. Network score
        prediction.network_score = self.calculate_network_score(relationship)
        
        # 4. Recency (of our reply to their tweet)
        prediction.recency_score = self.calculate_recency_score(tweet.created_at)
        
        # 5. Calculate engagement probabilities (boosted by Premium visibility)
        base_engagement = 0.05 * visibility_mult  # 5% -> 15% with Premium+
        
        # Engagement boost from network proximity
        network_boost = 1.0 + prediction.network_score
        
        # Quality boost
        quality_boost = prediction.content_score
        
        # Calculate probabilities (Premium+ replies shown to more people)
        prediction.p_like = min(0.6, base_engagement * network_boost * quality_boost * 2 * reply_boost)
        prediction.p_reply = min(0.4, base_engagement * network_boost * quality_boost * reply_boost)
        prediction.p_retweet = min(0.15, base_engagement * 0.5 * network_boost * quality_boost * reply_boost)
        prediction.p_quote = min(0.08, base_engagement * 0.3 * network_boost * quality_boost * reply_boost)
        
        # Negative probability (CRITICAL) - Premium accounts less likely to be flagged
        prediction.p_negative = min(0.5, prediction.spam_risk * (1 - prediction.network_score) / credibility_boost)
        
        # 6. Final ranking score
        # Premium+ replies are prioritized in threads
        positive_score = (
            prediction.p_like * ENGAGEMENT_WEIGHTS[EngagementType.LIKE] +
            prediction.p_reply * ENGAGEMENT_WEIGHTS[EngagementType.REPLY] +
            prediction.p_retweet * ENGAGEMENT_WEIGHTS[EngagementType.RETWEET] +
            prediction.p_quote * ENGAGEMENT_WEIGHTS[EngagementType.QUOTE]
        )
        
        negative_score = prediction.p_negative * abs(ENGAGEMENT_WEIGHTS[EngagementType.NOT_INTERESTED])
        
        # Apply Premium reply boost to final score
        prediction.ranking_score = max(0, (positive_score - negative_score) * prediction.recency_score * reply_boost)
        
        return prediction
    
    def should_engage(self, prediction: AlgorithmPrediction, 
                      min_score: float = 0.3,
                      max_spam_risk: float = 0.3) -> Tuple[bool, str]:
        """
        Decide if we should engage based on prediction
        Returns: (should_engage, reason)
        """
        if prediction.spam_risk > max_spam_risk:
            return False, f"Spam risk too high ({prediction.spam_risk:.1%})"
        
        if prediction.ranking_score < min_score:
            return False, f"Ranking score too low ({prediction.ranking_score:.2f})"
        
        if prediction.p_negative > 0.3:
            return False, f"High negative feedback risk ({prediction.p_negative:.1%})"
        
        return True, f"Good opportunity (score: {prediction.ranking_score:.2f})"


# ============================================================================
# GROWTH OPTIMIZER
# ============================================================================

class GrowthOptimizer:
    """
    Optimizes content and strategy for sustainable growth
    """
    
    def __init__(self, algorithm: XAlgorithmModel):
        self.algorithm = algorithm
    
    def optimize_reply(self, original_tweet: Tweet, draft_reply: str) -> Dict:
        """
        Analyze and suggest improvements to a reply
        """
        # Get baseline prediction
        prediction = self.algorithm.predict_engagement(original_tweet, draft_reply)
        
        suggestions = []
        optimized = draft_reply
        
        # Check for generic phrases
        for phrase in self.algorithm.generic_phrases:
            if phrase in draft_reply.lower():
                suggestions.append(f"Remove generic phrase: '{phrase}'")
        
        # Check length
        if len(draft_reply) < 50:
            suggestions.append("Reply is too short - add more substance")
        elif len(draft_reply) > 280:
            suggestions.append("Reply is too long - trim to key points")
        
        # Check for value-add
        valuable_patterns = ['because', 'specifically', 'for example', 'in my experience']
        has_value = any(p in draft_reply.lower() for p in valuable_patterns)
        if not has_value:
            suggestions.append("Add specific insight or experience")
        
        # Question check
        if '?' not in draft_reply:
            suggestions.append("Consider adding a thoughtful question to drive engagement")
        
        return {
            'original': draft_reply,
            'prediction': prediction,
            'suggestions': suggestions,
            'quality_score': prediction.content_score,
            'spam_risk': prediction.spam_risk,
            'recommended': prediction.spam_risk < 0.3 and prediction.content_score > 0.8
        }
    
    def rank_opportunities(self, tweets: List[Tweet], 
                           relationships: Dict[str, RealGraphScore]) -> List[Dict]:
        """
        Rank tweet opportunities by expected value
        """
        opportunities = []
        
        for tweet in tweets:
            # Get relationship if we have one
            relationship = relationships.get(tweet.author.user_id)
            
            # Calculate opportunity score
            # Factors: author reputation, recency, existing relationship, tweet engagement
            
            author_score = self.algorithm.calculate_author_reputation(tweet.author)
            recency_score = self.algorithm.calculate_recency_score(tweet.created_at)
            network_score = self.algorithm.calculate_network_score(relationship)
            
            # Tweet engagement velocity (viral potential)
            velocity_score = min(1.0, tweet.engagement_velocity / 100)
            
            # Combined opportunity score
            opportunity_score = (
                author_score * 0.3 +
                recency_score * 0.25 +
                network_score * 0.25 +
                velocity_score * 0.2
            )
            
            opportunities.append({
                'tweet': tweet,
                'score': opportunity_score,
                'author_score': author_score,
                'recency_score': recency_score,
                'network_score': network_score,
                'velocity_score': velocity_score,
                'has_relationship': relationship is not None,
            })
        
        # Sort by score
        opportunities.sort(key=lambda x: x['score'], reverse=True)
        
        return opportunities


# ============================================================================
# EXPORTS
# ============================================================================

__all__ = [
    'XAlgorithmModel',
    'GrowthOptimizer',
    'AlgorithmPrediction',
    'RealGraphScore',
    'UserProfile',
    'Tweet',
    'EngagementType',
    'ENGAGEMENT_WEIGHTS',
    'RECENCY_CONFIG',
    'CONTENT_SIGNALS',
]


"""
Lead scoring engine with fixed scoring logic
"""
import logging
from datetime import datetime
from typing import Dict, List
from models import LeadScore

logger = logging.getLogger(__name__)

class LeadScoringEngine:
    """AI-powered lead qualification"""
    
    # Intent keywords
    HIGH_INTENT_KEYWORDS = ['building', 'launching', 'need', 'looking for', 'hiring', 'seeking', 'want to build']
    MEDIUM_INTENT_KEYWORDS = ['protocol', 'defi', 'smart contract', 'blockchain', 'web3', 'crypto']
    COMPLEX_KEYWORDS = ['multi-chain', 'protocol', 'infrastructure', 'enterprise', 'scalable']
    
    # Decision maker titles
    DECISION_MAKER_TITLES = ['founder', 'ceo', 'cto', 'head of', 'vp', 'director', 'co-founder']
    
    @staticmethod
    def score_lead(lead_data: Dict, recent_tweets: List[str] = None) -> LeadScore:
        """
        Calculate comprehensive lead score
        
        Scoring breakdown:
        - Engagement: 0-40 points (our replies, their engagements, DM response)
        - Intent: 0-30 points (keywords in bio and tweets)
        - Authority: 0-20 points (followers, decision maker title)
        - Timing: 0-10 points (recency of engagement)
        Total: 0-100 points (capped)
        """
        
        score = LeadScore()
        recent_tweets = recent_tweets or []
        
        # ENGAGEMENT SCORE (0-40 points)
        our_replies = lead_data.get('our_replies_count', 0)
        their_engagements = lead_data.get('their_engagements_count', 0)
        
        # Our replies contribution (max 10 points)
        if our_replies >= 5:
            score.engagement_score = 10
        elif our_replies >= 3:
            score.engagement_score = 7
        elif our_replies >= 1:
            score.engagement_score = 3
        
        # Their engagements contribution (max 20 points)
        if their_engagements >= 3:
            score.engagement_score += 20
        elif their_engagements >= 2:
            score.engagement_score += 15
        elif their_engagements >= 1:
            score.engagement_score += 10
        
        # DM response bonus (max 10 points)
        if lead_data.get('dm_response'):
            score.engagement_score += 10
        
        # Cap engagement score at 40
        score.engagement_score = min(score.engagement_score, 40)
        
        # INTENT SCORE (0-30 points)
        bio = (lead_data.get('bio') or '').lower()
        recent_text = ' '.join(recent_tweets).lower() if recent_tweets else ''
        combined_text = f"{bio} {recent_text}"
        
        # Check for high intent keywords (max 15 points from bio OR tweets, not both)
        bio_high_intent = any(keyword in bio for keyword in LeadScoringEngine.HIGH_INTENT_KEYWORDS)
        tweets_high_intent = any(keyword in recent_text for keyword in LeadScoringEngine.HIGH_INTENT_KEYWORDS)
        
        if bio_high_intent or tweets_high_intent:
            score.intent_score = 15
        elif any(keyword in combined_text for keyword in LeadScoringEngine.MEDIUM_INTENT_KEYWORDS):
            score.intent_score = 10
        
        # Additional intent from recent tweets (max 15 more points)
        if tweets_high_intent and not bio_high_intent:
            score.intent_score += 15
        elif any(keyword in recent_text for keyword in LeadScoringEngine.MEDIUM_INTENT_KEYWORDS):
            score.intent_score += 5
        
        # Cap intent score at 30
        score.intent_score = min(score.intent_score, 30)
        
        # AUTHORITY SCORE (0-20 points)
        followers = lead_data.get('followers', 0)
        
        if followers >= 50000:
            score.authority_score = 15
        elif followers >= 10000:
            score.authority_score = 12
        elif followers >= 5000:
            score.authority_score = 10
        elif followers >= 1000:
            score.authority_score = 7
        else:
            score.authority_score = 3  # Base score for any followers
        
        # Decision maker bonus (max 5 points)
        if any(title in bio for title in LeadScoringEngine.DECISION_MAKER_TITLES):
            score.authority_score += 5
        
        # Cap authority score at 20
        score.authority_score = min(score.authority_score, 20)
        
        # TIMING SCORE (0-10 points)
        last_engagement = lead_data.get('last_engagement')
        if last_engagement:
            try:
                if isinstance(last_engagement, str):
                    last_engagement_dt = datetime.fromisoformat(last_engagement.replace('Z', '+00:00'))
                else:
                    last_engagement_dt = last_engagement
                
                days_since = (datetime.now() - last_engagement_dt.replace(tzinfo=None)).days
                
                if days_since <= 1:
                    score.timing_score = 10
                elif days_since <= 3:
                    score.timing_score = 7
                elif days_since <= 7:
                    score.timing_score = 5
                elif days_since <= 14:
                    score.timing_score = 3
            except Exception as e:
                logger.warning(f"Error calculating timing score: {e}")
        
        return score
    
    @staticmethod
    def estimate_deal_size(lead_data: Dict) -> int:
        """
        Estimate potential deal size based on lead characteristics
        
        Base: $10k
        Multipliers based on:
        - Follower count (company size indicator)
        - Complexity keywords (project complexity)
        """
        
        base_size = 10000  # $10k base
        
        # Company size indicator
        followers = lead_data.get('followers', 0)
        if followers >= 50000:
            multiplier = 3.0
        elif followers >= 10000:
            multiplier = 2.0
        elif followers >= 5000:
            multiplier = 1.5
        elif followers >= 1000:
            multiplier = 1.2
        else:
            multiplier = 1.0
        
        # Complexity indicator from bio
        bio = (lead_data.get('bio') or '').lower()
        if any(keyword in bio for keyword in LeadScoringEngine.COMPLEX_KEYWORDS):
            multiplier *= 1.5
        
        return int(base_size * multiplier)


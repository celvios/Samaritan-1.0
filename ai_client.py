"""
AI Client - Claude-powered Reply Generation
============================================

Generates high-quality, contextual replies using Claude.
Optimized for X algorithm by avoiding spam patterns.
"""

import anthropic
import json
import re
import logging
from typing import Dict, Optional, List
from dataclasses import dataclass

from config import ANTHROPIC_API_KEY, CLAUDE_MODEL, COMPANY_NAME, COMPANY_DESCRIPTION

logger = logging.getLogger(__name__)

# ============================================================================
# REPLY TEMPLATES & PATTERNS
# ============================================================================

REPLY_STYLES = {
    'technical': {
        'description': 'Deep technical insight',
        'tone': 'knowledgeable, specific, helpful',
        'example': "The gas optimization here is clever - using calldata instead of memory saves ~2k gas per call. Have you considered batching for even more savings?",
    },
    'experiential': {
        'description': 'Share relevant experience',
        'tone': 'relatable, credible, conversational',
        'example': "Ran into this exact challenge last month. What worked for us was implementing a retry mechanism with exponential backoff. Happy to share the implementation.",
    },
    'analytical': {
        'description': 'Data-driven observation',
        'tone': 'objective, insightful, measured',
        'example': "Looking at on-chain data, protocols with this pattern see ~40% better retention. The UX tradeoff seems worth it based on the numbers.",
    },
    'curious': {
        'description': 'Thoughtful question',
        'tone': 'engaged, curious, respectful',
        'example': "Interesting approach to liquidity management. How do you handle the rebalancing during high volatility periods?",
    },
    'supportive': {
        'description': 'Genuine encouragement with substance',
        'tone': 'warm, specific, not generic',
        'example': "The composability angle here is underrated. Most people miss how this enables downstream integrations. Excited to see where you take it.",
    },
}

# Topics we have expertise in (from brand config)
EXPERTISE_AREAS = [
    'defi', 'yield optimization', 'smart contracts', 'autonomous agents',
    'mev protection', 'cross-chain', 'liquidity', 'vaults', 'trading bots',
    'blockchain', 'web3', 'crypto', 'protocol design', 'gas optimization',
]


@dataclass
class GeneratedReply:
    """A generated reply with metadata"""
    text: str
    style: str
    has_question: bool
    technical_terms: List[str]
    confidence_score: float
    token_count: int


# ============================================================================
# AI CLIENT
# ============================================================================

class AIClient:
    """
    Claude-powered reply generation optimized for X growth
    """
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key or ANTHROPIC_API_KEY
        if not self.api_key:
            raise ValueError("Anthropic API key required")
        
        self.client = anthropic.Anthropic(api_key=self.api_key)
        self.model = CLAUDE_MODEL
        self.total_tokens = 0
        self.total_cost = 0.0
        
        logger.info(f"✅ AI Client initialized with model: {self.model}")
    
    def generate_reply(self, 
                       tweet_text: str,
                       author_username: str,
                       author_bio: str = "",
                       author_followers: int = 0,
                       style: str = None,
                       context: Dict = None) -> Optional[GeneratedReply]:
        """
        Generate an optimized reply for a tweet
        """
        context = context or {}
        
        # Auto-select style if not provided
        if not style:
            style = self._select_style(tweet_text, author_bio)
        
        style_info = REPLY_STYLES.get(style, REPLY_STYLES['experiential'])
        
        prompt = self._build_prompt(
            tweet_text=tweet_text,
            author_username=author_username,
            author_bio=author_bio,
            author_followers=author_followers,
            style_info=style_info,
            context=context,
        )
        
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=300,
                temperature=0.7,
                messages=[{"role": "user", "content": prompt}]
            )
            
            # Track usage
            self.total_tokens += response.usage.input_tokens + response.usage.output_tokens
            self.total_cost += (response.usage.input_tokens * 0.003 + 
                               response.usage.output_tokens * 0.015) / 1000
            
            # Parse response
            reply_text = response.content[0].text.strip()
            
            # Try to extract JSON if present
            json_match = re.search(r'\{[^}]+\}', reply_text, re.DOTALL)
            if json_match:
                try:
                    data = json.loads(json_match.group())
                    reply_text = data.get('reply', reply_text)
                except json.JSONDecodeError:
                    pass
            
            # Clean up the reply
            reply_text = self._clean_reply(reply_text)
            
            # Validate
            if not self._validate_reply(reply_text):
                logger.warning(f"Generated reply failed validation: {reply_text[:50]}...")
                return None
            
            
            return GeneratedReply(
                text=reply_text,
                style=style,
                has_question='?' in reply_text,
                technical_terms=self._extract_technical_terms(reply_text),
                confidence_score=self._calculate_confidence(reply_text, tweet_text),
                token_count=response.usage.output_tokens,
            )
            
        except Exception as e:
            logger.error(f"Reply generation error: {e}")
            return None

    def generate_raw_completion(self, prompt: str) -> Optional[str]:
        """
        Generic raw completion for internal tools (Articles, cleanup, etc)
        """
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1500, # Higher limit for articles
                temperature=0.7,
                messages=[{"role": "user", "content": prompt}]
            )
            
            self.total_tokens += response.usage.input_tokens + response.usage.output_tokens
            
            # Extract text
            text = response.content[0].text.strip()
            
            # If JSON was requested, try to extract just the JSON part
            if "Format: JSON" in prompt or "Format as JSON" in prompt:
                json_match = re.search(r'\[.*\]|\{.*\}', text, re.DOTALL)
                if json_match:
                    return json_match.group()
            
            return text
            
        except Exception as e:
            logger.error(f"Raw completion error: {e}")
            return None
    
    def _build_prompt(self, tweet_text: str, author_username: str,
                      author_bio: str, author_followers: int,
                      style_info: Dict, context: Dict) -> str:
        """Build the generation prompt"""
        from brand_config import BRAND_VOICE
        
        # Format style rules for prompt
        style_rules = "\n".join([f"- {rule}" for rule in BRAND_VOICE['style_rules']])
        blocked_words = ", ".join(BRAND_VOICE['blocked_words'])
        tone = BRAND_VOICE['tone_settings']
        
        return f"""You are a reply generator for @{COMPANY_NAME} on X/Twitter.
        
YOUR PERSONA:
{BRAND_VOICE['persona']}

TONE SETTINGS (0-10):
- Humor: {tone['humor_level']}/10
- Formality: {tone['formal_level']}/10
- Aggressiveness: {tone['aggressiveness']}/10

BRAND IDENTITY & STYLE RULES:
{style_rules}

BANNED WORDS (Do NOT use):
{blocked_words}

CONTEXT:
REPLYING TO: @{author_username}
THEIR BIO: {author_bio or 'Not available'}
FOLLOWERS: {author_followers:,}

THEIR TWEET:
"{tweet_text}"

GOAL: {style_info['description']}
TARGET FEEL: {style_info['tone']}

CRITICAL RULES (X Algorithm Optimization):
1. LENGTH: 50-200 characters ideal. Never exceed 280.
2. NO GENERIC PHRASES: Never use "Great post", "Love this", "So true", "Amazing", "Interesting"
3. BE SPECIFIC: Reference actual details from their tweet
4. ADD VALUE: Share insight, experience, or ask thoughtful question
5. NO PROMOTIONAL: Don't mention your product/service unless directly relevant
6. NO LINKS: Never include URLs
7. MAX 2 EMOJIS: Use sparingly or not at all
8. NO HASHTAGS: They look spammy in replies
9. BE CONVERSATIONAL: Write like a real person, not a brand

Generate a single reply. Just the reply text, nothing else:"""

    def _select_style(self, tweet_text: str, author_bio: str) -> str:
        """Auto-select appropriate reply style"""
        text = (tweet_text + " " + (author_bio or "")).lower()
        
        # Technical content
        technical_keywords = ['code', 'build', 'ship', 'deploy', 'contract', 'protocol',
                            'implementation', 'architecture', 'optimization', 'bug']
        if any(kw in text for kw in technical_keywords):
            return 'technical'
        
        # Question or discussion
        if '?' in tweet_text:
            return 'experiential'
        
        # Data/metrics mentioned
        if any(char.isdigit() for char in tweet_text) and '%' in tweet_text:
            return 'analytical'
        
        # Announcement or launch
        announcement_keywords = ['launching', 'shipped', 'released', 'announcing', 'excited']
        if any(kw in text for kw in announcement_keywords):
            return 'supportive'
        
        # Default to curious
        return 'curious'
    
    def _clean_reply(self, text: str) -> str:
        """Clean up generated reply"""
        # Remove quotes if wrapped
        text = text.strip('"\'')
        
        # Remove any JSON formatting
        if text.startswith('{'):
            try:
                data = json.loads(text)
                text = data.get('reply', text)
            except:
                pass
        
        # Remove excessive whitespace
        text = ' '.join(text.split())
        
        # Ensure not too long
        if len(text) > 280:
            # Try to cut at sentence boundary
            sentences = text.split('. ')
            text = sentences[0]
            if len(text) < 200 and len(sentences) > 1:
                text += '. ' + sentences[1]
            if len(text) > 280:
                text = text[:277] + '...'
        
        return text
    
    def _validate_reply(self, text: str) -> bool:
        """Validate reply quality"""
        
        # Too short
        if len(text) < 20:
            return False
        
        # Too long
        if len(text) > 280:
            return False
        
        # Generic phrases
        generic = ['great post', 'love this', 'so true', 'amazing', 'awesome',
                  'interesting', 'nice', 'cool', 'wow', 'this is great']
        if any(phrase in text.lower() for phrase in generic):
            return False
        
        # Promotional
        promo = ['check out', 'follow me', 'dm me', 'link in bio']
        if any(phrase in text.lower() for phrase in promo):
            return False
        
        # Too many emojis
        emoji_count = sum(1 for c in text if ord(c) > 0x1F600)
        if emoji_count > 3:
            return False
        
        # Has hashtag
        if '#' in text:
            return False
        
        return True
    
    def _extract_technical_terms(self, text: str) -> List[str]:
        """Extract technical terms from reply"""
        technical_terms = [
            'protocol', 'contract', 'vault', 'liquidity', 'gas', 'chain',
            'defi', 'yield', 'mev', 'arbitrage', 'swap', 'pool', 'token',
            'bridge', 'oracle', 'governance', 'staking', 'farming',
        ]
        
        found = []
        text_lower = text.lower()
        for term in technical_terms:
            if term in text_lower:
                found.append(term)
        
        return found
    
    def _calculate_confidence(self, reply: str, original: str) -> float:
        """Calculate confidence score for the reply"""
        score = 0.5  # Base score
        
        # Length in sweet spot
        if 50 <= len(reply) <= 200:
            score += 0.1
        
        # Has question (engagement)
        if '?' in reply:
            score += 0.1
        
        # Has technical terms
        if self._extract_technical_terms(reply):
            score += 0.1
        
        # References original (word overlap)
        original_words = set(original.lower().split())
        reply_words = set(reply.lower().split())
        overlap = len(original_words.intersection(reply_words))
        if overlap >= 2:
            score += 0.1
        
        # Not too similar (unique content)
        similarity = overlap / max(len(reply_words), 1)
        if similarity < 0.3:
            score += 0.1
        
        return min(1.0, score)
    
    def generate_dm(self, username: str, context: str,
                    engagement_history: str = "") -> Optional[str]:
        """Generate a personalized DM"""
        
        prompt = f"""Generate a short, personalized DM to @{username}.

CONTEXT: {context}
ENGAGEMENT HISTORY: {engagement_history or 'First contact'}

RULES:
1. Keep it under 200 characters
2. Be genuine and specific
3. Don't be salesy
4. Reference shared interests or previous interactions
5. Have a clear but soft purpose
6. Sound like a real person

Generate just the DM text:"""

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=100,
                temperature=0.7,
                messages=[{"role": "user", "content": prompt}]
            )
            
            dm_text = response.content[0].text.strip().strip('"\'')
            
            # Validate
            if len(dm_text) > 280:
                dm_text = dm_text[:277] + '...'
            
            return dm_text
            
        except Exception as e:
            logger.error(f"DM generation error: {e}")
            return None
    
    def get_usage_stats(self) -> Dict:
        """Get API usage statistics"""
        return {
            'total_tokens': self.total_tokens,
            'total_cost': f"${self.total_cost:.4f}",
            'model': self.model,
        }


# ============================================================================
# EXPORTS
# ============================================================================

__all__ = [
    'AIClient',
    'GeneratedReply',
    'REPLY_STYLES',
]





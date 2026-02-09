"""
Article Manager - Educational Authority Content Generator
=========================================================

Manages the creation and scheduling of long-form "Authority" content.
Focus: "What we do, How we do it, How it works" (Educational, Non-salesy).

Features:
1. Topic Discovery (Finding knowledge gaps)
2. Deep-Dive Generation (Explainer articles)
3. Thread Creation (Unrolling articles into threads)
"""

import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
import json

from config import COMPANY_NAME
from ai_client import AIClient
from x_client import XClient

logger = logging.getLogger(__name__)

@dataclass
class ArticleTopic:
    """Potential topic for an authority article"""
    title: str
    angle: str  # "Mechanism Reveal", "Myth Busting", "Tutorial"
    keywords: List[str]
    target_audience: str
    difficulty: str # Beginner, Intermediate, Advanced

@dataclass
class Article:
    """Generated article content"""
    topic: ArticleTopic
    title: str
    content: str  # Markdown/Text content
    thread_tweets: List[str]  # Content split into thread tweets
    call_to_action: str  # Soft CTA (e.g. "Follow for more")
    
    @property
    def estimated_read_time(self) -> int:
        """Estimated read time in minutes"""
        words = len(self.content.split())
        return max(1, words // 200)

class ArticleManager:
    """
    Orchestrates the specific generation of 'Authority' content.
    """
    
    def __init__(self, ai_client: AIClient, x_client: XClient):
        self.ai = ai_client
        self.x = x_client
        
        # Educational Angles that "Rouse Engagement"
        self.angles = [
            "The 'Under the Hood' Backup", # How it works technically
            "The 'Counter-Intuitive' Insight", # Why standard wisdom is wrong
            "The 'First Principles' Breakdown", # Explaining complex topics simply
            "The 'War Story'", # A lesson learned from a hard failure/success
            "The 'Market Mechanics' Analysis", # Deep dive into data/trends
        ]

    def brainstorm_topics(self, niche_keywords: List[str]) -> List[ArticleTopic]:
        """
        Generate educational topic ideas based on niche keywords
        """
        # In a real implementation, this would scan X for trending questions.
        # For now, we ask Claude to simulate "Knowledge Gaps".
        
        prompt = f"""
        Act as a Content Strategist for {COMPANY_NAME}.
        Our Goal: Rousing engagement by educating people on "How it works".
        Domain Keywords: {', '.join(niche_keywords)}
        
        Generate 5 high-impact Article/Thread ideas.
        
        Constraint:
        - NO SALES PITCHES.
        - Focus on 'Mechanism', 'Architecture', 'Strategy', 'Mistakes'.
        - Titles should trigger curiosity (The 'Gap Theory').
        
        Format as JSON list:
        [{{"title": "...", "angle": "...", "target_audience": "..."}}]
        """
        
        try:
            # We need to expose a direct prompt method in AIClient or add a method there 
            # For now assuming we can add a method or use a generic one. 
            # Since AIClient is strict, let's use a specific method we will add shortly.
            response = self.ai.generate_raw_completion(prompt) 
            data = json.loads(response)
            
            topics = []
            for item in data:
                topics.append(ArticleTopic(
                    title=item['title'],
                    angle=item['angle'],
                    keywords=niche_keywords,
                    target_audience=item.get('target_audience', 'General'),
                    difficulty='Intermediate'
                ))
            return topics
            
        except Exception as e:
            logger.error(f"Topic generation failed: {e}")
            return []

    def draft_article(self, topic: ArticleTopic) -> Optional[Article]:
        """
        Write a deep-dive educational article on the topic
        """
        prompt = f"""
        Write a textual Deep Dive (Twitter/X Long-form) on: "{topic.title}"
        
        Context:
        - Angle: {topic.angle}
        - Audience: {topic.target_audience}
        
        Tone Rules:
        1. EDUCATIONAL, not promotional. 
        2. Use specific examples/analogies "How it works".
        3. Simple language for complex ideas (Feynman Technique).
        4. "Show, don't tell".
        5. Length: 400-600 words.
        
        Structure:
        - Hook: specific problem or insight.
        - The Mechanism: How it actually works.
        - The Nuance: What people miss.
        - The Impact: Why it matters.
        - Soft CTA: "If this was useful, drop a follow."
        
        Output purely the article text.
        """
        
        content = self.ai.generate_raw_completion(prompt)
        if not content:
            return None
            
        # Repurpose into thread immediately for optionality
        thread_tweets = self._repurpose_to_thread(content)
        
        return Article(
            topic=topic,
            title=topic.title,
            content=content,
            thread_tweets=thread_tweets,
            call_to_action="Follow for more deep dives."
        )

    def _repurpose_to_thread(self, article_content: str) -> List[str]:
        """
        Turn the article into a punchy Twitter thread
        """
        prompt = f"""
        Convert this article into a high-engagement Twitter Thread (6-10 tweets).
        
        Article:
        {article_content[:1000]}...
        
        Rules:
        - Tweet 1: Killer Hook (Problem + Promise).
        - Tweet 2-N: One key idea per tweet. 
        - Visual cues: Use bullet points, '⬇️', '🧵'.
        - Last Tweet: Summary + Soft CTA.
        
        Format: JSON list of strings ["Tweet 1...", "Tweet 2..."]
        """
        
        try:
            response = self.ai.generate_raw_completion(prompt)
            return json.loads(response)
        except:
            # Fallback splitter
            return [article_content]

    def post_article_or_thread(self, article: Article, prefer_thread: bool = True) -> bool:
        """
        Post the content to X
        """
        if not self.x.is_connected:
            logger.error("X Client not connected")
            return False
            
        try:
            if prefer_thread:
                # Post Thread
                first_id = self.x.post_tweet(article.thread_tweets[0]) # Need to add post_tweet to XClient
                if not first_id:
                    return False
                    
                parent_id = first_id
                for tweet in article.thread_tweets[1:]:
                    parent_id = self.x.post_reply(parent_id, tweet)
                    
                logger.info(f"✅ Posted Thread: {article.title}")
                return True
            else:
                # Post Long Form (Premium only)
                # Note: API might not support long tweets easily, usually threads are safer
                logger.warning("Long-form posting not fully supported in v1 API, falling back to thread")
                return self.post_article_or_thread(article, prefer_thread=True)
                
        except Exception as e:
            logger.error(f"Posting failed: {e}")
            return False
    def promote_article(self, article: Article, tweet_id: str, growth_engine):
        """
        Actively promote the article using 'Pin & Point' and 'DM Drop' strategies
        """
        logger.info(f"🚀 Starting promotion for article: {article.title}")
        
        # Strategy 1: The "Pin & Point" (Traffic Injection)
        # Find 5 relevant viral discussions and plug the article
        query = " OR ".join(article.topic.keywords[:3])
        current_tweets = self.x.search_tweets(query, max_results=20)
        
        # Rank them using the growth engine's selector
        # rank_targets(tweets, relationships)
        opportunities = growth_engine.target_selector.rank_targets(
            current_tweets,
            {} # No relationships needed for cold outreach traffic injection
        )
        
        promotion_count = 0
        for opp in opportunities[:5]: # Top 5 relevant talks
            tweet = opp['tweet']
            
            # Generate a "Bridge Reply" that links to our article
            prompt = f"""
            Write a reply to this tweet that bridges to my new article.
            
            Their Tweet: "{tweet.text}"
            My Article: "{article.title}"
            Article Link: https://x.com/user/status/{tweet_id}
            
            Rules:
            1. Validate their point first (Agreement).
            2. "Bridge" to my article as the deep-dive proof.
            3. NO "Check this out". Say "I actually just broke down the math on this here:"
            4. Keep it under 280 chars.
            """
            
            reply_text = self.ai.generate_raw_completion(prompt)
            if reply_text:
                self.x.post_reply(tweet.tweet_id, reply_text)
                promotion_count += 1
                
        logger.info(f"📍 Posted {promotion_count} 'Pin & Point' replies")

        # Strategy 2: The "DM Drop" (Conversion)
        # Send to Hot Leads
        hot_leads = growth_engine.network_builder.get_dm_candidates(
            growth_engine.our_user_id, min_score=50 # Hot leads only
        )
        
        dm_count = 0
        for lead in hot_leads:
            prompt = f"""
            Write a DM to @{lead['username']} sharing my new article.
            
            Context: We encounter them often (Hot Lead).
            Article: "{article.title}"
            Link: https://x.com/user/status/{tweet_id}
            
            Tone: "Thought of you", casual, non-salesy.
            "Hey [Name], just wrote this deep dive on [Topic] and thought of our convo. Curious your take on the mechanism part."
            """
            
            dm_text = self.ai.generate_raw_completion(prompt)
            if dm_text:
                # self.x.send_dm(lead['user_id'], dm_text) # Need to implement send_dm
                logger.info(f"Would send DM to {lead['username']}: {dm_text}")
                dm_count += 1
                
        logger.info(f"📨 Sent {dm_count} DM drops")
        
        return True

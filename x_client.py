"""
X API Client - Twitter/X API Integration
=========================================

Handles all X/Twitter API interactions using Tweepy.
"""

import tweepy
import logging
from typing import Dict, List, Optional
from datetime import datetime

from config import (
    X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, 
    X_ACCESS_TOKEN_SECRET, X_BEARER_TOKEN
)
from x_algorithm import UserProfile, Tweet

logger = logging.getLogger(__name__)


class XClient:
    """
    X/Twitter API client using Tweepy
    """
    
    def __init__(self):
        # Validate credentials
        if not all([X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_TOKEN_SECRET]):
            logger.warning("⚠️  X API credentials not configured")
            self.client = None
            self.api_v1 = None
            return
        
        try:
            # API v2 client
            self.client = tweepy.Client(
                bearer_token=X_BEARER_TOKEN,
                consumer_key=X_API_KEY,
                consumer_secret=X_API_SECRET,
                access_token=X_ACCESS_TOKEN,
                access_token_secret=X_ACCESS_TOKEN_SECRET,
                wait_on_rate_limit=True
            )
            
            # API v1.1 for media uploads
            auth = tweepy.OAuth1UserHandler(
                X_API_KEY, X_API_SECRET,
                X_ACCESS_TOKEN, X_ACCESS_TOKEN_SECRET
            )
            self.api_v1 = tweepy.API(auth)
            
            logger.info("✅ X API client initialized")
            
        except Exception as e:
            logger.error(f"❌ X API initialization failed: {e}")
            self.client = None
            self.api_v1 = None
    
    @property
    def is_connected(self) -> bool:
        """Check if client is connected"""
        return self.client is not None
    
    def get_me(self) -> Optional[UserProfile]:
        """Get authenticated user profile"""
        if not self.client:
            return None
        
        try:
            me = self.client.get_me(
                user_fields=['public_metrics', 'created_at', 'description', 'verified']
            )
            
            if me.data:
                return UserProfile(
                    user_id=str(me.data.id),
                    username=me.data.username,
                    followers=me.data.public_metrics['followers_count'],
                    following=me.data.public_metrics['following_count'],
                    tweets_count=me.data.public_metrics['tweet_count'],
                    account_created=me.data.created_at,
                    is_verified=getattr(me.data, 'verified', False),
                    bio=me.data.description or "",
                )
            
        except Exception as e:
            logger.error(f"Error getting user: {e}")
        
        return None
    
    def search_tweets(self, query: str, max_results: int = 10) -> List[Tweet]:
        """
        Search for recent tweets matching query
        """
        if not self.client:
            return []
        
        try:
            # Add filters to exclude retweets and replies
            full_query = f"{query} -is:retweet -is:reply lang:en"
            
            response = self.client.search_recent_tweets(
                query=full_query,
                max_results=min(max_results, 100),
                tweet_fields=['created_at', 'public_metrics', 'author_id'],
                user_fields=['username', 'public_metrics', 'created_at', 'description'],
                expansions=['author_id']
            )
            
            if not response.data:
                return []
            
            # Build user map
            users = {}
            if response.includes and 'users' in response.includes:
                for user in response.includes['users']:
                    users[user.id] = UserProfile(
                        user_id=str(user.id),
                        username=user.username,
                        followers=user.public_metrics['followers_count'],
                        following=user.public_metrics['following_count'],
                        tweets_count=user.public_metrics['tweet_count'],
                        account_created=getattr(user, 'created_at', None),
                        bio=getattr(user, 'description', '') or '',
                    )
            
            tweets = []
            for tweet in response.data:
                author = users.get(tweet.author_id, UserProfile(
                    user_id=str(tweet.author_id),
                    username='unknown'
                ))
                
                tweets.append(Tweet(
                    tweet_id=str(tweet.id),
                    author=author,
                    text=tweet.text,
                    created_at=tweet.created_at,
                    likes=tweet.public_metrics.get('like_count', 0),
                    retweets=tweet.public_metrics.get('retweet_count', 0),
                    replies=tweet.public_metrics.get('reply_count', 0),
                    quotes=tweet.public_metrics.get('quote_count', 0),
                ))
            
            return tweets
            
        except Exception as e:
            logger.error(f"Search error: {e}")
            return []
    
    def get_user_tweets(self, username: str, max_results: int = 10) -> List[Tweet]:
        """
        Get recent tweets from a specific user
        """
        if not self.client:
            return []
        
        try:
            # Get user ID
            user_response = self.client.get_user(
                username=username,
                user_fields=['public_metrics', 'created_at', 'description']
            )
            
            if not user_response.data:
                return []
            
            user = user_response.data
            author = UserProfile(
                user_id=str(user.id),
                username=user.username,
                followers=user.public_metrics['followers_count'],
                following=user.public_metrics['following_count'],
                tweets_count=user.public_metrics['tweet_count'],
                account_created=getattr(user, 'created_at', None),
                bio=getattr(user, 'description', '') or '',
            )
            
            # Get tweets
            tweets_response = self.client.get_users_tweets(
                id=user.id,
                max_results=min(max_results, 100),
                tweet_fields=['created_at', 'public_metrics'],
                exclude=['retweets', 'replies']
            )
            
            if not tweets_response.data:
                return []
            
            tweets = []
            for tweet in tweets_response.data:
                tweets.append(Tweet(
                    tweet_id=str(tweet.id),
                    author=author,
                    text=tweet.text,
                    created_at=tweet.created_at,
                    likes=tweet.public_metrics.get('like_count', 0),
                    retweets=tweet.public_metrics.get('retweet_count', 0),
                    replies=tweet.public_metrics.get('reply_count', 0),
                    quotes=tweet.public_metrics.get('quote_count', 0),
                ))
            
            return tweets
            
        except Exception as e:
            logger.error(f"User tweets error: {e}")
            return []
    
    def post_reply(self, tweet_id: str, text: str) -> Optional[str]:
        """
        Post a reply to a tweet
        Returns the reply tweet ID if successful
        """
        if not self.client:
            return None
        
        try:
            response = self.client.create_tweet(
                text=text,
                in_reply_to_tweet_id=tweet_id
            )
            
            if response.data:
                logger.info(f"✅ Posted reply: {response.data['id']}")
                return str(response.data['id'])
            
        except Exception as e:
            logger.error(f"Reply error: {e}")
            return None

    def post_tweet(self, text: str) -> Optional[str]:
        """
        Post a standalone tweet (for Threads/Articles)
        """
        if not self.client:
            return None
        
        try:
            response = self.client.create_tweet(text=text)
            
            if response.data:
                logger.info(f"✅ Posted tweet: {response.data['id']}")
                return str(response.data['id'])
                
        except Exception as e:
            logger.error(f"Post tweet error: {e}")
            return None
    
    def like_tweet(self, tweet_id: str) -> bool:
        """Like a tweet"""
        if not self.client:
            return False
        
        try:
            self.client.like(tweet_id)
            logger.info(f"✅ Liked tweet: {tweet_id}")
            return True
        except Exception as e:
            logger.error(f"Like error: {e}")
            return False
    
    def retweet(self, tweet_id: str) -> bool:
        """Retweet a tweet"""
        if not self.client:
            return False
        
        try:
            self.client.retweet(tweet_id)
            logger.info(f"✅ Retweeted: {tweet_id}")
            return True
        except Exception as e:
            logger.error(f"Retweet error: {e}")
            return False
    
    def follow_user(self, user_id: str) -> bool:
        """Follow a user"""
        if not self.client:
            return False
        
        try:
            self.client.follow_user(user_id)
            logger.info(f"✅ Followed user: {user_id}")
            return True
        except Exception as e:
            logger.error(f"Follow error: {e}")
            return False
    
    def get_tweet(self, tweet_id: str) -> Optional[Tweet]:
        """Get a specific tweet by ID"""
        if not self.client:
            return None
        
        try:
            response = self.client.get_tweet(
                tweet_id,
                tweet_fields=['created_at', 'public_metrics', 'author_id'],
                user_fields=['username', 'public_metrics', 'description'],
                expansions=['author_id']
            )
            
            if not response.data:
                return None
            
            tweet = response.data
            
            # Get author
            author = UserProfile(
                user_id=str(tweet.author_id),
                username='unknown'
            )
            
            if response.includes and 'users' in response.includes:
                user = response.includes['users'][0]
                author = UserProfile(
                    user_id=str(user.id),
                    username=user.username,
                    followers=user.public_metrics['followers_count'],
                    following=user.public_metrics['following_count'],
                    bio=getattr(user, 'description', '') or '',
                )
            
            return Tweet(
                tweet_id=str(tweet.id),
                author=author,
                text=tweet.text,
                created_at=tweet.created_at,
                likes=tweet.public_metrics.get('like_count', 0),
                retweets=tweet.public_metrics.get('retweet_count', 0),
                replies=tweet.public_metrics.get('reply_count', 0),
                quotes=tweet.public_metrics.get('quote_count', 0),
            )
            
        except Exception as e:
            logger.error(f"Get tweet error: {e}")
            return None


# ============================================================================
# EXPORTS
# ============================================================================

__all__ = ['XClient']





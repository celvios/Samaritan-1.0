"""
Data models and constants for the lead generation system
"""
from dataclasses import dataclass
from typing import Dict

# ============================================================================
# LEAD STAGES & SCORING
# ============================================================================

LEAD_STAGES = {
    'DISCOVERED': {
        'order': 1,
        'description': 'Found via search, not engaged yet',
        'action': 'Reply to their tweet',
        'auto_action': True,
    },
    'ENGAGED': {
        'order': 2,
        'description': 'They engaged with our reply',
        'action': 'Continue engagement (2-3 more replies)',
        'auto_action': True,
    },
    'QUALIFIED': {
        'order': 3,
        'description': '3+ engagements, high lead score',
        'action': 'Send personalized DM',
        'auto_action': True,
    },
    'DM_CONVERSATION': {
        'order': 4,
        'description': 'Active DM conversation',
        'action': 'Nurture with insights',
        'auto_action': False,  # Human reviews DM replies
    },
    'CALL_READY': {
        'order': 5,
        'description': 'Showing buying signals',
        'action': 'Offer discovery call',
        'auto_action': False,  # Human approves call offer
    },
    'CALL_BOOKED': {
        'order': 6,
        'description': 'Discovery call scheduled',
        'action': 'Send prep email, confirm',
        'auto_action': True,
    },
    'OPPORTUNITY': {
        'order': 7,
        'description': 'Call completed, qualified opportunity',
        'action': 'Send proposal',
        'auto_action': False,  # Human creates proposal
    },
    'PROPOSAL_SENT': {
        'order': 8,
        'description': 'Proposal delivered',
        'action': 'Follow up, negotiate',
        'auto_action': False,
    },
    'CLOSED_WON': {
        'order': 9,
        'description': 'Contract signed!',
        'action': 'Onboard and deliver',
        'auto_action': False,
    },
    'CLOSED_LOST': {
        'order': 10,
        'description': 'Not a fit or ghosted',
        'action': 'Archive, nurture for future',
        'auto_action': True,
    },
}

@dataclass
class LeadScore:
    """Lead scoring breakdown"""
    engagement_score: int = 0      # 0-40 points
    intent_score: int = 0          # 0-30 points
    authority_score: int = 0       # 0-20 points
    timing_score: int = 0          # 0-10 points
    
    @property
    def total(self) -> int:
        """Total score capped at 100"""
        total = self.engagement_score + self.intent_score + self.authority_score + self.timing_score
        return min(total, 100)  # Cap at 100
    
    @property
    def grade(self) -> str:
        """Grade based on total score"""
        total = self.total
        if total >= 80:
            return 'HOT'
        elif total >= 60:
            return 'WARM'
        elif total >= 40:
            return 'COLD'
        else:
            return 'UNQUALIFIED'


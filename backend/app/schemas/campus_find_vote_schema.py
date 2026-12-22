from pydantic import BaseModel


# Answer to marking or unmarking a review as helpful: the new total and whether the current student voted.
# It never lists who voted.
class HelpfulVoteResponse(BaseModel):
    helpful_count: int
    is_helpful_by_me: bool

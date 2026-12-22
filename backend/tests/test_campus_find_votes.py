"""Helpful votes and the most_helpful / trending feed. All data is fictional and rolled back after each test.

Published posts are inserted with the same fixture used by the Campus Finds tests (a fictional, already
Repeat-3 verified row). That only sets up test data; it does not bypass verification in the application.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError

from app.dependencies.campus_find import get_repeat_purchase_service
from app.main import app
from app.models import Campus, CampusFind, CampusFindVote, User
from app.repositories.campus_find_vote_repository import CampusFindVoteRepository
from tests.test_campus_finds import published_post, student

FINDS = "/api/v1/campus-finds"


# URL of the helpful endpoint of one review.
def helpful_url(find_id) -> str:
    return f"{FINDS}/{find_id}/helpful"


# Adds a pending (not yet Repeat-3 verified) review straight into the database.
def pending_post(db_session, user_id, campus_id, dish: str = "Pending Roll") -> CampusFind:
    post = CampusFind(
        user_id=user_id, campus_id=campus_id, purchase_fingerprint="e" * 64, restaurant_id="rest-1",
        restaurant_name="Fixture Kitchen", dish_name=dish, normalized_dish_name=dish.lower(), quantity=1,
        items=[{"dish_name": dish, "quantity": 1, "is_veg": True}], order_total_paise=20000, item_price_paise=9000,
        rating=4, review="Waiting", status="pending", verified_purchase=True, verified_purchase_count=1,
        required_purchase_count=3, repeat_purchase_verified=False, data_source="swiggy_live",
    )
    db_session.add(post)
    db_session.flush()
    return post


# Stores votes directly with a chosen age (used to build trending scenarios with old and recent votes).
def add_votes(db_session, post: CampusFind, voter_ids: list[uuid.UUID], days_ago: float = 0) -> None:
    created_at = datetime.now(timezone.utc) - timedelta(days=days_ago)
    for voter_id in voter_ids:
        db_session.add(CampusFindVote(campus_find_id=post.id, user_id=voter_id, created_at=created_at))
    db_session.flush()


# Number of vote rows stored for one review.
def stored_votes(db_session, post_id) -> int:
    query = select(func.count()).select_from(CampusFindVote).where(CampusFindVote.campus_find_id == post_id)
    return db_session.scalar(query)


# Dish names of one feed page, in order.
def feed_names(client, headers, **params) -> list[str]:
    return [p["dish_name"] for p in client.get(FINDS, params=params, headers=headers).json()["items"]]


# An author with one published post, and a classmate (same campus) who will vote.
@pytest.fixture()
def author_post_voter(client, campus, db_session):
    author_headers, author = student(client, campus)
    post = published_post(db_session, author, campus.id, "Helpful Roll", 9000)
    voter_headers, voter = student(client, campus)
    return author_headers, author, post, voter_headers, voter


# ---------- voting ----------


# 1, 11, 12: a classmate marks a published review helpful; counts and "is it mine" are right for each viewer.
def test_mark_helpful(client, db_session, author_post_voter) -> None:
    author_headers, _, post, voter_headers, _ = author_post_voter
    response = client.put(helpful_url(post.id), headers=voter_headers)
    assert response.status_code == 200
    assert response.json() == {"helpful_count": 1, "is_helpful_by_me": True}
    voter_view = client.get(f"{FINDS}/{post.id}", headers=voter_headers).json()
    assert (voter_view["helpful_count"], voter_view["is_helpful_by_me"]) == (1, True)
    author_view = client.get(f"{FINDS}/{post.id}", headers=author_headers).json()
    assert (author_view["helpful_count"], author_view["is_helpful_by_me"]) == (1, False)
    feed_item = client.get(FINDS, headers=voter_headers).json()["items"][0]
    assert (feed_item["helpful_count"], feed_item["is_helpful_by_me"]) == (1, True)
    mine = client.get(f"{FINDS}/me", headers=author_headers).json()["items"][0]
    assert (mine["helpful_count"], mine["is_helpful_by_me"]) == (1, False)
    assert stored_votes(db_session, post.id) == 1


# 2: the vote endpoints need the NSUT Bites login.
def test_authentication_required(client, author_post_voter) -> None:
    post = author_post_voter[2]
    assert client.put(helpful_url(post.id)).status_code == 401
    assert client.delete(helpful_url(post.id)).status_code == 401


# 3: repeating the PUT keeps exactly one vote; a helpful_count sent by the app is ignored.
def test_repeated_put_creates_one_vote(client, db_session, author_post_voter) -> None:
    _, _, post, voter_headers, _ = author_post_voter
    for _ in range(3):
        response = client.put(helpful_url(post.id), headers=voter_headers, json={"helpful_count": 99})
        assert response.json() == {"helpful_count": 1, "is_helpful_by_me": True}
    assert stored_votes(db_session, post.id) == 1


# 4: an author cannot vote for their own review.
def test_self_vote_rejected(client, db_session, author_post_voter) -> None:
    author_headers, _, post, _, _ = author_post_voter
    response = client.put(helpful_url(post.id), headers=author_headers)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "SELF_VOTE_NOT_ALLOWED"
    assert stored_votes(db_session, post.id) == 0


# 5: pending reviews cannot receive votes (hidden from classmates -> 404; the author gets "not published").
def test_pending_review_vote_rejected(client, campus, db_session) -> None:
    author_headers, author = student(client, campus)
    post = pending_post(db_session, author, campus.id)
    voter_headers, voter = student(client, campus)
    assert client.put(helpful_url(post.id), headers=voter_headers).status_code == 404
    own = client.put(helpful_url(post.id), headers=author_headers)
    assert own.status_code == 409 and own.json()["detail"]["code"] == "CAMPUS_FIND_NOT_PUBLISHED"
    # Even if the service checks were skipped, the insert statement itself refuses a pending review.
    assert CampusFindVoteRepository(db_session).add_if_eligible(post.id, voter, campus.id) is False
    assert stored_votes(db_session, post.id) == 0


# 6: students from another campus cannot vote (the post is not visible to them -> 404).
def test_cross_campus_vote_rejected(client, db_session, author_post_voter) -> None:
    post = author_post_voter[2]
    other_campus = Campus(name="Other Campus", slug=f"other-{uuid.uuid4().hex[:8]}", city="Delhi")
    db_session.add(other_campus)
    db_session.flush()
    outsider_headers, outsider = student(client, other_campus)
    assert client.put(helpful_url(post.id), headers=outsider_headers).status_code == 404
    assert client.delete(helpful_url(post.id), headers=outsider_headers).status_code == 404
    assert CampusFindVoteRepository(db_session).add_if_eligible(post.id, outsider, other_campus.id) is False
    assert stored_votes(db_session, post.id) == 0


# An unknown review id gives 404 for both endpoints.
def test_unknown_review_not_found(client, author_post_voter) -> None:
    voter_headers = author_post_voter[3]
    assert client.put(helpful_url(uuid.uuid4()), headers=voter_headers).status_code == 404
    assert client.delete(helpful_url(uuid.uuid4()), headers=voter_headers).status_code == 404


# ---------- removing votes ----------


# 7, 8: removing a vote works, and removing again (or without ever voting) is safe.
def test_remove_vote_and_repeat(client, db_session, author_post_voter) -> None:
    _, _, post, voter_headers, _ = author_post_voter
    assert client.delete(helpful_url(post.id), headers=voter_headers).json() == {"helpful_count": 0, "is_helpful_by_me": False}
    client.put(helpful_url(post.id), headers=voter_headers)
    for _ in range(2):
        response = client.delete(helpful_url(post.id), headers=voter_headers)
        assert response.status_code == 200
        assert response.json() == {"helpful_count": 0, "is_helpful_by_me": False}
    assert stored_votes(db_session, post.id) == 0


# 9, 10: several classmates can vote; removing your vote never removes anyone else's.
def test_remove_only_own_vote(client, campus, db_session, author_post_voter) -> None:
    _, _, post, voter_headers, _ = author_post_voter
    others = [student(client, campus)[0] for _ in range(2)]
    for headers in [voter_headers, *others]:
        client.put(helpful_url(post.id), headers=headers)
    assert stored_votes(db_session, post.id) == 3
    after = client.delete(helpful_url(post.id), headers=voter_headers).json()
    assert after == {"helpful_count": 2, "is_helpful_by_me": False}
    for headers in others:
        view = client.get(f"{FINDS}/{post.id}", headers=headers).json()
        assert (view["helpful_count"], view["is_helpful_by_me"]) == (2, True)


# ---------- sorting ----------


# 13: most_helpful sorts by total votes; equal counts fall back to newest first.
def test_most_helpful_sorting(client, campus, db_session) -> None:
    viewer_headers, author = student(client, campus)
    voters = [student(client, campus)[1] for _ in range(3)]
    one = published_post(db_session, author, campus.id, "One Vote", 9000, minutes_ago=30)
    three = published_post(db_session, author, campus.id, "Three Votes", 9000, minutes_ago=20)
    none_old = published_post(db_session, author, campus.id, "No Votes Old", 9000, minutes_ago=40)
    one_new = published_post(db_session, author, campus.id, "One Vote Newer", 9000, minutes_ago=10)
    add_votes(db_session, one, voters[:1])
    add_votes(db_session, three, voters)
    add_votes(db_session, one_new, voters[1:2])
    assert feed_names(client, viewer_headers, sort="most_helpful") == ["Three Votes", "One Vote Newer", "One Vote", "No Votes Old"]
    counts = [p["helpful_count"] for p in client.get(FINDS, params={"sort": "most_helpful"}, headers=viewer_headers).json()["items"]]
    assert counts == [3, 1, 1, 0] and none_old is not None


# 14, 15: trending counts only the last 7 days; older votes still count in helpful_count and most_helpful.
def test_trending_uses_last_seven_days(client, campus, db_session) -> None:
    viewer_headers, author = student(client, campus)
    voters = [student(client, campus)[1] for _ in range(3)]
    old_favourite = published_post(db_session, author, campus.id, "Old Favourite", 9000, minutes_ago=30)
    rising = published_post(db_session, author, campus.id, "Rising Star", 9000, minutes_ago=20)
    quiet = published_post(db_session, author, campus.id, "Quiet Roll", 9000, minutes_ago=10)
    add_votes(db_session, old_favourite, voters, days_ago=8)  # 3 votes, all older than 7 days
    add_votes(db_session, rising, voters[:1], days_ago=6.9)  # 1 vote inside the window
    assert feed_names(client, viewer_headers, sort="trending") == ["Rising Star", "Quiet Roll", "Old Favourite"]
    assert feed_names(client, viewer_headers, sort="most_helpful") == ["Old Favourite", "Rising Star", "Quiet Roll"]
    items = {p["dish_name"]: p["helpful_count"] for p in client.get(FINDS, params={"sort": "trending"}, headers=viewer_headers).json()["items"]}
    assert items == {"Old Favourite": 3, "Rising Star": 1, "Quiet Roll": 0}
    assert quiet is not None


# 16: the new sorts still respect budget, rating and search filters.
def test_sorting_with_filters(client, campus, db_session) -> None:
    viewer_headers, author = student(client, campus)
    voters = [student(client, campus)[1] for _ in range(2)]
    pricey = published_post(db_session, author, campus.id, "Pricey Popular", 30000, rating=5, minutes_ago=30)
    cheap = published_post(db_session, author, campus.id, "Cheap Liked", 8000, rating=4, minutes_ago=20)
    published_post(db_session, author, campus.id, "Cheap Low Rated", 7000, rating=2, minutes_ago=10)
    add_votes(db_session, pricey, voters)
    add_votes(db_session, cheap, voters[:1])
    for sort in ("most_helpful", "trending"):
        assert feed_names(client, viewer_headers, sort=sort, max_price_paise=10000) == ["Cheap Liked", "Cheap Low Rated"]
        assert feed_names(client, viewer_headers, sort=sort, max_price_paise=10000, min_rating=3) == ["Cheap Liked"]
        assert feed_names(client, viewer_headers, sort=sort, query="popular") == ["Pricey Popular"]
    for sort in ("latest", "price_low_to_high", "rating_high_to_low"):  # old sorts still accepted
        assert client.get(FINDS, params={"sort": sort}, headers=viewer_headers).status_code == 200


# 17: paging through most_helpful and trending returns every post exactly once, in a fixed order.
@pytest.mark.parametrize("sort", ["most_helpful", "trending"])
def test_pagination_stays_correct(client, campus, db_session, sort) -> None:
    viewer_headers, author = student(client, campus)
    voters = [student(client, campus)[1] for _ in range(2)]
    posts = [published_post(db_session, author, campus.id, f"Dish {n}", 9000, minutes_ago=0) for n in range(5)]
    add_votes(db_session, posts[3], voters)
    add_votes(db_session, posts[1], voters[:1])
    full = feed_names(client, viewer_headers, sort=sort, limit=50)
    pages = [client.get(FINDS, params={"sort": sort, "limit": 2, "offset": offset}, headers=viewer_headers).json()
             for offset in (0, 2, 4)]
    assert [name for page in pages for name in (p["dish_name"] for p in page["items"])] == full
    assert len(set(full)) == 5 and full[:2] == ["Dish 3", "Dish 1"]
    assert all(page["total"] == 5 for page in pages)


# The feed sends the same number of SQL statements for 2 posts as for 6 (votes are counted in one query, no N+1).
@pytest.mark.parametrize("sort", ["most_helpful", "trending", "latest"])
def test_feed_has_no_extra_query_per_post(client, campus, db_session, sort) -> None:
    viewer_headers, author = student(client, campus)
    voter = student(client, campus)[1]
    statements: list[str] = []

    # Records every SQL statement sent on the test connection.
    def record(conn, cursor, statement, parameters, context, executemany) -> None:
        statements.append(statement)

    # Counts the statements of one feed request.
    def statements_for_feed() -> int:
        statements.clear()
        event.listen(db_session.connection(), "before_cursor_execute", record)
        try:
            assert client.get(FINDS, params={"sort": sort}, headers=viewer_headers).status_code == 200
        finally:
            event.remove(db_session.connection(), "before_cursor_execute", record)
        return len(statements)

    for n in range(2):
        add_votes(db_session, published_post(db_session, author, campus.id, f"First {n}", 9000), [voter])
    with_two_posts = statements_for_feed()
    for n in range(4):
        add_votes(db_session, published_post(db_session, author, campus.id, f"More {n}", 9000), [voter])
    assert statements_for_feed() == with_two_posts


# ---------- safety ----------


# 18: the database itself refuses a second vote by the same student, and the "insert if missing"
# statement used by the API adds nothing the second time (this is what makes simultaneous PUTs safe).
def test_duplicate_votes_blocked_by_database(client, campus, db_session, author_post_voter) -> None:
    post, voter = author_post_voter[2], author_post_voter[4]
    repository = CampusFindVoteRepository(db_session)
    assert repository.add_if_eligible(post.id, voter, campus.id) is True
    assert repository.add_if_eligible(post.id, voter, campus.id) is False
    assert stored_votes(db_session, post.id) == 1
    db_session.add(CampusFindVote(campus_find_id=post.id, user_id=voter))
    with pytest.raises(IntegrityError) as error:
        db_session.flush()
    assert "uq_campus_find_votes_find_user" in str(error.value)
    db_session.rollback()


# 19: deleting a review deletes its votes automatically (ON DELETE CASCADE).
def test_deleting_review_deletes_votes(client, db_session, author_post_voter) -> None:
    author_headers, _, post, voter_headers, _ = author_post_voter
    client.put(helpful_url(post.id), headers=voter_headers)
    assert stored_votes(db_session, post.id) == 1
    assert client.delete(f"{FINDS}/{post.id}", headers=author_headers).status_code == 204
    assert stored_votes(db_session, post.id) == 0


# Deleting a student deletes their votes too (ON DELETE CASCADE).
def test_deleting_student_deletes_their_votes(client, db_session, author_post_voter) -> None:
    _, _, post, voter_headers, voter = author_post_voter
    client.put(helpful_url(post.id), headers=voter_headers)
    db_session.delete(db_session.get(User, voter))
    db_session.flush()
    assert stored_votes(db_session, post.id) == 0


# 20: no voter identity (user id, email, vote id) appears anywhere; vote answers have only the two fields.
def test_no_voter_information_exposed(client, db_session, author_post_voter) -> None:
    author_headers, _, post, voter_headers, voter = author_post_voter
    vote_response = client.put(helpful_url(post.id), headers=voter_headers)
    assert set(vote_response.json()) == {"helpful_count", "is_helpful_by_me"}
    voter_email = db_session.scalar(select(User.email).where(User.id == voter))
    vote_id = db_session.scalar(select(CampusFindVote.id).where(CampusFindVote.campus_find_id == post.id))
    texts = [vote_response.text, client.get(FINDS, headers=author_headers).text,
             client.get(f"{FINDS}/{post.id}", headers=author_headers).text,
             client.get(f"{FINDS}/me", headers=author_headers).text,
             client.delete(helpful_url(post.id), headers=voter_headers).text]
    for text in texts:
        for private_value in (str(voter), voter_email, str(vote_id), "voter", "user_id"):
            assert private_value not in text


# Pending reviews always show 0 votes, even if a vote row were somehow stored for one.
def test_pending_review_shows_zero_votes(client, campus, db_session) -> None:
    author_headers, author = student(client, campus)
    post = pending_post(db_session, author, campus.id)
    add_votes(db_session, post, [student(client, campus)[1]])  # forced directly, bypassing the API
    mine = client.get(f"{FINDS}/me", headers=author_headers).json()["items"][0]
    assert (mine["status"], mine["helpful_count"], mine["is_helpful_by_me"]) == ("pending", 0, False)
    assert client.get(f"{FINDS}/{post.id}", headers=author_headers).json()["helpful_count"] == 0


# helpful_count cannot be set by the app: editing a review with it is rejected.
def test_helpful_count_not_accepted_from_client(client, author_post_voter) -> None:
    author_headers, _, post, _, _ = author_post_voter
    response = client.patch(f"{FINDS}/{post.id}", json={"helpful_count": 50}, headers=author_headers)
    assert response.status_code == 422


# Voting never builds a Swiggy service, so it works with no Swiggy connection at all.
def test_voting_does_not_use_swiggy(client, author_post_voter) -> None:
    _, _, post, voter_headers, _ = author_post_voter

    # Fails the test if anything tries to build the Swiggy-backed service.
    def no_swiggy_allowed():
        raise AssertionError("helpful votes must not use Swiggy")

    app.dependency_overrides[get_repeat_purchase_service] = no_swiggy_allowed
    assert client.put(helpful_url(post.id), headers=voter_headers).status_code == 200
    assert client.delete(helpful_url(post.id), headers=voter_headers).status_code == 200

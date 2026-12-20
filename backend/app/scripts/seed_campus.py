from app.core.database import SessionLocal
from app.models.campus import Campus
from app.repositories.campus_repository import CampusRepository


# Inserts the NSUT campus if it is missing; an existing campus is left untouched.
def seed_nsut_campus() -> str:
    with SessionLocal() as db:
        repository = CampusRepository(db)
        if repository.get_by_slug("nsut") is not None:
            return "NSUT campus already exists; nothing changed."
        repository.create(
            Campus(
                name="Netaji Subhas University of Technology",
                slug="nsut",
                city="Delhi",
                timezone="Asia/Kolkata",
                is_active=True,
            )
        )
        db.commit()
        return "NSUT campus created."


if __name__ == "__main__":
    print(seed_nsut_campus())

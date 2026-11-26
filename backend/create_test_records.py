
from app.core.database import SessionLocal
from app.models import Profile, Founder, Company

db = SessionLocal()

try:
    profile = Profile(
        name="Priya Mehta",
        email="priya.test@example.com",
        phone="+919876543211",
        location="Hyderabad",
        bio="Temporary founder record for multiple-entity testing."
    )

    db.add(profile)
    db.flush()

    founder = Founder(
        profile_id=profile.id,
        role="Co-Founder",
        experience_years=5,
        education="B.Tech in Computer Science"
    )

    company = Company(
        name="TechNova Innovations",
        website="https://technova.example.com",
        industry="Artificial Intelligence",
        business_model="B2B SaaS",
        description="Temporary company record for multiple-entity testing.",
        stage="Seed",
        location="Hyderabad"
    )

    db.add(founder)
    db.add(company)
    db.commit()

    print("TEST RECORDS CREATED")
    print(f"Founder ID: {founder.id}")
    print(f"Profile ID: {profile.id}")
    print(f"Founder Name: {profile.name}")
    print(f"Company ID: {company.id}")
    print(f"Company Name: {company.name}")

except Exception:
    db.rollback()
    raise

finally:
    db.close()

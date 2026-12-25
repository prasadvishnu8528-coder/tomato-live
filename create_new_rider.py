import asyncio
from getpass import getpass

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.security import hash_password
from app.models.user import User
from app.models.rider import Rider
from app.models.enums import Role


async def main():
    email = "vishnu.rider2@example.com"
    password = getpass("Enter new rider password: ")
    full_name = "Vishnu Rider 2"

    if len(password) < 8:
        print("Password must be at least 8 characters.")
        return

    settings = get_settings()
    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    try:
        async with session_factory() as session:
            result = await session.execute(
                select(User).where(User.email == email)
            )

            if result.scalar_one_or_none():
                print("This email already exists.")
                return

            user = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                role=Role.RIDER,
            )

            session.add(user)
            await session.flush()

            rider = Rider(user_id=user.id)
            session.add(rider)

            await session.commit()

            print("New rider created successfully!")
            print("Email:", email)
            print("User ID:", user.id)
            print("Rider ID:", rider.id)

    finally:
        await engine.dispose()


asyncio.run(main())
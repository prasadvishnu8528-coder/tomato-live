import asyncio
from getpass import getpass

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.security import hash_password
from app.models.enums import Role
from app.models.user import User


async def main():
    email = input("Restaurant owner email: ").strip().lower()
    full_name = input("Restaurant owner name: ").strip()
    password = getpass("Create password: ")

    if not email or not full_name or len(password) < 8:
        print("Invalid details. Password must be at least 8 characters.")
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
                print("This email already exists. No account created.")
                return

            user = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                role=Role.RESTAURANT,
            )

            session.add(user)
            await session.commit()

            print("Restaurant owner account created successfully!")
            print("Email:", email)
            print("Role: restaurant")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
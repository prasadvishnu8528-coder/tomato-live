import asyncio
from getpass import getpass

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.security import hash_password
from app.models.user import User


async def main():
    email = input("Restaurant owner email: ").strip().lower()
    password = getpass("New password: ")
    confirm = getpass("Confirm new password: ")

    if len(password) < 8:
        print("Password must be at least 8 characters.")
        return

    if password != confirm:
        print("Passwords do not match.")
        return

    settings = get_settings()
    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    try:
        async with session_factory() as session:
            result = await session.execute(
                select(User).where(User.email == email)
            )
            user = result.scalar_one_or_none()

            if user is None:
                print("Account not found.")
                return

            if user.role.value != "restaurant":
                print("This account is not a restaurant account.")
                return

            user.password_hash = hash_password(password)
            await session.commit()

            print("Restaurant password reset successfully!")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
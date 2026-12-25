
import time
import requests

BASE_URL = "http://127.0.0.1:8000"

# Rider login details
EMAIL = "vishnu.rider2@example.com"
PASSWORD = "vishnu@1234"

# Rider location
LATITUDE = 28.6692
LONGITUDE = 77.4538


def main():
    # Login
    response = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
    )
    response.raise_for_status()

    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    print("Rider simulator started!")

    while True:
        response = requests.put(
            f"{BASE_URL}/api/riders/location",
            json={
                "latitude": LATITUDE,
                "longitude": LONGITUDE,
            },
            headers=headers,
        )

        print(response.status_code, response.json())

        time.sleep(30)


if __name__ == "__main__":
    main()

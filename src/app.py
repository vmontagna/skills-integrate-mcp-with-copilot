"""
High School Management System API

A simple FastAPI application that allows students to view and sign up
for extracurricular activities at Mergington High School.
"""

import base64
import hashlib
import hmac
import os
import secrets
import time
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from pathlib import Path

app = FastAPI(title="Mergington High School API",
              description="API for viewing and signing up for extracurricular activities")

TOKEN_TTL_SECONDS = 60 * 60 * 8
TOKEN_SECRET = os.getenv("AUTH_SECRET", secrets.token_hex(32)).encode()


class AuthRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)
    name: str | None = None


class RoleUpdate(BaseModel):
    role: str


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    derived_key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 120_000)
    return f"{salt.hex()}${derived_key.hex()}"


def verify_password(password: str, encoded_password: str) -> bool:
    salt_hex, expected_hash = encoded_password.split("$", 1)
    actual_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt_hex), 120_000
    ).hex()
    return hmac.compare_digest(actual_hash, expected_hash)


def create_token(email: str, role: str) -> str:
    expires_at = int(time.time()) + TOKEN_TTL_SECONDS
    payload = f"{email}|{role}|{expires_at}".encode()
    signature = hmac.new(TOKEN_SECRET, payload, hashlib.sha256).digest()
    encoded_payload = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    encoded_signature = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return f"{encoded_payload}.{encoded_signature}"


def decode_token(token: str) -> dict[str, str]:
    try:
        encoded_payload, encoded_signature = token.split(".", 1)
        payload = base64.urlsafe_b64decode(encoded_payload + "==")
        expected_signature = hmac.new(TOKEN_SECRET, payload, hashlib.sha256).digest()
        provided_signature = base64.urlsafe_b64decode(encoded_signature + "==")
        if not hmac.compare_digest(provided_signature, expected_signature):
            raise ValueError("Invalid signature")

        email, role, expires_at = payload.decode().split("|", 2)
        if int(expires_at) <= int(time.time()):
            raise ValueError("Token expired")
        if email not in users or users[email]["role"] != role:
            raise ValueError("User is no longer valid")
        return {"email": email, "role": role}
    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return decode_token(authorization[7:])


CurrentUser = Annotated[dict[str, str], Depends(get_current_user)]


def require_activity_manager(user: dict[str, str], activity: dict) -> None:
    if user["role"] == "admin":
        return
    if user["role"] != "organizer" or activity.get("owner_email") != user["email"]:
        raise HTTPException(status_code=403, detail="Only the activity owner or an admin can manage this activity")

# Mount the static files directory
current_dir = Path(__file__).parent
app.mount("/static", StaticFiles(directory=os.path.join(Path(__file__).parent,
          "static")), name="static")

# In-memory activity database
activities = {
    "Chess Club": {
        "description": "Learn strategies and compete in chess tournaments",
        "schedule": "Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 12,
        "participants": ["michael@mergington.edu", "daniel@mergington.edu"]
    },
    "Programming Class": {
        "description": "Learn programming fundamentals and build software projects",
        "schedule": "Tuesdays and Thursdays, 3:30 PM - 4:30 PM",
        "max_participants": 20,
        "participants": ["emma@mergington.edu", "sophia@mergington.edu"]
    },
    "Gym Class": {
        "description": "Physical education and sports activities",
        "schedule": "Mondays, Wednesdays, Fridays, 2:00 PM - 3:00 PM",
        "max_participants": 30,
        "participants": ["john@mergington.edu", "olivia@mergington.edu"]
    },
    "Soccer Team": {
        "description": "Join the school soccer team and compete in matches",
        "schedule": "Tuesdays and Thursdays, 4:00 PM - 5:30 PM",
        "max_participants": 22,
        "participants": ["liam@mergington.edu", "noah@mergington.edu"]
    },
    "Basketball Team": {
        "description": "Practice and play basketball with the school team",
        "schedule": "Wednesdays and Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["ava@mergington.edu", "mia@mergington.edu"]
    },
    "Art Club": {
        "description": "Explore your creativity through painting and drawing",
        "schedule": "Thursdays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["amelia@mergington.edu", "harper@mergington.edu"]
    },
    "Drama Club": {
        "description": "Act, direct, and produce plays and performances",
        "schedule": "Mondays and Wednesdays, 4:00 PM - 5:30 PM",
        "max_participants": 20,
        "participants": ["ella@mergington.edu", "scarlett@mergington.edu"]
    },
    "Math Club": {
        "description": "Solve challenging problems and participate in math competitions",
        "schedule": "Tuesdays, 3:30 PM - 4:30 PM",
        "max_participants": 10,
        "participants": ["james@mergington.edu", "benjamin@mergington.edu"]
    },
    "Debate Team": {
        "description": "Develop public speaking and argumentation skills",
        "schedule": "Fridays, 4:00 PM - 5:30 PM",
        "max_participants": 12,
        "participants": ["charlotte@mergington.edu", "henry@mergington.edu"]
    }
}

# Authentication is intentionally in memory until the persistence issue is implemented.
users = {}
organizer_email = os.getenv("ORGANIZER_EMAIL", "teacher@mergington.edu").strip().lower()
for activity in activities.values():
    activity["owner_email"] = organizer_email


def bootstrap_user(environment_prefix: str, default_email: str, role: str) -> None:
    email = os.getenv(f"{environment_prefix}_EMAIL", default_email).strip().lower()
    password = os.getenv(f"{environment_prefix}_PASSWORD")
    if password:
        users[email] = {
            "email": email,
            "name": role.title(),
            "password_hash": hash_password(password),
            "role": role,
        }


bootstrap_user("ORGANIZER", organizer_email, "organizer")
bootstrap_user("ADMIN", "admin@mergington.edu", "admin")


@app.post("/auth/register")
def register(request: AuthRequest):
    email = request.email.strip().lower()
    if email in users:
        raise HTTPException(status_code=409, detail="A user with this email already exists")

    users[email] = {
        "email": email,
        "name": request.name.strip() if request.name else email.split("@")[0],
        "password_hash": hash_password(request.password),
        "role": "student",
    }
    return {
        "message": "Account created",
        "token": create_token(email, "student"),
        "user": {"email": email, "name": users[email]["name"], "role": "student"},
    }


@app.post("/auth/login")
def login(request: AuthRequest):
    email = request.email.strip().lower()
    user = users.get(email)
    if not user or not verify_password(request.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    return {
        "token": create_token(email, user["role"]),
        "user": {"email": email, "name": user["name"], "role": user["role"]},
    }


@app.get("/auth/me")
def current_user(user: CurrentUser):
    account = users[user["email"]]
    return {"email": account["email"], "name": account["name"], "role": account["role"]}


@app.patch("/auth/users/{email}/role")
def update_role(email: str, request: RoleUpdate, user: CurrentUser):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only admins can change user roles")
    target_email = email.strip().lower()
    if target_email not in users:
        raise HTTPException(status_code=404, detail="User not found")
    if request.role not in {"student", "organizer", "admin"}:
        raise HTTPException(status_code=400, detail="Role must be student, organizer, or admin")

    users[target_email]["role"] = request.role
    return {"message": "Role updated", "email": target_email, "role": request.role}


@app.get("/")
def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/activities")
def get_activities():
    return activities


@app.post("/activities/{activity_name}/signup")
def signup_for_activity(activity_name: str, user: CurrentUser, email: str | None = None):
    """Sign up a student for an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    if user["role"] == "student":
        if email and email.strip().lower() != user["email"]:
            raise HTTPException(status_code=403, detail="Students can only manage their own registration")
        email = user["email"]
    else:
        require_activity_manager(user, activity)
        email = (email or user["email"]).strip().lower()

    if len(activity["participants"]) >= activity["max_participants"]:
        raise HTTPException(status_code=409, detail="This activity is full")

    # Validate student is not already signed up
    if email in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is already signed up"
        )

    # Add student
    activity["participants"].append(email)
    return {"message": f"Signed up {email} for {activity_name}"}


@app.delete("/activities/{activity_name}/unregister")
def unregister_from_activity(activity_name: str, user: CurrentUser, email: str | None = None):
    """Unregister a student from an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    if user["role"] == "student":
        if email and email.strip().lower() != user["email"]:
            raise HTTPException(status_code=403, detail="Students can only manage their own registration")
        email = user["email"]
    else:
        require_activity_manager(user, activity)
        email = (email or user["email"]).strip().lower()

    # Validate student is signed up
    if email not in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is not signed up for this activity"
        )

    # Remove student
    activity["participants"].remove(email)
    return {"message": f"Unregistered {email} from {activity_name}"}

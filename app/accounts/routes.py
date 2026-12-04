"""Sign-up, login and logout pages (US-1.1, US-1.2; frontend-components section 2)."""

import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.accounts.forms import SignUpForm
from app.accounts.models import User
from app.accounts.rules import MSG_LOGIN_FAILED, safe_next
from app.accounts.services import AccountService
from app.clock import Clock
from app.config import Settings
from app.db import get_session
from app.errors import ValidationFailed
from app.forms import parse_form
from app.web.deps import (
    form_data,
    get_clock,
    get_current_user,
    get_settings_dep,
    login_user,
    logout_user,
)
from app.web.htmx import redirect, render

router = APIRouter()
log = logging.getLogger(__name__)


def _signup_page(request: Request, values: dict, errors: dict, status: int = 200) -> Response:
    return render(
        request,
        "signup.html",
        {"values": values, "errors": errors},
        partial="partials/signup_form.html",
        status_code=status,
    )


@router.get("/signup")
def signup_page(request: Request, user: User | None = Depends(get_current_user)) -> Response:
    if user is not None:
        return redirect(request, "/courses")
    return _signup_page(request, {}, {})


@router.post("/signup")
def signup(
    request: Request,
    data: dict[str, str] = Depends(form_data),
    user: User | None = Depends(get_current_user),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
    settings: Settings = Depends(get_settings_dep),
) -> Response:
    if user is not None:
        return redirect(request, "/courses")
    kept = {k: data.get(k, "") for k in ("email", "display_name")}  # never the password
    try:
        form = parse_form(SignUpForm, data)
        new_user = AccountService(session, clock, settings.bcrypt_rounds).sign_up(form)
    except ValidationFailed as exc:
        return _signup_page(request, kept, exc.errors, status=422)
    login_user(request, new_user, clock.now())
    return redirect(request, "/courses")


def _login_page(request: Request, email: str, next_url: str, error: str | None,
                status: int = 200) -> Response:
    return render(
        request,
        "login.html",
        {"values": {"email": email}, "next": next_url, "error": error},
        partial="partials/login_form.html",
        status_code=status,
    )


@router.get("/login")
def login_page(request: Request, next: str = "", user: User | None = Depends(get_current_user)):
    if user is not None:
        return redirect(request, "/courses")
    return _login_page(request, "", safe_next(next) if next else "", None)


@router.post("/login")
def login(
    request: Request,
    data: dict[str, str] = Depends(form_data),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
    settings: Settings = Depends(get_settings_dep),
) -> Response:
    email, password = data.get("email", ""), data.get("password", "")
    next_url = safe_next(data.get("next") or None)
    found = AccountService(session, clock, settings.bcrypt_rounds).authenticate(email, password)
    if found is None:
        # One message for every failure; the email is kept, the password cleared (BR-2.6).
        return _login_page(request, email, data.get("next", ""), MSG_LOGIN_FAILED, status=422)
    login_user(request, found, clock.now())
    return redirect(request, next_url)


@router.post("/logout")
def logout(request: Request, user: User | None = Depends(get_current_user)) -> Response:
    if user is not None:
        log.info("Logout: user %s", user.id)
    logout_user(request)
    return redirect(request, "/login")

import time
import uuid
from typing import Any, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.database import get_db
from app.models import Booking, Movie, Screen, Showtime, Ticket, User
from app.routers.auth import oauth2_scheme


router = APIRouter()

# In-memory seat holds: (showtime_id, row, col) -> (user_id, expires_at)
seat_holds: dict[tuple[int, int, int], tuple[int, float]] = {}
HOLD_TTL_SECONDS = 300


def get_hold(showtime_id: int, row: int, col: int) -> int | None:
    entry = seat_holds.get((showtime_id, row, col))
    if entry is None:
        return None
    holder_id, expires_at = entry
    if expires_at <= time.monotonic():
        seat_holds.pop((showtime_id, row, col), None)
        return None
    return holder_id


def active_holds_for_showtime(showtime_id: int) -> list[tuple[int, int]]:
    now = time.monotonic()
    expired = [key for key, (_, exp) in seat_holds.items() if exp <= now]
    for key in expired:
        seat_holds.pop(key, None)
    return [(row, col) for (st_id, row, col) in seat_holds if st_id == showtime_id]


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
):
    try:
        payload = security.jwt.decode(
            token,
            security.settings.SECRET_KEY,
            algorithms=[security.settings.ALGORITHM],
        )
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc

    result = await db.execute(select(User).where(User.id == int(user_id)))
    user = result.scalars().first()
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return user


class LockRequest(BaseModel):
    showtime_id: int
    row: int = Field(ge=0)
    col: int = Field(ge=0)


class BookingRequest(BaseModel):
    showtime_id: int
    seats: List[List[int]] = Field(min_length=1, max_length=6)


def normalize_seat_type(value: Any) -> str:
    if isinstance(value, str):
        return value
    return {0: "gap", 1: "standard", 2: "vip"}.get(value, "standard")


def seat_is_selectable(screen: Screen, row: int, col: int) -> bool:
    layout = screen.seat_configuration or []
    if row >= len(layout) or col >= len(layout[row]):
        return False
    return normalize_seat_type(layout[row][col]) not in {"gap", "blocked"}


async def seat_is_booked(db: AsyncSession, showtime_id: int, row: int, col: int) -> bool:
    result = await db.execute(
        select(Ticket.id)
        .join(Booking, Booking.id == Ticket.booking_id)
        .where(
            Booking.showtime_id == showtime_id,
            Booking.status != "CANCELLED",
            Ticket.seat_row == row,
            Ticket.seat_col == col,
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


@router.get("/showtime/{showtime_id}", response_model=Any)
async def get_showtime_details(showtime_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Showtime, Screen, Movie)
        .join(Screen, Screen.id == Showtime.screen_id)
        .join(Movie, Movie.id == Showtime.movie_id)
        .where(Showtime.id == showtime_id)
    )
    row = result.first()
    if row is None:
        raise HTTPException(status_code=404, detail="Showtime not found")
    showtime, screen, movie = row

    ticket_result = await db.execute(
        select(Ticket)
        .join(Booking, Booking.id == Ticket.booking_id)
        .where(Booking.showtime_id == showtime_id, Booking.status != "CANCELLED")
    )
    booked_seats = [f"{ticket.seat_row}-{ticket.seat_col}" for ticket in ticket_result.scalars().all()]
    locked_seats = [f"{row}-{col}" for row, col in active_holds_for_showtime(showtime_id)]
    layout = screen.seat_configuration or []
    total_seats = sum(
        1
        for layout_row in layout
        for seat in layout_row
        if normalize_seat_type(seat) not in {"gap", "blocked"}
    )
    unavailable = set(booked_seats) | set(locked_seats)

    return {
        "id": showtime.id,
        "movie_id": movie.id,
        "movie_title": movie.title,
        "poster_url": movie.poster_url,
        "price": showtime.price,
        "start_time": showtime.start_time,
        "end_time": showtime.end_time,
        "screen_name": screen.name,
        "seat_configuration": layout,
        "booked_seats": booked_seats,
        "locked_seats": locked_seats,
        "total_seats": total_seats,
        "available_seats": max(0, total_seats - len(unavailable)),
    }


@router.post("/lock")
async def lock_seat(
    request: LockRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    showtime = await db.get(Showtime, request.showtime_id)
    if showtime is None:
        raise HTTPException(status_code=404, detail="Showtime not found")
    screen = await db.get(Screen, showtime.screen_id)
    if screen is None or not seat_is_selectable(screen, request.row, request.col):
        raise HTTPException(status_code=422, detail="Invalid seat")
    if await seat_is_booked(db, request.showtime_id, request.row, request.col):
        raise HTTPException(status_code=409, detail="Seat is already sold")

    holder = get_hold(request.showtime_id, request.row, request.col)
    if holder is None:
        seat_holds[(request.showtime_id, request.row, request.col)] = (user.id, time.monotonic() + HOLD_TTL_SECONDS)
        return {"status": "locked", "expires_in": HOLD_TTL_SECONDS}
    if holder == user.id:
        return {"status": "locked", "expires_in": HOLD_TTL_SECONDS}
    raise HTTPException(status_code=409, detail="Seat is being held by another customer")


@router.post("/release")
async def release_seat(request: LockRequest, user: User = Depends(get_current_user)):
    if get_hold(request.showtime_id, request.row, request.col) == user.id:
        seat_holds.pop((request.showtime_id, request.row, request.col), None)
    return {"status": "released"}


@router.post("/book", response_model=Any)
async def create_booking(
    request: BookingRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    showtime = await db.get(Showtime, request.showtime_id)
    if showtime is None:
        raise HTTPException(status_code=404, detail="Showtime not found")
    screen = await db.get(Screen, showtime.screen_id)
    seats = [tuple(seat) for seat in request.seats if len(seat) == 2]
    if len(seats) != len(request.seats) or len(set(seats)) != len(seats):
        raise HTTPException(status_code=422, detail="Invalid or duplicate seats")

    for row, col in seats:
        if screen is None or not seat_is_selectable(screen, row, col):
            raise HTTPException(status_code=422, detail=f"Seat {row}-{col} is invalid")
        if await seat_is_booked(db, request.showtime_id, row, col):
            raise HTTPException(status_code=409, detail=f"Seat {row}-{col} is already sold")
        if get_hold(request.showtime_id, row, col) != user.id:
            raise HTTPException(status_code=409, detail=f"Seat {row}-{col} hold expired; select it again")

    booking = Booking(
        user_id=user.id,
        showtime_id=request.showtime_id,
        total_price=showtime.price * len(seats),
        status="CONFIRMED",
        booking_reference=str(uuid.uuid4())[:8].upper(),
    )
    db.add(booking)
    await db.flush()
    for row, col in seats:
        db.add(Ticket(
            booking_id=booking.id,
            seat_row=row,
            seat_col=col,
            seat_label=f"{chr(65 + row)}{col + 1}",
        ))
    await db.commit()

    for row, col in seats:
        seat_holds.pop((request.showtime_id, row, col), None)
    return {"status": "confirmed", "booking_id": booking.id, "reference": booking.booking_reference}


@router.get("/reference/{reference}")
async def get_booking_by_reference(
    reference: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Booking).where(Booking.booking_reference == reference, Booking.user_id == user.id)
    )
    booking = result.scalars().first()
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    return {
        "order_id": booking.booking_reference,
        "booking_reference": booking.booking_reference,
        "status": "PAID" if booking.status == "CONFIRMED" else booking.status,
        "amount": booking.total_price,
        "payment_method": "Local Checkout",
        "status_message": "",
    }

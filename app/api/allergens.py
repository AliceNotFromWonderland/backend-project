from typing import Annotated
from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from schemas.allergen import AllergenRead, AllergenCreate
from models import db_helper, Allergen
from config import settings

router = APIRouter(
    tags=["Allergens"],
    prefix=settings.url.allergens,
)

# ----- Вспомогательная функция для получения объекта или 404 -----
async def get_or_404(session: AsyncSession, id: int):
    obj = await session.get(Allergen, id)
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Allergen with id {id} not found"
        )
    return obj

# ----- Эндпоинты -----
@router.get("", response_model=list[AllergenRead])
async def index(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
):
    """Получить список всех аллергенов"""
    stmt = select(Allergen).order_by(Allergen.id)
    allergens = await session.scalars(stmt)
    return allergens.all()

@router.post("", response_model=AllergenRead, status_code=status.HTTP_201_CREATED)
async def store(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    allergen_create: AllergenCreate,
):
    """Создать новый аллерген"""
    # Проверка уникальности
    stmt = select(Allergen).where(Allergen.name == allergen_create.name)
    existing = await session.scalar(stmt)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Allergen with name '{allergen_create.name}' already exists"
        )

    allergen = Allergen(name=allergen_create.name)
    session.add(allergen)
    await session.commit()
    await session.refresh(allergen)
    return allergen

@router.get("/{id}", response_model=AllergenRead)
async def show(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
):
    """Получить аллерген по ID"""
    allergen = await get_or_404(session, id)
    return allergen

@router.put("/{id}", response_model=AllergenRead)
async def update(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
    allergen_update: AllergenCreate,
):
    """Обновить аллерген"""
    allergen = await get_or_404(session, id)

    # Проверка уникальности, если имя меняется
    if allergen.name != allergen_update.name:
        stmt = select(Allergen).where(Allergen.name == allergen_update.name)
        existing = await session.scalar(stmt)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Allergen with name '{allergen_update.name}' already exists"
            )

    allergen.name = allergen_update.name
    await session.commit()
    await session.refresh(allergen)
    return allergen

@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def destroy(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
):
    """Удалить аллерген"""
    allergen = await get_or_404(session, id)
    await session.delete(allergen)
    await session.commit()
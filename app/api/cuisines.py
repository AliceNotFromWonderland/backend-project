from typing import Annotated
from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from schemas.cuisine import CuisineRead, CuisineCreate
from models import db_helper, Cuisine
from config import settings

router = APIRouter(
    tags=["Cuisines"],
    prefix=settings.url.cuisines,
)

# ----- Вспомогательная функция для получения объекта или 404 -----
async def get_or_404(session: AsyncSession, id: int):
    obj = await session.get(Cuisine, id)
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cuisine with id {id} not found"
        )
    return obj

# ----- Эндпоинты -----
@router.get("", response_model=list[CuisineRead])
async def index(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
):
    """Получить список всех кухонь"""
    stmt = select(Cuisine).order_by(Cuisine.id)
    cuisines = await session.scalars(stmt)
    return cuisines.all()

@router.post("", response_model=CuisineRead, status_code=status.HTTP_201_CREATED)
async def store(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    cuisine_create: CuisineCreate,
):
    """Создать новую кухню"""
    # Проверка уникальности
    stmt = select(Cuisine).where(Cuisine.name == cuisine_create.name)
    existing = await session.scalar(stmt)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cuisine with name '{cuisine_create.name}' already exists"
        )

    cuisine = Cuisine(name=cuisine_create.name)
    session.add(cuisine)
    await session.commit()
    await session.refresh(cuisine)
    return cuisine

@router.get("/{id}", response_model=CuisineRead)
async def show(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
):
    """Получить кухню по ID"""
    cuisine = await get_or_404(session, id)
    return cuisine

@router.put("/{id}", response_model=CuisineRead)
async def update(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
    cuisine_update: CuisineCreate,
):
    """Обновить кухню"""
    cuisine = await get_or_404(session, id)

    # Проверка уникальности, если имя меняется
    if cuisine.name != cuisine_update.name:
        stmt = select(Cuisine).where(Cuisine.name == cuisine_update.name)
        existing = await session.scalar(stmt)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cuisine with name '{cuisine_update.name}' already exists"
            )

    cuisine.name = cuisine_update.name
    await session.commit()
    await session.refresh(cuisine)
    return cuisine

@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def destroy(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
):
    """Удалить кухню"""
    cuisine = await get_or_404(session, id)
    await session.delete(cuisine)
    await session.commit()
from typing import Annotated, List, Optional, Any, Dict
from fastapi import APIRouter, Depends, status, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload, joinedload, contains_eager
from pydantic import BaseModel
from schemas.ingredient import IngredientRead, IngredientCreate
from models import db_helper, Ingredient, Recipe, RecipeIngredient, RecipeAllergen
from config import settings
from .recipes import RecipeRead, CuisineRead, RecipeIngredientRead, AllergenRead

router = APIRouter(
    tags=["Ingredients"],
    prefix=settings.url.ingredients,
)

# ----- Вспомогательная функция для получения объекта или 404 -----
async def get_or_404(session: AsyncSession, model, id: int):
    obj = await session.get(model, id)
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{model.__name__} with id {id} not found"
        )
    return obj

# ----- Эндпоинты -----
@router.get("", response_model=list[IngredientRead])
async def index(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
):
    """Получить список всех ингредиентов"""
    stmt = select(Ingredient).order_by(Ingredient.id)
    ingredients = await session.scalars(stmt)
    return ingredients.all()

@router.post("", response_model=IngredientRead, status_code=status.HTTP_201_CREATED)
async def store(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    ingredient_create: IngredientCreate,
):
    """Создать новый ингредиент"""
    # Проверка уникальности
    stmt = select(Ingredient).where(Ingredient.name == ingredient_create.name)
    existing = await session.scalar(stmt)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ingredient with name '{ingredient_create.name}' already exists"
        )

    ingredient = Ingredient(name=ingredient_create.name)
    session.add(ingredient)
    await session.commit()
    await session.refresh(ingredient)
    return ingredient

@router.get("/{id}", response_model=IngredientRead)
async def show(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
):
    """Получить ингредиент по ID"""
    ingredient = await get_or_404(session, Ingredient, id)
    return ingredient

@router.put("/{id}", response_model=IngredientRead)
async def update(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
    ingredient_update: IngredientCreate,
):
    """Обновить ингредиент"""
    ingredient = await get_or_404(session, Ingredient, id)

    # Проверка уникальности, если имя меняется
    if ingredient.name != ingredient_update.name:
        stmt = select(Ingredient).where(Ingredient.name == ingredient_update.name)
        existing = await session.scalar(stmt)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Ingredient with name '{ingredient_update.name}' already exists"
            )

    ingredient.name = ingredient_update.name
    await session.commit()
    await session.refresh(ingredient)
    return ingredient

@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def destroy(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
):
    """Удалить ингредиент"""
    ingredient = await get_or_404(session, Ingredient, id)
    await session.delete(ingredient)
    await session.commit()



ALLOWED_FIELDS = {"id", "title", "difficulty", "description", "cooking_time"}
ALLOWED_INCLUDES = {"cuisine", "ingredients", "allergens"}

@router.get("/{id}/recipes")
async def get_recipes_by_ingredient(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
    include: Optional[str] = Query(None, description="Возможные значения: cuisine, ingredients, allergens"),
    select_fields: Optional[str] = Query(None, description="Возможные поля: id, title, description, cooking_time, difficulty"),
):
    ingredient = await session.get(Ingredient, id)
    if not ingredient:
        raise HTTPException(404, f"Ingredient {id} not found")

    includes = set(include.split(",")) if include else set()
    invalid_includes = includes - ALLOWED_INCLUDES
    if invalid_includes:
        raise HTTPException(400, f"Invalid include: {invalid_includes}")

    stmt = (
        select(Recipe)
        .join(Recipe.ingredients)
        .where(RecipeIngredient.ingredient_id == id)
        .distinct()
    )

    if "cuisine" in includes:
        stmt = stmt.join(Recipe.cuisine).options(contains_eager(Recipe.cuisine))
    if "ingredients" in includes:
        stmt = stmt.options(contains_eager(Recipe.ingredients).contains_eager(RecipeIngredient.ingredient))
    if "allergens" in includes:
        stmt = stmt.join(Recipe.allergens).join(RecipeAllergen.allergen).options(
            contains_eager(Recipe.allergens).contains_eager(RecipeAllergen.allergen)
        )

    result = await session.execute(stmt)
    recipes = result.unique().scalars().all()

    if select_fields:
        fields = set(select_fields.split(","))
        invalid_fields = fields - ALLOWED_FIELDS
        if invalid_fields:
            raise HTTPException(400, f"Invalid fields: {invalid_fields}")
    else:
        fields = ALLOWED_FIELDS

    def serialize(recipe: Recipe):
        data = {f: getattr(recipe, f) for f in fields}
        if "cuisine" in includes and recipe.cuisine:
            data["cuisine"] = CuisineRead.model_validate(recipe.cuisine, from_attributes=True)
        if "ingredients" in includes:
            data["ingredients"] = [
                RecipeIngredientRead.model_validate(i, from_attributes=True)
                for i in recipe.ingredients
            ]
        if "allergens" in includes:
            data["allergens"] = [
                AllergenRead.model_validate(a.allergen, from_attributes=True)
                for a in recipe.allergens
            ]
        return data

    return [serialize(r) for r in recipes]
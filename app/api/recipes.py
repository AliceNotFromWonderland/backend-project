from typing import Annotated, Optional, List
from fastapi import APIRouter, Depends, status, HTTPException
from models import db_helper, Recipe, Cuisine, Allergen, Ingredient, RecipeIngredient, RecipeAllergen
from models.enums import MeasurementEnum
from pydantic import BaseModel, Field
from config import settings
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload, joinedload, contains_eager
from fastapi_filter import FilterDepends, with_prefix
from fastapi_filter.contrib.sqlalchemy import Filter
from fastapi_pagination import Page, Params
from fastapi_pagination.ext.sqlalchemy import apaginate   
from authentication.fastapi_users import current_active_user
from models.users import User, AuthorRead 
from tasks.recipe_gen import generate_recipe_task
from schemas.generation import GenerateRequest
from schemas.cuisine import CuisineRead
from schemas.allergen import AllergenRead
from schemas.ingredient import IngredientRead
from schemas.recipe import (
    RecipeIngredientRead,
    RecipeRead,
    RecipeIngredientCreate,
    RecipeCreate,
    RecipeUpdate,
)


router = APIRouter(
    tags=["Recipes"],
    prefix=settings.url.recipes,
)

# ----- Константа с опциями загрузки -----
RECIPE_LOAD_OPTIONS = [
    joinedload(Recipe.cuisine),
    joinedload(Recipe.author), 
    selectinload(Recipe.allergens).selectinload(RecipeAllergen.allergen),
    selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient),
]

# ----- Вспомогательная функция для получения объекта или 404 -----
async def get_or_404(session: AsyncSession, model, id: int, options=None):
    obj = await session.get(model, id, options=options)
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{model.__name__} with id {id} not found"
        )
    return obj

# Фильтры
class IngredientFilter(Filter):
    id__in: Optional[List[int]] = None

    class Constants(Filter.Constants):
        model = Ingredient

class RecipeIngredientFilter(Filter):
    ingredient: Optional[IngredientFilter] = FilterDepends(
        with_prefix("ingredient", IngredientFilter)
    )

    class Constants(Filter.Constants):
        model = RecipeIngredient

class RecipeFilter(Filter):
    title__like: Optional[str] = None                     
    ingredients: Optional[RecipeIngredientFilter] = FilterDepends(
        with_prefix("ingredients", RecipeIngredientFilter)
    )                                                     
    order_by: Optional[list[str]] = None                  

    class Constants(Filter.Constants):
        model = Recipe


# Эндпоинты
@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def generate_recipe(
    request: GenerateRequest,
    user: User = Depends(current_active_user),
):   
    await generate_recipe_task.kiq(prompt=request.prompt, user_id=user.id)  # тут короче задача ставится в очередь
    return {"status": "Генерация началась"}


@router.get("", response_model=Page[RecipeRead])
async def index(
    filters: Annotated[RecipeFilter, FilterDepends(RecipeFilter)],
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    params: Params = Depends(),
):
    stmt = select(Recipe).options(
        joinedload(Recipe.cuisine),
        joinedload(Recipe.author),
        selectinload(Recipe.allergens).selectinload(RecipeAllergen.allergen),
        selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient)
    )
    stmt = filters.filter(stmt)
    stmt = filters.sort(stmt)
    return await apaginate(session, stmt, params=params)

@router.get("/{id}", response_model=RecipeRead)
async def show(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
):
    stmt = (
        select(Recipe)
        .where(Recipe.id == id)
        .outerjoin(Recipe.cuisine)
        .outerjoin(Recipe.author)
        .outerjoin(Recipe.allergens).outerjoin(RecipeAllergen.allergen)  
        .outerjoin(Recipe.ingredients).outerjoin(RecipeIngredient.ingredient)
        .options(
            contains_eager(Recipe.cuisine),
            contains_eager(Recipe.author),
            contains_eager(Recipe.allergens).contains_eager(RecipeAllergen.allergen), 
            contains_eager(Recipe.ingredients).contains_eager(RecipeIngredient.ingredient),
        )
        .distinct()
    )
    result = await session.execute(stmt)
    recipe = result.unique().scalar_one_or_none()
    if not recipe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recipe with id {id} not found"
        )
    return recipe

@router.post("", response_model=RecipeRead, status_code=status.HTTP_201_CREATED)
async def store(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    recipe_create: RecipeCreate,
    user: User = Depends(current_active_user),
):
    cuisine = await get_or_404(session, Cuisine, recipe_create.cuisine_id)

    allergens = []
    if recipe_create.allergen_ids:
        result = await session.execute(
            select(Allergen).where(Allergen.id.in_(recipe_create.allergen_ids))
        )
        allergens = result.scalars().all()
        if len(allergens) != len(recipe_create.allergen_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more allergens not found"
            )

    recipe = Recipe(
        title=recipe_create.title,
        description=recipe_create.description,
        cooking_time=recipe_create.cooking_time,
        difficulty=recipe_create.difficulty,
        cuisine=cuisine,
        author_id=user.id, 
    )
    session.add(recipe)
    await session.flush()  

    for allergen in allergens:
        session.add(RecipeAllergen(recipe=recipe, allergen=allergen))

    for item in recipe_create.ingredients:
        ingredient = await get_or_404(session, Ingredient, item.ingredient_id)
        session.add(RecipeIngredient(
            recipe=recipe,
            ingredient=ingredient,
            quantity=item.quantity,
            measurement=item.measurement.value,
        ))

    await session.commit()

    await session.refresh(recipe, attribute_names=["cuisine", "allergens", "ingredients"])
    stmt = select(Recipe).where(Recipe.id == recipe.id).options(*RECIPE_LOAD_OPTIONS)
    result = await session.execute(stmt)
    return result.unique().scalar_one()  

@router.put("/{id}", response_model=RecipeRead)
async def update(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
    recipe_update: RecipeUpdate,
    user: User = Depends(current_active_user),
):
    recipe = await session.get(Recipe, id, options=RECIPE_LOAD_OPTIONS)
    if not recipe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recipe with id {id} not found"
        )
    
    # Проверка автора
    if recipe.author_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not the author of this recipe"
        )

    update_data = recipe_update.model_dump(exclude_unset=True)

    if "title" in update_data:
        recipe.title = recipe_update.title
    if "description" in update_data:
        recipe.description = recipe_update.description
    if "cooking_time" in update_data:
        recipe.cooking_time = recipe_update.cooking_time
    if "difficulty" in update_data:
        recipe.difficulty = recipe_update.difficulty

    if "cuisine_id" in update_data:
        cuisine = await get_or_404(session, Cuisine, recipe_update.cuisine_id)
        recipe.cuisine = cuisine

    if "allergen_ids" in update_data:
        for ra in recipe.allergens[:]:  
            await session.delete(ra)
        if recipe_update.allergen_ids:
            result = await session.execute(
                select(Allergen).where(Allergen.id.in_(recipe_update.allergen_ids))
            )
            new_allergens = result.scalars().all()
            if len(new_allergens) != len(recipe_update.allergen_ids):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="One or more allergens not found"
                )
            for allergen in new_allergens:
                session.add(RecipeAllergen(recipe=recipe, allergen=allergen))

    if "ingredients" in update_data:
        for ri in recipe.ingredients[:]:
            await session.delete(ri)
        for item in recipe_update.ingredients:
            ingredient = await get_or_404(session, Ingredient, item.ingredient_id)
            session.add(RecipeIngredient(
                recipe=recipe,
                ingredient=ingredient,
                quantity=item.quantity,
                measurement=item.measurement.value,
            ))

    await session.commit()

    refreshed_recipe = await session.get(Recipe, recipe.id, options=RECIPE_LOAD_OPTIONS)
    return refreshed_recipe

@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def destroy(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    id: int,
    user: User = Depends(current_active_user),
):
    recipe = await session.get(Recipe, id)
    if not recipe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recipe with id {id} not found"
        )
    
    if recipe.author_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not the author of this recipe"
        )
    
    await session.delete(recipe)
    await session.commit()
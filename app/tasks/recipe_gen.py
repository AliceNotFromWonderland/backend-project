from typing import Annotated
import json
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from taskiq import TaskiqDepends
from tenacity import retry, stop_after_attempt, wait_exponential

from task_queue import broker
from models import db_helper, User, Cuisine, Allergen, Ingredient, Recipe, RecipeIngredient, RecipeAllergen
from schemas.generation import GeneratedRecipe  
from config import settings

client = AsyncOpenAI(
    api_key=settings.api.router_key,
    base_url="https://openrouter.ai/api/v1",
)

generated_schema = GeneratedRecipe.model_json_schema()
schema = {
    "name": "recipe",
    "strict": True,
    "schema": generated_schema,
}

@broker.task(retry_on_error=True)
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
async def generate_recipe_task(
    prompt: str,
    user_id: int,
    session: Annotated[AsyncSession, TaskiqDepends(db_helper.session_getter)],
) -> None:
    # 1. Запрос к LLM
    response = await client.chat.completions.create(
        model="openrouter/free",
        messages=[
            {
                "role": "system",
                "content": "Ты — помощник по кулинарии. Верни только валидный JSON по схеме.",
            },
            {"role": "user", "content": f"Сгенерируй рецепт по запросу: {prompt}"},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": schema,
        },
    )
    content = response.choices[0].message.content
    data = json.loads(content)
    generated = GeneratedRecipe.model_validate(data)

    # 2. Получить или создать кухню
    cuisine = await session.scalar(select(Cuisine).where(Cuisine.name == generated.cuisine))
    if not cuisine:
        cuisine = Cuisine(name=generated.cuisine)
        session.add(cuisine)
        await session.flush()

    # 3. Обработать аллергены
    allergens = []
    for name in generated.allergens:
        allergen = await session.scalar(select(Allergen).where(Allergen.name == name))
        if not allergen:
            allergen = Allergen(name=name)
            session.add(allergen)
            await session.flush()
        allergens.append(allergen)

    # 4. Обработать ингредиенты
    ingredient_objects = []
    for ing in generated.ingredients:
        ingredient = await session.scalar(select(Ingredient).where(Ingredient.name == ing.name))
        if not ingredient:
            ingredient = Ingredient(name=ing.name)
            session.add(ingredient)
            await session.flush()
        ingredient_objects.append((ingredient, ing.quantity, ing.measurement))


    # 5. Создать рецепт
    recipe = Recipe(
        title=generated.title,
        description=generated.description,
        cooking_time=generated.cooking_time,
        difficulty=generated.difficulty,
        cuisine_id=cuisine.id,
        author_id=user_id,
    )
    session.add(recipe)
    await session.flush()

    # 6. Связанные аллергены
    for allergen in allergens:
        session.add(RecipeAllergen(recipe=recipe, allergen=allergen))

    # 7. Связанные ингредиенты
    for ingredient, quantity, measurement in ingredient_objects:
        session.add(RecipeIngredient(
            recipe=recipe,
            ingredient=ingredient,
            quantity=quantity,
            measurement=measurement.value,
        ))

    await session.commit()
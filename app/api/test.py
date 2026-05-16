from fastapi import APIRouter, Body, Query, Path, Form, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Annotated
from config import settings

import os
import shutil
from pathlib import Path
import uuid

router = APIRouter(
    tags=["Test"],
    prefix=settings.url.test,
)

# 1. BODY (Тело запроса) - данные, которые отправляются в теле HTTP-запроса
# используется модель Pydantic (BaseModel) как параметр функции (FastAPI поймет, что это тело запроса)
# Данные ожидаются в формате JSON в теле запроса (не в URL)

class ItemModel(BaseModel):
    name: str
    description: Optional[str] = None
    price: float
    tax: Optional[float] = None

@router.post("/body-example")
async def body_example(item: ItemModel):  
    return {
        "received_item": item,
        "price_with_tax": item.price + (item.tax or 0)
    }


# 2. QUERY PARAMETERS - параметры в URL после знака ? (/?key=value&key2=value2)
# параметры функции имеют простые типы (str, int) и Query(...)
# Данные берутся из URL: /path?name=John&age=25

@router.get("/query-example")
async def query_example(
    name: Annotated[str, Query(description="Имя пользователя", min_length=2, max_length=50)],
    age: Annotated[int, Query(description="Возраст", ge=0, le=120)] = 18,
    is_active: Annotated[bool, Query(description="Активен")] = True
):
    return {
        "query_params": {
            "name": name,
            "age": age,
            "is_active": is_active
        }
    }


# 3. PATH PARAMETERS - параметры прямо в пути URL (/users/42)
# параметры заключены в {} в URL и имеют Path(...) валидацию
# Данные берутся из самого URL: /users/42 - 42 это path параметр

@router.get("/path-example/{user_id}/{item_id}")
async def path_example(
    user_id: Annotated[int, Path(description="ID пользователя", ge=1)],
    item_id: Annotated[int, Path(description="ID товара", gt=0, le=1000)]
):
    return {
        "path_params": {
            "user_id": user_id,
            "item_id": item_id
        }
    }


# 4. QUERY PARAMETER MODELS - группировка query параметров в модель
# все query параметры вынесены в отдельную Pydantic модель
# удобно когда много связанных параметров
# использование: /query-model-example?page=2&size=20&sort_by=name&order=asc

class FilterParams(BaseModel):
    page: int = Field(1, ge=1, description="Номер страницы")
    size: int = Field(10, ge=1, le=100, description="Размер страницы")
    sort_by: Optional[str] = Field(None, description="Поле для сортировки")
    order: str = Field("asc", pattern="^(asc|desc)$", description="Направление сортировки")

@router.get("/query-model-example")
async def query_model_example(params: Annotated[FilterParams, Query()]):
    return {
        "filters": params.model_dump(),
        "offset": (params.page - 1) * params.size,
        "limit": params.size
    }


# 5. NESTED MODELS - вложенные модели (модели внутри моделей)
# одна модель содержит поля, которые являются другими моделями

class IngredientModel(BaseModel):
    name: str
    amount: float
    unit: str 

class RecipeModel(BaseModel):
    title: str
    description: Optional[str] = None
    ingredients: List[IngredientModel] 
    cooking_time: int = Field(gt=0, description="Время готовки в минутах")
    difficulty: int = Field(ge=1, le=5, description="Сложность от 1 до 5")

@router.post("/nested-model-example")
async def nested_model_example(recipe: RecipeModel):
    return {
        "recipe_title": recipe.title,
        "ingredients_count": len(recipe.ingredients),
        "first_ingredient": recipe.ingredients[0] if recipe.ingredients else None,
        "total_ingredients": recipe.ingredients
    }


# 6. REQUEST FORMS - данные из HTML-форм (не JSON!)
# Form(...) вместо Query или Body
# данные приходят как form-data (application/x-www-form-urlencoded)
# используется для логинов, регистраций и т.д.

@router.post("/form-example")
async def form_example(
    username: Annotated[str, Form(description="Имя пользователя", min_length=3)],
    password: Annotated[str, Form(description="Пароль", min_length=6)],
    remember_me: Annotated[bool, Form(description="Запомнить меня")] = False
):
    return {
        "message": "Form data received",
        "username": username,
        "remember_me": remember_me
    }


# 7. REQUEST FORM MODELS - группировка полей формы в модель
# все поля формы вынесены в Pydantic модель с Form(...)
# сочетает удобство моделей с работой с формами

class LoginForm(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, description="Имя пользователя")
    password: str = Field(..., min_length=6, description="Пароль")
    remember_me: bool = Field(False, description="Запомнить меня")
    
    class Config:
        json_schema_extra = {
            "example": {
                "username": "john_doe",
                "password": "secret123",
                "remember_me": True
            }
        }

@router.post("/form-model-example")
async def form_model_example(form_data: Annotated[LoginForm, Form()]):
    return {
        "message": "Form model data received",
        "username": form_data.username,
        "remember_me": form_data.remember_me
    }




# Задание 2. Обработка query-параметра format (json/html)
@router.get("/format-example")
async def format_example(format: str = "json"):
    data = {
        "title": "Мои любимые рецепты",
        "items": ["Брауни", "Паста", "Лимонад"],
        "count": 3
    }
    
    if format.lower() == "html":
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Формат HTML</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 40px; }}
                h1 {{ color: #333; }}
                ul {{ list-style-type: none; padding: 0; }}
                li {{ padding: 8px; margin: 5px; background: #f0f0f0; border-radius: 5px; }}
            </style>
        </head>
        <body>
            <h1>{data['title']}</h1>
            <p>Всего рецептов: {data['count']}</p>
            <ul>
                {''.join(f'<li>{item}</li>' for item in data['items'])}
            </ul>
            <p><small>Формат: HTML</small></p>
        </body>
        </html>
        """
        return HTMLResponse(content=html_content, status_code=200)
    
    else:
        return {
            "format": "json",
            "data": data
        }




# Задание 3. Загрузка изображений

project_root = Path(__file__).parent.parent.parent
static_dir = project_root / "static" / "images"

@router.post("/upload-image")
async def upload_image(
    file: UploadFile = File(..., description="Изображение для загрузки (PNG, JPG, WEBP)")
):
    allowed_extensions = {".png", ".jpg", ".jpeg", ".webp"}
    file_extension = os.path.splitext(file.filename)[1].lower()
    
    if file_extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Неподдерживаемый формат. Разрешены: PNG, JPG, WEBP"
        )
    
    unique_filename = f"{uuid.uuid4()}{file_extension}"
    
    save_path = static_dir / unique_filename
    save_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(save_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    file_url = f"/static/images/{unique_filename}"
    
    return {
        "message": "Файл успешно загружен",
        "filename": file.filename,
        "saved_as": unique_filename,
        "url": file_url,
        "size": file.size
    }


# Исходный маршрут
@router.get("")
def index():
    return {"message": "Hello, World!"}
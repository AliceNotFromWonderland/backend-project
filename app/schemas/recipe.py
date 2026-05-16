from typing import Optional, List
from pydantic import BaseModel, Field
from models.enums import MeasurementEnum
from .cuisine import CuisineRead
from .allergen import AllergenRead
from .ingredient import IngredientRead
from models.users import AuthorRead  

class RecipeIngredientRead(BaseModel):
    id: int
    ingredient: IngredientRead
    quantity: int
    measurement: MeasurementEnum

    class Config:
        json_encoders = {MeasurementEnum: lambda x: x.value}

class RecipeRead(BaseModel):
    id: int
    title: str
    description: str
    cooking_time: int
    difficulty: int
    cuisine: CuisineRead
    allergens: List[AllergenRead] = Field(..., alias="allergens_list")
    ingredients: List[RecipeIngredientRead]
    author: AuthorRead

    class Config:
        json_encoders = {MeasurementEnum: lambda x: x.value}
        populate_by_name = True

class RecipeIngredientCreate(BaseModel):
    ingredient_id: int = Field(..., gt=0, description="ID ингредиента")
    quantity: int = Field(..., gt=0, description="Количество")
    measurement: MeasurementEnum = Field(..., description="Единица измерения (1-г, 2-шт, 3-мл)")

class RecipeCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=1)
    cooking_time: int = Field(..., gt=0, description="Время готовки должно быть > 0")
    difficulty: int = Field(..., ge=1, le=5, description="Сложность от 1 до 5")
    cuisine_id: int = Field(..., gt=0, description="ID кухни")
    allergen_ids: List[int] = Field(default=[], description="Список ID аллергенов")
    ingredients: List[RecipeIngredientCreate] = Field(..., description="Список ингредиентов")

class RecipeUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, min_length=1)
    cooking_time: Optional[int] = Field(None, gt=0)
    difficulty: Optional[int] = Field(None, ge=1, le=5)
    cuisine_id: Optional[int] = Field(None, gt=0)
    allergen_ids: Optional[List[int]] = None
    ingredients: Optional[List[RecipeIngredientCreate]] = None
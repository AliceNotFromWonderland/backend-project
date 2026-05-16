from pydantic import BaseModel, Field
from typing import List
from models.enums import MeasurementEnum

class GeneratedIngredient(BaseModel):
    name: str
    quantity: int
    measurement: MeasurementEnum

class GeneratedRecipe(BaseModel):
    title: str
    description: str
    cooking_time: int = Field(..., gt=0)
    difficulty: int = Field(..., ge=1, le=5)
    cuisine: str
    allergens: List[str]
    ingredients: List[GeneratedIngredient]

class GenerateRequest(BaseModel):
    prompt: str
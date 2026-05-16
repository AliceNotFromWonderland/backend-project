from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String
from .base import Base
    
class Ingredient(Base):
    __tablename__ = "ingredient"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

    recipe_ingredients = relationship("RecipeIngredient", back_populates="ingredient")

    def __repr__(self):
        return f"<Ingredient(id={self.id}, name={self.name})>"
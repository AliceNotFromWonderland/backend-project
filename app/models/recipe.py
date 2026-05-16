from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Text, Integer, ForeignKey
from .base import Base
from .users import User

class Recipe(Base):
    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    cooking_time: Mapped[int] = mapped_column(Integer)
    difficulty: Mapped[int] = mapped_column(Integer, default=1)
    cuisine_id: Mapped[int] = mapped_column(ForeignKey("cuisine.id"), nullable=False)  
    author_id: Mapped[int] = mapped_column(ForeignKey("user.id"), nullable=False)
    author: Mapped["User"] = relationship(back_populates="recipes")

    cuisine = relationship("Cuisine", back_populates="recipes")
    
    ingredients = relationship(
        "RecipeIngredient", 
        back_populates="recipe", 
        cascade="all, delete-orphan"
    )
    
    allergens = relationship(
        "RecipeAllergen", 
        back_populates="recipe", 
        cascade="all, delete-orphan"
    )

    @property
    def allergens_list(self):
        """Возвращает список аллергенов"""
        return [ra.allergen for ra in self.allergens]

    @property
    def ingredients_list(self):
        """Возвращает список ингредиентов с количеством и единицей измерения"""
        return self.ingredients

    def __repr__(self):
        return f"Recipe(id={self.id}, title={self.title})"

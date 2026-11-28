from enum import Enum
from typing import Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException, Path, Query, status
from pydantic import BaseModel, Field

app = FastAPI(
    title="Hello API - Quản lý sản phẩm",
    description="Ví dụ FastAPI tối giản để luyện viết API và xem trên Swagger UI.",
    version="1.0.0",
)


class Category(str, Enum):
    food = "food"
    drink = "drink"
    other = "other"


class Tag(BaseModel):
    name: str = Field(..., min_length=1, max_length=20)


class ProductIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=50, examples=["Cà phê sữa"])
    price: int = Field(..., gt=0, examples=[25000])
    category: Category = Category.other
    tags: List[Tag] = []


class ProductOut(ProductIn):
    id: int


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=50)
    price: Optional[int] = Field(None, gt=0)
    category: Optional[Category] = None


products: Dict[int, dict] = {}
next_id = {"value": 1}


@app.get("/", tags=["Hello"])
def hello():
    return {"message": "Hello World!"}


@app.get("/hello/{name}", tags=["Hello"])
def hello_name(name: str = Path(..., min_length=1, max_length=30), lang: str = Query("vi", pattern="^(vi|en)$")):
    return {"message": f"Xin chào {name}!" if lang == "vi" else f"Hello {name}!"}


@app.get("/whoami", tags=["Hello"])
def whoami(user_agent: Optional[str] = Header(None), x_request_id: Optional[str] = Header(None)):
    return {"user_agent": user_agent, "x_request_id": x_request_id}


@app.get("/products", response_model=List[ProductOut], tags=["Products"])
def list_products(
    category: Optional[Category] = None,
    max_price: Optional[int] = Query(None, gt=0),
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
):
    items = [p for p in products.values() if (category is None or p["category"] == category) and (max_price is None or p["price"] <= max_price)]
    return items[skip: skip + limit]


@app.get("/products/{product_id}", response_model=ProductOut, tags=["Products"])
def get_product(product_id: int = Path(..., gt=0)):
    if product_id not in products:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
    return products[product_id]


@app.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED, tags=["Products"])
def create_product(product: ProductIn):
    item = {"id": next_id["value"], **product.model_dump()}
    products[item["id"]] = item
    next_id["value"] += 1
    return item


@app.put("/products/{product_id}", response_model=ProductOut, tags=["Products"])
def update_product(payload: ProductUpdate, product_id: int = Path(..., gt=0)):
    if product_id not in products:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
    products[product_id].update(payload.model_dump(exclude_none=True))
    return products[product_id]


@app.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Products"])
def delete_product(product_id: int = Path(..., gt=0)):
    if products.pop(product_id, None) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")

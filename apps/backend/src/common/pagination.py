from pydantic import BaseModel


class PaginatedResponse[ItemT](BaseModel):
    items: list[ItemT]
    total: int
    page: int
    page_size: int

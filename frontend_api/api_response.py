from typing import Any, Generic, TypeVar, Optional
from pydantic import BaseModel

T = TypeVar("T")


class ApiMeta(BaseModel, Generic[T]):
    total: Optional[int] = None
    page: Optional[int] = None
    page_size: Optional[int] = None
    has_more: Optional[bool] = None
    extra: Optional[dict] = None


class ApiResponse(BaseModel, Generic[T]):
    success: bool
    data: Optional[T] = None
    error: Optional[str] = None
    meta: Optional[ApiMeta[T]] = None

    @staticmethod
    def ok(data: Any = None, meta: Optional[dict] = None) -> "ApiResponse":
        return ApiResponse(
            success=True,
            data=data,
            error=None,
            meta=ApiMeta(**meta) if meta else None,
        )

    @staticmethod
    def err(message: str) -> "ApiResponse":
        return ApiResponse(success=False, data=None, error=message, meta=None)


def paginate(items: list, page: int, page_size: int) -> dict:
    total = len(items)
    start = (page - 1) * page_size
    end = start + page_size
    sliced = items[start:end]
    return {
        "items": sliced,
        "total": total,
        "page": page,
        "page_size": page_size,
        "has_more": end < total,
    }
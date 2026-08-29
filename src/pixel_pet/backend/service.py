"""Use cases exposed by the local administration backend."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from uuid import uuid4

from pixel_pet.shop.model import Product
from pixel_pet.shop.service import ShopError, ShopService

from .model import LibraryLoan
from .repository import BackendRepository


def local_now() -> datetime:
    return datetime.now().astimezone()


class BackendService:
    """A local admin façade for catalog operations and library simulation."""

    def __init__(
        self,
        repository: BackendRepository,
        shop: ShopService,
        clock: Callable[[], datetime] = local_now,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._repository = repository
        self._shop = shop
        self._clock = clock
        self._id_factory = id_factory or (lambda: str(uuid4()))

    @property
    def repository(self) -> BackendRepository:
        return self._repository

    @property
    def shop(self) -> ShopService:
        return self._shop

    def loans(self, *, active_only: bool = False) -> list[LibraryLoan]:
        loans = self._repository.list_loans()
        if active_only:
            loans = [loan for loan in loans if loan.active]
        return sorted(loans, key=lambda loan: (not loan.active, loan.due_date, loan.title))

    def add_loan(
        self,
        title: str,
        author: str,
        due_date: date,
        *,
        loan_id: str | None = None,
    ) -> LibraryLoan:
        title_value = self._text(title, "书名", 160)
        author_value = self._text(author, "作者", 120, allow_empty=True)
        if due_date < self._clock().date():
            raise ValueError("归还日期不能早于今天")
        loan = LibraryLoan(
            id=loan_id or f"loan:{self._id_factory()}",
            title=title_value,
            author=author_value,
            borrowed_at=self._clock(),
            due_date=due_date,
        )
        self._repository.save_loan(loan)
        return loan

    def mark_returned(self, loan_id: str) -> LibraryLoan:
        loan = self._find_loan(loan_id)
        if not loan.active:
            return loan
        updated = LibraryLoan(
            id=loan.id,
            title=loan.title,
            author=loan.author,
            borrowed_at=loan.borrowed_at,
            due_date=loan.due_date,
            returned_at=self._clock(),
        )
        self._repository.save_loan(updated)
        return updated

    def seed_test_data(self) -> list[LibraryLoan]:
        if self.loans():
            return self.loans()
        today = self._clock().date()
        return [
            self.add_loan("像素艺术入门", "测试馆藏", today + timedelta(days=7)),
            self.add_loan("专注力训练手册", "后台模拟数据", today + timedelta(days=14)),
        ]

    def publish_product(self, product_id: str) -> Product:
        return self._shop.publish_product(product_id)

    def unpublish_product(self, product_id: str) -> Product:
        return self._shop.unpublish_product(product_id)

    def create_product(self, title: str, description: str, cost: int, *, active: bool = True) -> Product:
        return self._shop.create_product(title, description, cost, active=active)

    def _find_loan(self, loan_id: str) -> LibraryLoan:
        for loan in self._repository.list_loans():
            if loan.id == loan_id:
                return loan
        raise ValueError("借阅记录不存在")

    @staticmethod
    def _text(value: str, field: str, maximum: int, *, allow_empty: bool = False) -> str:
        normalized = " ".join(str(value).split()).strip()
        if not normalized and not allow_empty:
            raise ValueError(f"{field}不能为空")
        if len(normalized) > maximum:
            raise ValueError(f"{field}最多 {maximum} 个字符")
        return normalized


__all__ = ["BackendService", "ShopError", "local_now"]

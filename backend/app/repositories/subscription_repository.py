from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.subscription import Subscription
from app.schemas.subscription import SubscriptionCreate, SubscriptionUpdate


class SubscriptionRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, status: Optional[str] = None) -> List[Subscription]:
        stmt = select(Subscription).order_by(Subscription.created_at.desc())
        if status:
            stmt = stmt.where(Subscription.status == status)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get(self, subscription_id: str) -> Optional[Subscription]:
        result = await self.db.execute(select(Subscription).where(Subscription.id == subscription_id))
        return result.scalar_one_or_none()

    async def create(self, payload: SubscriptionCreate) -> Subscription:
        subscription = Subscription(**payload.model_dump())
        self.db.add(subscription)
        await self.db.commit()
        await self.db.refresh(subscription)
        return subscription

    async def update(self, subscription: Subscription, payload: SubscriptionUpdate) -> Subscription:
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(subscription, key, value)
        await self.db.commit()
        await self.db.refresh(subscription)
        return subscription

    async def delete(self, subscription: Subscription) -> None:
        await self.db.delete(subscription)
        await self.db.commit()

import os
import json
from decimal import Decimal
from contextlib import contextmanager
from sqlalchemy import select, func, update
from source.ai.meter import meter
from source.ai.errors import SpendingLimitError
from apps.api.app.db.models import User, new_id, utc_now, usage
from apps.api.app.db.database import session_scope


def limits():
    def amount(key, default="0"):
        value = Decimal(os.getenv("TRUTHFIT_" + key + "_USD", default))
        if not value.is_finite() or value < 0 or value * 1000000 != int(value * 1000000):
            raise ValueError("Invalid spending configuration")
        return int(value * 1000000)

    return amount("DAILY"), amount("MONTHLY"), amount("CALL_RESERVE", "0.10")


def model_reserve(model, default):
    config = json.loads(os.getenv("TRUTHFIT_MODEL_MAX_USD_JSON") or "{}")
    if not isinstance(config, dict):
        raise ValueError("Expected model to USD mapping")
    if model not in config:
        return default
    amount = Decimal(str(config[model])) * 1000000
    if not amount.is_finite() or amount <= 0 or amount != int(amount):
        raise ValueError("Invalid model reservation")
    return int(amount)


def spending(session, owner, now):
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)

    def total(start):
        return (
            session.scalar(
                select(func.sum(usage.c.reserved)).where(usage.c.user_id == owner, usage.c.started >= start)
            )
            or 0
        )

    return total(day), total(day.replace(day=1))


@contextmanager
def account(owner):
    def reserve(provider, model):
        daily, monthly, hold = limits()
        hold = model_reserve(model, hold)
        uid = new_id()
        with session_scope() as s:
            if not s.execute(update(User).where(User.id == owner).values(email=User.email)).rowcount:
                raise ValueError("Account unavailable")
            now = utc_now()
            today, month = spending(s, owner, now)
            if not hold or (daily and today + hold > daily) or (monthly and month + hold > monthly):
                raise SpendingLimitError("AI spending limit reached")
            s.execute(
                usage.insert().values(
                    maximum=hold,
                    id=uid,
                    user_id=owner,
                    started=now,
                    provider=provider,
                    model=model,
                    reserved=hold,
                )
            )

        def settle(response):
            cost = response.estimated_cost_micros
            tokens = (
                None
                if None in (response.input_tokens, response.output_tokens)
                else response.input_tokens + response.output_tokens
            )
            with session_scope() as s:
                s.execute(
                    usage.update()
                    .where(usage.c.id == uid, usage.c.user_id == owner, usage.c.settled.is_(False))
                    .values(
                        settled=True,
                        tokens=tokens,
                        cost=cost,
                        model=response.actual_model,
                        reserved=hold if cost is None else cost,
                    )
                )

        return settle

    token = meter.set(reserve)
    try:
        yield
    finally:
        meter.reset(token)

"""Cron rules over HTTP."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from grovelet.api.deps import ConnDep, Services, ServicesDep
from grovelet.cron_rules import (
    CronRule,
    CronRuleInput,
    CronSchedule,
    create_rule,
    delete_rule,
    list_rules,
    update_rule,
    validate_rule,
)
from grovelet.db import transaction

router = APIRouter(tags=["cron rules"])


class CronRuleBody(BaseModel):
    text: str = Field(max_length=1000)
    cron: str = Field(max_length=100, examples=["0 9 * * mon"])
    enabled: bool = True


class CronRuleOut(CronRuleBody):
    id: int
    next_run: datetime | None


def _validated(body: CronRuleBody, services: Services) -> CronRuleInput:
    data = CronRuleInput(body.text, body.cron, body.enabled)
    try:
        return validate_rule(data, services.settings.tz, services.clock())
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


def _out(rule: CronRule, services: Services) -> CronRuleOut:
    data = rule.data
    schedule = CronSchedule(data.cron, services.settings.tz)
    next_run = schedule.next_after(services.clock()) if data.enabled else None
    return CronRuleOut(id=rule.id, next_run=next_run, **vars(data))


@router.post("/cron-rules", status_code=status.HTTP_201_CREATED)
def create(body: CronRuleBody, services: ServicesDep, conn: ConnDep) -> CronRuleOut:
    data = _validated(body, services)
    with transaction(conn):
        return _out(create_rule(conn, data, services.clock()), services)


@router.get("/cron-rules")
def read_list(services: ServicesDep, conn: ConnDep) -> list[CronRuleOut]:
    return [_out(rule, services) for rule in list_rules(conn)]


@router.put("/cron-rules/{rule_id}")
def replace(
    rule_id: int, body: CronRuleBody, services: ServicesDep, conn: ConnDep
) -> CronRuleOut:
    data = _validated(body, services)
    with transaction(conn):
        rule = update_rule(conn, rule_id, data, services.clock())
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "rule not found")
    return _out(rule, services)


@router.delete("/cron-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(rule_id: int, conn: ConnDep) -> None:
    with transaction(conn):
        if not delete_rule(conn, rule_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "rule not found")

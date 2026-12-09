"""Deterministic synthetic seed data. Each seeder only runs when its collection is empty."""

from app.seed.companies import seed_companies
from app.seed.fx import seed_fx
from app.seed.org import seed_users
from app.seed.p1 import seed_p1
from app.seed.p2 import seed_p2
from app.seed.p3 import seed_p3
from app.seed.p4 import seed_p4
from app.seed.p5 import seed_p5
from app.seed.p6 import seed_p6
from app.seed.p7 import seed_p7
from app.seed.p8a import seed_p8a
from app.seed.p11 import seed_p11
from app.seed.p17c_myspace import seed as seed_p17c
from app.seed.p21_hr import seed as seed_p21_hr
from app.seed.roles import seed_roles
from app.seed.rules import seed_rules


async def seed_all(db):
    await seed_companies(db)
    await seed_roles(db)
    await seed_users(db)
    await seed_fx(db)
    await seed_rules(db)
    await seed_p1(db)
    await seed_p2(db)
    await seed_p3(db)
    await seed_p4(db)
    await seed_p5(db)
    await seed_p6(db)
    await seed_p7(db)
    await seed_p8a(db)
    await seed_p17c(db)  # My Space demo rows for the office users (needs the P5 people)
    await seed_p21_hr(db)  # probation and contract end dates (P21 C)
    await seed_p11(db)  # after every module seed: it turns their rows into feed posts
    from app.rules import clear_cache
    clear_cache()  # seeds and migrations write rules directly; drop anything read before them

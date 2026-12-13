"""P24 audit fixes: security regressions (startup guard, approvals scope, uploads, files, sessions)."""
from app.core.startup_checks import problems, seed_password_problem

STRONG = "x" * 48
HOOKS = {"TEAMS_CLIENT_STATE": "y" * 32, "BLOOM_WEBHOOK_SECRET": "z" * 32}


def test_sec_b1_seed_password_must_be_set_and_not_default_outside_demo():
    assert seed_password_problem("", demo_login=True)
    assert seed_password_problem("   ", demo_login=False)
    assert seed_password_problem("short", demo_login=True)
    assert seed_password_problem("JBElite!2026", demo_login=False)
    assert not seed_password_problem("JBElite!2026", demo_login=True)
    assert not seed_password_problem("a-real-long-password", demo_login=False)


def test_sec_b2_demo_login_does_not_switch_the_guard_off_on_hosted_envs():
    assert not problems(jwt_secret="", demo_login=True, env={}), "local demo stays unaffected"
    assert not problems(jwt_secret="", demo_login=True, env={"APP_ENV": "local"})
    assert problems(jwt_secret="", demo_login=True, env={"APP_ENV": "staging"}), "staging demo still needs a real JWT secret"
    assert not problems(jwt_secret=STRONG, demo_login=True, env={"APP_ENV": "staging", **HOOKS})
    prod = problems(jwt_secret=STRONG, demo_login=True, env={"APP_ENV": "production", **HOOKS})
    assert prod and "DEMO_LOGIN" in prod[0]

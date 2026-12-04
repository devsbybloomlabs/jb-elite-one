"""Public (free-mail) email domains. PLACEHOLDER list, shared by the customer portal (they can never be approved as a
customer's company domain, CSX-02) and Bloom lead matching (they never identify a company, MKT-04)."""

FREE_MAIL = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.com.ph", "yahoo.co.th", "yahoo.com.sg", "ymail.com", "rocketmail.com",
    "outlook.com", "outlook.ph", "hotmail.com", "hotmail.co.th", "live.com", "msn.com", "icloud.com", "me.com", "mac.com",
    "aol.com", "proton.me", "protonmail.com", "gmx.com", "mail.com", "zoho.com", "qq.com", "163.com", "126.com",
    "naver.com", "yandex.com", "singnet.com.sg",
})


def is_free_mail(domain: str | None) -> bool:
    return (domain or "").strip().lower() in FREE_MAIL

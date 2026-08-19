"""
SupportFlow AI - First-run seed data
Was made by Oleh Datsyk

Populates the knowledge base with a starter set of real support articles
and creates a couple of demo support agents so the app is immediately
usable after `init_db()`. Runs only when the relevant tables are empty, so
it never overwrites content you have edited.
"""
from sqlalchemy.orm import Session

import models
import knowledge_base as kb_service

DEFAULT_ARTICLES = [
    {
        "title": "Password Reset",
        "category": "Login",
        "tags": "password, reset, login, forgot password",
        "content": (
            "To reset your password, go to the login page and click 'Forgot Password'. "
            "Enter the email address associated with your account and we will send a "
            "password reset link. The link is valid for 30 minutes. If you do not receive "
            "the email within a few minutes, check your spam folder. After clicking the "
            "link, choose a new password that is at least 8 characters long. If you no "
            "longer have access to the email on file, contact support to verify your "
            "identity and update your account email."
        ),
    },
    {
        "title": "Account Login Problems",
        "category": "Login",
        "tags": "login, locked out, cannot log in, 2FA",
        "content": (
            "If you cannot log in, first confirm you are using the correct email address. "
            "Accounts are temporarily locked for 15 minutes after 5 failed login attempts "
            "for security reasons. If two-factor authentication (2FA) codes are not "
            "arriving, verify that your phone number or authenticator app is still valid; "
            "you can also use one of your saved backup codes. If the account remains "
            "inaccessible after these steps, our support team can manually verify your "
            "identity and restore access."
        ),
    },
    {
        "title": "Refund Policy",
        "category": "Refund",
        "tags": "refund, money back, return, cancellation",
        "content": (
            "Customers may request a full refund within 14 days of purchase if they are not "
            "satisfied, provided the product or subscription has not been substantially used. "
            "Refund requests after 14 days are reviewed on a case-by-case basis. Approved "
            "refunds are returned to the original payment method within 5-10 business days. "
            "Subscription refunds are prorated based on unused time remaining in the billing "
            "period. To request a refund, provide the order number and the reason for the "
            "request."
        ),
    },
    {
        "title": "Subscription Cancellation",
        "category": "Subscription",
        "tags": "cancel subscription, downgrade, billing cycle",
        "content": (
            "You can cancel your subscription at any time from Account Settings > "
            "Subscription > Cancel Plan. Cancelling stops future billing but does not "
            "automatically refund the current billing period; access continues until the "
            "end of the period you already paid for. To avoid being charged for the next "
            "cycle, cancel at least 24 hours before the renewal date. Cancelled accounts can "
            "be reactivated at any time before the plan formally expires."
        ),
    },
    {
        "title": "Billing Problems",
        "category": "Billing",
        "tags": "billing, duplicate charge, wrong amount, invoice",
        "content": (
            "If you were charged twice for the same order, this is usually caused by a "
            "temporary authorization hold that your bank has not yet released, or by a "
            "failed payment that was retried. Duplicate charges are automatically detected "
            "and refunded within 3-5 business days in most cases. If you see an unexpected "
            "amount, compare it against your current plan price on the Billing page; taxes "
            "and currency conversion can affect the final charge. For a detailed invoice, "
            "visit Account Settings > Billing > Invoice History."
        ),
    },
    {
        "title": "Shipping Information",
        "category": "Shipping",
        "tags": "shipping, delivery, tracking, package not arrived",
        "content": (
            "Standard shipping takes 5-7 business days domestically and 10-15 business days "
            "internationally. Expedited shipping (2-3 business days) is available at "
            "checkout for an additional fee. Once an order ships, a tracking number is "
            "emailed to the address on the order. If a package shows as delivered but has "
            "not been received, wait 24 hours as carriers sometimes mark packages delivered "
            "early, then contact support with the order number so a replacement or refund "
            "can be arranged."
        ),
    },
    {
        "title": "Contact Support",
        "category": "General Question",
        "tags": "contact, help, human agent, phone, email",
        "content": (
            "Support is available through this ticketing system 24/7, with AI-assisted "
            "responses for common questions and human agents handling complex or sensitive "
            "issues. Typical human response time is under 4 hours during business hours "
            "(9am-6pm, Monday-Friday) and within 24 hours on weekends. For urgent account "
            "security issues, mark the ticket priority as High or Critical so it is "
            "escalated immediately."
        ),
    },
    {
        "title": "Account Security",
        "category": "Account",
        "tags": "security, unauthorized access, suspicious activity, breach",
        "content": (
            "If you notice suspicious activity or believe your account has been accessed "
            "without authorization, change your password immediately and enable two-factor "
            "authentication if it is not already on. Review the 'Active Sessions' list in "
            "Account Settings and sign out any devices you do not recognize. Reports of "
            "unauthorized access are treated as high priority and are always escalated to a "
            "human security reviewer rather than closed automatically."
        ),
    },
    {
        "title": "Product Troubleshooting",
        "category": "Technical Support",
        "tags": "bug, not working, error, troubleshooting, technical issue",
        "content": (
            "For general technical issues, first try clearing your browser cache and "
            "cookies, or using the app's latest version. Most connectivity errors resolve "
            "after signing out and back in. If a specific feature has stopped working, note "
            "the exact error message and the steps that led to it, as this greatly speeds up "
            "diagnosis. Persistent bugs affecting core functionality are escalated to the "
            "engineering team, and affected customers are notified when a fix ships."
        ),
    },
]

DEFAULT_AGENTS = [
    {"name": "Jamie Rivera", "email": "jamie.rivera@supportflow.ai", "role": "Senior Support Agent"},
    {"name": "Morgan Lee", "email": "morgan.lee@supportflow.ai", "role": "Support Agent"},
    {"name": "Priya Nair", "email": "priya.nair@supportflow.ai", "role": "Support Team Lead"},
]


def seed_knowledge_base(db: Session) -> None:
    if db.query(models.KnowledgeArticle).count() > 0:
        # Still make sure the vector index matches the DB on startup.
        kb_service.rebuild_index(db)
        return
    for article in DEFAULT_ARTICLES:
        kb_service.create_article(
            db,
            title=article["title"],
            category=article["category"],
            content=article["content"],
            tags=article["tags"],
            enabled=True,
        )


def seed_agents(db: Session) -> None:
    if db.query(models.SupportAgent).count() > 0:
        return
    for agent in DEFAULT_AGENTS:
        db.add(models.SupportAgent(**agent))
    db.commit()


def seed_settings(db: Session) -> None:
    import config
    defaults = {
        "auto_resolve_threshold": str(config.DEFAULT_AUTO_RESOLVE_THRESHOLD),
        "human_review_threshold": str(config.DEFAULT_HUMAN_REVIEW_THRESHOLD),
        "default_provider_mode": "auto",
    }
    existing_keys = {s.key for s in db.query(models.Setting).all()}
    for key, value in defaults.items():
        if key not in existing_keys:
            db.add(models.Setting(key=key, value=value))
    db.commit()


def run_all_seeds(db: Session) -> None:
    seed_agents(db)
    seed_settings(db)
    seed_knowledge_base(db)

from .models import Project


def recent_projects(request):

    if not request.user.is_authenticated:
        return {}

    recent_projects = (
        Project.objects
        .exclude(last_opened_at__isnull=True)
        .order_by("-last_opened_at")[:3]
    )

    return {
        "recent_projects": recent_projects
    }


def google_oauth_status(request):
    """Expose Google Drive/Sheets OAuth token status to all templates."""
    if not request.user.is_authenticated:
        return {"google_oauth": None}

    try:
        from allauth.socialaccount.models import SocialToken
        from django.utils import timezone

        token_obj = (
            SocialToken.objects.filter(
                account__user=request.user,
                account__provider="google",
            )
            .select_related("account", "app")
            .first()
        )

        if token_obj is None:
            return {"google_oauth": {"linked": False, "expired": False, "email": ""}}

        expired = bool(token_obj.expires_at and token_obj.expires_at < timezone.now())
        return {
            "google_oauth": {
                "linked": True,
                "expired": expired,
                "email": token_obj.account.extra_data.get("email", ""),
            }
        }
    except Exception:
        return {"google_oauth": None}
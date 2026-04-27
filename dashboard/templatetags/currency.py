from django import template

from dashboard.utils import format_inr

register = template.Library()


@register.filter
def inr(value):
    try:
        return format_inr(value)
    except Exception:
        return value

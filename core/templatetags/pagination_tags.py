from django import template

register = template.Library()


@register.simple_tag(takes_context=False)
def pagination_params(request, page_number):
    """
    Returns a query string preserving all existing GET params except 'page', replacing it with the given page_number.
    Usage: href="?{% pagination_params request 3 %}"
    """
    params = request.GET.copy()
    params["page"] = page_number
    return params.urlencode()
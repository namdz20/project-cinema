# ticketing/templatetags/query_tags.py
from django import template
from urllib.parse import urlencode
from django.http import QueryDict

register = template.Library()


@register.simple_tag
def modify_query(**kwargs):
    query_dict = QueryDict(mutable=True)

    # Copy existing parameters from request
    for key, value_list in request.GET.lists():
        if key not in kwargs:
            for value in value_list:
                query_dict.appendlist(key, value)

    # Add/update new parameters
    for key, value in kwargs.items():
        if value is not None:
            query_dict[key] = str(value)

    return query_dict.urlencode()
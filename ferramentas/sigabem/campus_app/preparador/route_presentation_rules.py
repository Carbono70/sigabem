"""Presentation only: never round graph lengths, ranking or movement measures."""
from decimal import Decimal, ROUND_HALF_UP

VERSION = 'route-presentation-v3'

def estimated_distance(distance_m):
    """Describe the total estimated route length in tens of metres."""
    value = Decimal(str(distance_m))
    if not value.is_finite() or value < 0:
        raise ValueError('Distância estimada deve ser finita e não negativa.')
    if value < 10:
        return 'menos de 10 metros'
    tens = int((value / 10).quantize(Decimal('1'), rounding=ROUND_HALF_UP)) * 10
    return f'aproximadamente {tens} metros'

def route_title(origin, destination, alternative=None):
    """Canonical Unicode separators for every producer entry point."""
    title = f'{origin} → {destination}'
    return f'{title} · {alternative}' if alternative else title


def with_section_count(text, route):
    """Render only explicitly opted-in new descriptions; never mutate stored text."""
    if route.get('include_section_count') is not True or not route.get('sections'):
        return text
    count=len(route['sections'])
    return ('Este trajeto tem 1 trecho. ' if count==1 else f'Este trajeto tem {count} trechos. ')+text

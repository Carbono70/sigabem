"""Route introduction from physical length and the effective section partition."""
from decimal import Decimal, ROUND_HALF_UP, localcontext
from .config import ConfigurationError, _number


COMMENTS = {
    'include_section_count': (
        'presentation.include_section_count: booleano; true informa a quantidade real de trechos;',
        'false omite a quantidade. Contar após os cortes efetivos, inclusive ajustes manuais.'),
    'distance_rounding_m': (
        'presentation.distance_rounding_m: número finito >= 0, em metros reais.',
        '10 arredonda a múltiplos de 10 m; 5 a múltiplos de 5 m; 1 a metros; 0 sem arredondamento adicional.',
        'Empate positivo arredonda para cima; distância positiva abaixo do intervalo: menos de N metros.',
        'Distância sempre estimada. Afeta apenas a apresentação total, nunca cálculo, penalidades ou instruções métricas.')}


def validate_settings(settings):
    if not isinstance(settings, dict) or set(settings) != set(COMMENTS):
        raise ConfigurationError('presentation: informe include_section_count e distance_rounding_m, sem campos adicionais')
    if type(settings['include_section_count']) is not bool:
        raise ConfigurationError('presentation.include_section_count: use true ou false')
    _number(settings['distance_rounding_m'], 'presentation.distance_rounding_m')


def _display(value):
    text = format(value, 'f')
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    return text.replace('.', ',')


def distance_text(length_m, interval_m):
    _number(length_m, 'Comprimento real do trajeto')
    _number(interval_m, 'presentation.distance_rounding_m')
    length, interval = Decimal(str(length_m)), Decimal(str(interval_m))
    if interval and 0 < length < interval:
        return 'Distância estimada: menos de '+_display(interval)+(' metro.' if interval == 1 else ' metros.')
    # Extreme finite values are valid configuration values. Avoid overflow in
    # float division and retain metre-scale increments for large lengths.
    with localcontext() as context:
        context.prec = 700
        rounded = (length / interval).to_integral_value(rounding=ROUND_HALF_UP) * interval if interval else length
    return 'Distância estimada: aproximadamente '+_display(rounded)+(' metro.' if rounded == 1 else ' metros.')


def introduction(route, sections, settings):
    validate_settings(settings)
    text = distance_text(route['distance_m'], settings['distance_rounding_m'])
    if settings['include_section_count']:
        count = len(sections)
        text += f' O trajeto está dividido em {count} '+('trecho.' if count == 1 else 'trechos.')
    return text

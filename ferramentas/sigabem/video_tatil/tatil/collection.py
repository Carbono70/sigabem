"""Version 2 capture requests and optional telemetry, independent of tile colour."""
import copy
import re
from mission_exchange import require, timestamp
from .mission_rules import number

OPTIONS = [
    ('start_photo', 'Foto do início', 'Vista do local para confirmar onde a coleta começa.', 'media', True),
    ('end_photo', 'Foto do final', 'Vista do local onde a coleta termina.', 'media', True),
    ('start_alert_photo', 'Alerta no início, se houver', 'Foto próxima; registrar ausente ou não identificado quando necessário.', 'media', True),
    ('end_alert_photo', 'Alerta no final, se houver', 'Foto próxima; registrar ausente ou não identificado quando necessário.', 'media', True),
    ('detail_photo', 'Fotos de ocorrências', 'Juntas, danos, sujeira, tampas e ralos, quando encontrados.', 'media', True),
    ('video', 'Vídeo do segmento', 'Preservar o original. Referência de até 1 minuto, sem interromper a captura.', 'media', True),
    ('wetness', 'Condição de umidade', 'Seco, úmido, molhado, misto ou não informado.', 'answers', True),
    ('gps_endpoints', 'GPS no início e no final', 'Posição e precisão para orientar a chegada, sem bloquear.', 'sensors', True),
    ('gps_track', 'Trajeto por GPS', 'Amostras com horário e precisão, se disponíveis.', 'sensors', False),
    ('compass', 'Bússola', 'Orientação e referência magnética/verdadeira, se disponíveis.', 'sensors', True),
    ('orientation', 'Inclinação e posição do celular', 'Orientações sobre a captura, sem interromper a filmagem.', 'sensors', True),
    ('pace', 'Ritmo da caminhada', 'Avisos estimados, sem induzir pressa ou exigir velocidade exata.', 'sensors', True),
    ('altitude', 'Elevação / altitude', 'Com fonte e precisão vertical. Não mede a inclinação da calçada.', 'sensors', True),
    ('steps', 'Contador de passos', 'Se disponível; distinguir contagem nativa, estimativa e informação manual.', 'sensors', True),
]
DEFAULT_EMAIL = 'contact@example.invalid'


def defaults():
    return {group: {key: value for key, _, _, g, value in OPTIONS if g == group} for group in ('media', 'answers', 'sensors')}


def collection(value=None):
    result = defaults()
    if value is not None:
        require(isinstance(value, dict) and set(value) <= set(result), 'Opções de coleta desconhecidas.')
        for group, values in value.items():
            require(isinstance(values, dict) and set(values) <= set(result[group]), 'Pedido de coleta desconhecido.')
            require(all(type(v) is bool for v in values.values()), 'Opções de coleta devem ser sim/não.')
            result[group].update(values)
    return result


def return_contact(value=None):
    value = value if value is not None else {'email': DEFAULT_EMAIL}
    require(isinstance(value, dict) and set(value) <= {'email'}, 'Contato de retorno inválido.')
    email = value.get('email', '')
    require(isinstance(email, str) and len(email) <= 254 and (not email or re.fullmatch(r'[^\s@<>\r\n]+@[^\s@<>\r\n]+\.[^\s@<>\r\n]+', email)), 'E-mail de retorno inválido.')
    return {'email': email.strip()}


def validate_telemetry(obj):
    """Absent/unavailable sensors are valid. Present values must have honest units/provenance."""
    require(isinstance(obj, dict) and obj.get('schema_version') == 2, 'Use schema_version 2 no arquivo de sensores.')
    states = obj.get('capabilities', {})
    sensor_keys = set(defaults()['sensors'])
    require(isinstance(states, dict) and set(states) <= sensor_keys, 'Capacidades de sensores inválidas.')
    for value in states.values():
        require(isinstance(value, dict), 'Estado de sensor inválido.')
        require(type(value.get('requested')) is bool and type(value.get('available')) in (bool, type(None)), 'Disponibilidade de sensor inválida.')
        require(value.get('permission') in ('granted','denied','prompt','not_required','unknown'), 'Permissão de sensor inválida.')
        require(value.get('status') in ('collected','unavailable','denied','not_requested','not_collected','interrupted'), 'Coleta de sensor inválida.')
    samples = obj.get('samples', [])
    require(isinstance(samples, list) and len(samples) <= 20000, 'Número de amostras de sensores inválido.')
    last = -1
    for s in samples:
        require(isinstance(s, dict) and number(s.get('elapsed_ms'),0,86400000) and s['elapsed_ms'] >= last, 'Tempo das amostras deve ser crescente e relativo ao início da captura.')
        last = s['elapsed_ms']
        if s.get('timestamp'): timestamp(s['timestamp'])
        gps = s.get('gps')
        if gps is not None:
            require(isinstance(gps, dict) and number(gps.get('longitude'),-180,180) and number(gps.get('latitude'),-90,90), 'Coordenadas GPS inválidas.')
            nullable_number(gps, 'accuracy_m', 0)
        alt = s.get('altitude')
        if alt is not None:
            require(isinstance(alt, dict), 'Altitude inválida.')
            nullable_number(alt, 'meters', -15000, 100000); nullable_number(alt, 'accuracy_m', 0)
            require(alt.get('source') in ('geolocation','barometer','manual','unknown') and alt.get('reference') in ('wgs84_ellipsoid','mean_sea_level','relative','unknown'), 'Informe fonte e referência da altitude.')
        heading = s.get('compass')
        if heading is not None:
            require(isinstance(heading, dict) and heading.get('reference') in ('magnetic','true','unknown'), 'Referência da bússola inválida.')
            nullable_number(heading, 'degrees', 0, 360); nullable_number(heading, 'accuracy_deg', 0, 360)
        pose = s.get('orientation')
        if pose is not None:
            require(isinstance(pose, dict), 'Orientação inválida.')
            nullable_number(pose, 'pitch_deg', -180, 180); nullable_number(pose, 'roll_deg', -180, 180)
            require(pose.get('screen') in ('landscape','portrait','unknown'), 'Orientação da tela inválida.')
        pace = s.get('pace')
        if pace is not None:
            require(isinstance(pace, dict) and pace.get('source') in ('gps','motion_estimate','manual','unknown'), 'Fonte do ritmo inválida.')
            nullable_number(pace, 'speed_m_s', 0); nullable_number(pace, 'steps_per_min', 0)
    steps = obj.get('steps')
    if steps is not None:
        require(isinstance(steps, dict) and (steps.get('count') is None or type(steps['count']) is int and steps['count'] >= 0), 'Contagem de passos inválida.')
        require(steps.get('source') in ('native','motion_estimate','manual','unknown'), 'Fonte da contagem de passos inválida.')
        for key in ('method','version','quality'):
            require(isinstance(steps.get(key), str) and len(steps[key]) <= 200, 'Informe método, versão e qualidade dos passos.')
        require(number(steps.get('start_ms'),0,86400000) and number(steps.get('end_ms'),0,86400000) and steps['end_ms'] >= steps['start_ms'], 'Intervalo de passos inválido.')
    return obj


def nullable_number(obj, key, low=0, high=float('inf')):
    require(obj.get(key) is None or number(obj[key], low, high), 'Valor de sensor inválido: ' + key)


def telemetry_summary(obj):
    samples = obj.get('samples', [])
    altitudes = [s['altitude']['meters'] for s in samples if isinstance(s.get('altitude'), dict) and s['altitude'].get('meters') is not None]
    return dict(capabilities=copy.deepcopy(obj.get('capabilities',{})), sample_count=len(samples), steps=copy.deepcopy(obj.get('steps')),
                altitude_min_m=min(altitudes) if altitudes else None, altitude_max_m=max(altitudes) if altitudes else None)

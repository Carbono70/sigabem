"""Fresh, bounded-memory hashes of explicitly selected local model files."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from .config import ConfigurationError
from .recording_identity import _require, _sha256, _text

CHUNK_BYTES = 1024 * 1024


def _paths(names):
    _require(isinstance(names, (list, tuple)) and bool(names),
             'Informar a lista explícita de arquivos do modelo')
    seen = set()
    for name in names:
        _text(name, 'model_inventory.path')
        _require(not any(c in name for c in ('\\', ':', '\x00'))
                 and all(part not in ('', '.', '..') for part in name.split('/')),
                 'Inventário do modelo exige caminhos relativos POSIX')
        _require(name.casefold() not in seen, 'Arquivo duplicado no inventário do modelo')
        seen.add(name.casefold())
    return sorted(names)


def _signature(stat):
    # On Windows ctime is creation time, and fresh files can expose different
    # creation timestamps through path.stat and fstat without changing bytes.
    # Use content-relevant metadata there; POSIX ctime remains a change signal.
    base = stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
    return base if os.name == 'nt' else (*base, stat.st_ctime_ns)


def inventory_files(root, relative_paths):
    """Read all selected files afresh; never load a model or infer its dependencies.

    The adapter must explicitly select every file it actually uses. Extra files
    in the directory are not evidence of usage and are not silently included.
    """
    names = _paths(relative_paths)
    try:
        folder = Path(root).resolve(strict=True)
        _require(folder.is_dir(), 'Pasta do modelo inexistente ou inválida')
        result = {}
        for name in names:
            path = (folder / name).resolve(strict=True)
            _require(path.is_relative_to(folder), 'Arquivo do modelo fora da pasta selecionada: ' + name)
            _require(path.is_file(), 'Arquivo do modelo não é um arquivo regular: ' + name)
            before = path.stat()
            checksum = hashlib.sha256()
            read_bytes = 0
            with path.open('rb') as stream:
                opened = os.fstat(stream.fileno())
                _require(_signature(before) == _signature(opened),
                         'Arquivo do modelo mudou antes da leitura: ' + name)
                while chunk := stream.read(CHUNK_BYTES):
                    read_bytes += len(chunk)
                    checksum.update(chunk)
                after = os.fstat(stream.fileno())
            _require(_signature(opened) == _signature(after) == _signature(path.stat())
                     and read_bytes == opened.st_size,
                     'Arquivo do modelo mudou durante a leitura: ' + name)
            result[name] = checksum.hexdigest()
        return result
    except (OSError, ValueError, RuntimeError) as error:
        if isinstance(error, ConfigurationError):
            raise
        raise ConfigurationError('Não foi possível conferir os arquivos do modelo: ' + str(error)) from error


def verify_inventory(root, expected_inventory):
    """Require the pinned inventory to match fresh bytes; never update it silently."""
    _require(isinstance(expected_inventory, dict) and bool(expected_inventory),
             'Inventário esperado do modelo obrigatório')
    names = _paths(list(expected_inventory))
    for name in names:
        _sha256(expected_inventory[name], 'model_inventory.sha256')
    actual = inventory_files(root, names)
    changed = [name for name in names if actual[name] != expected_inventory[name]]
    _require(not changed,
             'Modelo divergente nos arquivos: ' + ', '.join(changed)
             + '. Revisar explicitamente a identificação/configuração do modelo antes de usar.')
    return actual

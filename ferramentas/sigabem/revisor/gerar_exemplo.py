"""Gera fixture sintética; não importa dados no acervo do usuário."""
from pathlib import Path
from test_core import example, pack
if __name__=='__main__':
    folder=Path(__file__).resolve().parent/'examples'; folder.mkdir(exist_ok=True)
    r,extra=example(); path=folder/'EXEMPLO-SINTETICO-A-B.zip'; path.write_bytes(pack(r,extra)); print(path)

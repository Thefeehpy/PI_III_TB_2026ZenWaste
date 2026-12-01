"""Motor puro: não importa Django, ORM, configurações ou provedores externos."""
from .dto import Grupo, Operacao, Resultado
from .motor import analisar
from .normalizacao import DadoInvalido, normalizar, arredondar_exibicao

__all__ = ['Grupo', 'Operacao', 'Resultado', 'analisar', 'DadoInvalido', 'normalizar', 'arredondar_exibicao']

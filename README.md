# PSYONIC Ability Hand — proyectos de investigación

Proyectos desarrollados con la prótesis biónica **PSYONIC Ability Hand** durante la
Estancia de Investigación en el Tecnológico de Monterrey, bajo la supervisión del
Prof. Luis Alberto Muñoz Ubando.

Cada carpeta es un proyecto terminado e independiente, con su propio README,
dependencias y resultados.

## Proyectos

| Carpeta | Proyecto | Estado | Resultado principal |
| --- | --- | --- | --- |
| [`01-control-por-voz`](01-control-por-voz/) | Control de la mano por voz en español con Whisper y un LLM | Terminado | 93.3 % de gestos correctos por voz, en silencio y con ruido; latencia mediana de 1.78 s |
| [`02-control-de-fuerza`](02-control-de-fuerza/) | Apretar un objeto blando hasta una fuerza objetivo (corriente de los motores) mientras una cámara mide cuánto se aplasta | En desarrollo | Fuerza controlada de 1.8 a 3.0 N con el pulgar (calibrada con báscula); el avance crece con la fuerza |

## La mano

- 6 grados de libertad: índice, medio, anular, meñique, flexión y rotación del pulgar.
- 30 sensores táctiles (6 por dedo, en la yema) y lectura de corriente por motor.
- Conexión USB-serial a 460800 baudios.
- Control desde Python con la librería oficial `ability_hand` de PSYONIC
  (se importa como `ah_wrapper`).

## Preparación común

Requiere Python 3.10 o superior. En Windows (CMD):

```
python -m venv .venv
.venv\Scripts\activate.bat
pip install ability_hand==0.2.2
```

Luego entra a la carpeta del proyecto e instala su `requirements.txt`.

Para revisar que la mano conecta, corre primero la herramienta de diagnóstico
(no mueve la mano):

```
py herramientas\00_diagnostico.py
py herramientas\00_diagnostico.py COM3    # para forzar un puerto
```

> **Importante:** no pongas ningún archivo llamado `ah_wrapper.py` en las carpetas
> de trabajo. Python lo importa en lugar de la librería oficial y la mano deja de
> responder.

## Estructura

```
psyonic-ability-hand-rhett/
├── README.md               este archivo
├── herramientas/           utilidades compartidas por todos los proyectos
│   └── 00_diagnostico.py
├── 01-control-por-voz/     un proyecto por carpeta
└── 02-control-de-fuerza/
```

## Créditos

- PSYONIC, librería [`ability_hand`](https://github.com/psyonicinc/ability-hand-api).
- Autor: Rhett Nieto.

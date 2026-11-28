# 02 — Control de fuerza con visión (Morf)

La mano aprieta un objeto blando hasta una **fuerza objetivo** y la sostiene,
mientras una cámara mide cuánto se aplasta el objeto. El objeto de prueba es un
*Morf Fidget Worm*: un juguete de capas de colores que se pliega al apretarlo y
regresa solo a su forma.

**Estado:** en desarrollo. El control de fuerza y la visión ya funcionan juntos,
y la fuerza ya está calibrada a Newtons (de 1.8 N a 3.0 N con el pulgar). Falta
correr la serie completa de fuerza contra compresión con la cámara.

<p align="center">
  <img src="fotos/interfaz_26.jpg" width="720" alt="Interfaz de fuerza + visión">
</p>

## Cómo funciona

### 1. Medir la fuerza sin sensor externo

Los sensores táctiles de la yema (FSR) casi no marcaban con el Morf, porque es
blando y lo toca fuera de la yema. Por eso la fuerza se estima con la
**corriente del motor**:

```
fuerza ≈ corriente medida − corriente en vacío a ese mismo avance
```

La corriente en vacío se mide una vez con `22_perfil_corriente.py`: el dedo
cierra en el aire varias veces y se guarda cuánta corriente necesita en cada
punto del recorrido (`perfil_corriente.csv`). Lo que sobra al apretar el Morf
es la fuerza que hace el dedo contra él. Está en **unidades de corriente**; su
equivalencia en Newtons sale de la [calibración con báscula](#calibración-a-newtons-23-nov-2026).

### 2. Control

1. **Acercando:** el dedo cierra rápido (0.5 unidades cada 20 ms) hasta detectar
   contacto. Los primeros 0.3 s se ignoran por el pico de corriente al arrancar.
2. **Apretando:** pasos pequeños proporcionales al error (máx. 0.15 cada 50 ms),
   con la fuerza filtrada por promedio móvil.
3. **LISTO:** la fuerza se mantiene 0.5 s dentro del objetivo ± 10 %.
4. **Sosteniendo:** sigue corrigiendo con histéresis, porque el Morf se acomoda
   y la fuerza baja si solo se mantiene la posición.

**Seguridad:** la orden nunca va más de 3 unidades delante de la posición real
(evita apretones bruscos), avance máximo de 50 unidades, fuerza máxima, tiempo
límite de 25 s y regreso a HOME al terminar o con Ctrl+C.

### 3. Visión

`24_vision_morf.py` usa una Logitech C920 con OpenCV:

- Fija exposición, balance de blancos y enfoque para que la imagen no cambie a
  media prueba.
- Detecta el Morf por color (pixeles saturados y brillantes, la mancha más
  cercana al centro) y mide su alto, ancho y el porcentaje de cada color.
- **Compresión** = cuánto se acorta el Morf a lo largo de su eje respecto a la
  referencia tomada justo antes de apretar. El eje se decide solo: es el lado
  más largo del Morf sin apretar.

## Configuración que funciona

Después de varias pruebas (Morf acostado, de lado, con cuatro dedos), la que sí
lo pliega es:

- Morf **parado sobre la palma**, con el azul abajo.
- **Solo el pulgar**, girado hacia la palma (`rotación −90`), empujando el Morf
  desde arriba.
- Con cuatro dedos o con el Morf acostado se aplastaba solo ~6 %: el Morf se
  pliega de punta a punta, no de lado.

## Resultados: serie con el pulgar (9 nov 2026)

| Objetivo | ¿Llegó? | Tiempo a LISTO | Fuerza sostenida (promedio) | Posición final del pulgar |
|---|---|---|---|---|
| 0.2 | Sí | 11.5 s | 0.19 | 46.4 |
| 0.3 | Sí | 12.0 s | 0.29 | 53.4 |
| 0.4 | Sí | 7.7 s | 0.38 | 58.1 |
| 0.5 | Sí | 8.9 s | 0.46 | 63.1 |
| 0.6 | No (tiempo agotado) | — | se quedó en ~0.48 | 63.8 |

- **Mientras más fuerza se pide, más avanza el pulgar** (46 → 53 → 58 → 63):
  el Morf se aplasta de forma progresiva y repetible.
- **Límite con un solo dedo: ~0.5.** Con 0.6 el pulgar se detuvo en 63.8 (casi
  igual que con 0.5) y la fuerza no pasó de ~0.48; a los 13.5 s la corriente cayó
  a cero sin que el pulgar se moviera, lo que apunta a que la mano cortó el motor
  por protección. Por eso la interfaz no deja pedir más de 0.5.
- Los CSV de cada corrida están en [`resultados/serie_pulgar/`](resultados/serie_pulgar/)
  y las fotos de 0.2, 0.3 y 0.4 en [`fotos/`](fotos/). Estas fotos se tomaron con
  el celular a mano, así que no sirven para medir; por eso se agregó la cámara fija.

Videos de la interfaz funcionando con la mano real: [`demo/`](demo/).

## Calibración a Newtons (23 nov 2026)

Una báscula de cocina (resolución de 1 g) se puso **sobre la palma**, en el lugar
del Morf, y se le hizo TARE ya acomodada. El pulgar, con la misma rotación −90,
empujó el plato con cada objetivo **tres veces**. La lectura bajaba un poco mientras
sostenía, así que se anotaron el inicio y el final y se usó el punto medio.

| Objetivo | Corridas (g) | Promedio | Fuerza | Variación entre corridas |
|---|---|---|---|---|
| 0.2 | 186, 194, 174 | 184 g | **1.81 N** | 5 % |
| 0.3 | 247, 220, 262 | 243 g | **2.38 N** | 9 % |
| 0.4 | 268, 281, 304 | 284 g | **2.79 N** | 6 % |
| 0.5 | 303, 302, 318 | 308 g | **3.02 N** | 3 % |

```
N ≈ 4.04 × unidades + 1.09      (válido solo de 0.2 a 0.5; R² = 0.90, error típico ±0.17 N)
```

- **No es proporcional y se va aplanando:** cada +0.1 agrega menos fuerza
  (+59 g, +41 g, +23 g). Cuadra con el techo que se vio con 0.6.
- **La fuerza real baja un poco mientras sostiene** (en promedio 4 g con 0.2 y
  19 g con 0.5), aunque la fuerza estimada por corriente se ve estable.
- Con esta conversión, las fuerzas sostenidas sobre el Morf (0.19 a 0.46)
  equivalen a unos **1.9 a 2.9 N**.
- `25_fuerza_vision.py` y `26_ui_fuerza_vision.py` ya muestran la fuerza en N junto
  a las unidades (en vivo, en la tabla de corridas y en la columna
  `fuerza_N_estimada` del resumen).

Datos: [`resultados/calibracion/calibracion_bascula_20261123.csv`](resultados/calibracion/calibracion_bascula_20261123.csv).

## Scripts

| Script | Qué hace | ¿Mueve la mano? |
|---|---|---|
| `20_leer_fuerza.py` | Lee los sensores de la yema (FSR) para ver cuánto marcan | No |
| `21_apretar_a_fuerza.py` | Aprieta a una fuerza objetivo (consola, sin visión) | Sí |
| `22_perfil_corriente.py` | Mide la corriente en vacío de cada dedo → `perfil_corriente.csv` | Sí, en el aire |
| `24_vision_morf.py` | Solo cámara: detecta y mide el Morf en vivo | No |
| `25_fuerza_vision.py` | El 21 + la cámara (consola) | Sí |
| `26_ui_fuerza_vision.py` | **Interfaz con botones** del 25 | Sí |

## Cómo correrlo

Primero la preparación común del [README principal](../README.md). Luego, en esta
carpeta:

```
pip install -r requirements.txt
cd scripts
```

1. **Una sola vez**, con la mano vacía, mide el perfil de corriente (sale
   `perfil_corriente.csv` en la carpeta donde lo corres):
   ```
   py 22_perfil_corriente.py --dedos pulgar --rot-pulgar -90
   ```
   `datos/perfil_corriente_ejemplo.csv` es el que se usó en estas pruebas; sirve
   como referencia, pero cada mano debe medir el suyo.
2. Revisa que la cámara vea el Morf:
   ```
   py 24_vision_morf.py
   ```
3. Abre la interfaz:
   ```
   py 26_ui_fuerza_vision.py
   ```
   **Conectar mano** → acomoda el Morf → elige el objetivo → **Apretar**.
   **STOP / Abrir** detiene todo en cualquier momento.

Cada corrida guarda en `resultados/`: un CSV con fuerza, posición y medidas de la
cámara renglón por renglón; tres fotos (inicio, LISTO y final), y un renglón en
`resumen_fuerza_vision.csv` con la fuerza y la compresión promedio.

Sin interfaz, lo mismo por consola:
```
py 25_fuerza_vision.py --dedos pulgar --senal corriente --objetivo 0.3 --rot-pulgar -90 --sostener 5
```

### Consejos para la cámara

- De lado, a la altura de la mesa, viendo el Morf completo.
- Buena luz (una lámpara apuntando al Morf) y un fondo liso.
- Sin cables rojos u objetos de colores pegados al Morf: la detección es por color.

## Pendientes

- [x] Convertir las unidades de corriente a **Newtons** con una báscula de cocina.
- [ ] Pedir el objetivo directamente en Newtons y compensar la caída de fuerza al sostener.
- [ ] Repetir la serie 0.2–0.5 con la cámara fija y armar la tabla fuerza contra compresión.
- [ ] Volver a medir el perfil del pulgar exactamente a −90 (el actual se midió a −75).

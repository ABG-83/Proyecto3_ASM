# Simulador de escritorio del banco (V4.0)

Compila el firmware real (`firmware/BancoFrenado/Banco.h`) contra una planta simulada. Sirve para
probar lógica, protecciones, extras y scripts **sin hardware**. No reemplaza los ensayos en el banco.

```text
g++ -std=c++17 -O1 -IProyecto3/tests/simulador/stubs_sim -IProyecto3/firmware/BancoFrenado Proyecto3/tests/simulador/simulador_banco.cpp -o build/simulador
FRENO_REAL=1 SEED=1 build/simulador PPR8 LIBRE0 FRENO3000 SOSTEN1 PIDEXP1 U0.27 ABS1 OA wait9000
```

- `FRENO_REAL=1`: curva estática del freno medida el 03/12/2026 (1238 µs → 65 rpm, 1250 µs → 51 rpm,
  bloqueo pasando ~1256 µs). Es el modelo recomendado.
- `SEED=n`: cambia la posición y la desigualdad de las 8 marcas.
- `--interactivo`: lee órdenes por stdin; `@wait N` avanza N ms simulados y responde `@@ok`.
  Lo usa la prueba de `capturar_lote.py` como si fuera el puerto serie.

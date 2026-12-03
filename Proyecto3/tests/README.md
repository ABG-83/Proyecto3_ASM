# Verificación V3.6 sin hardware

Ejecutar desde la raíz del repositorio. Ningún test abre un puerto serie,
carga firmware ni valida físicamente la planta. Los stubs se usan solo en
el arnés de escritorio; el firmware oficial nunca los incluye al compilarse.

Python 3.11 o posterior, entorno aislado y dependencias de análisis:

```text
python -m venv build/venv
build/venv/Scripts/python.exe -m pip install numpy scipy control matplotlib pytest
build/venv/Scripts/python.exe -m pytest Proyecto3/tests/test_v36.py -q -p no:cacheprovider --basetemp=build/pytest --junitxml=build/python-tests.xml
```

Para capturar físicamente se necesita además pyserial; los tests no lo necesitan.
Evitar archivos `__pycache__` en fuentes usando PYTHONDONTWRITEBYTECODE=1.

Autopruebas C++ con un compilador de escritorio C++17:

```text
g++ -std=c++17 -IProyecto3/firmware/BancoFrenado Proyecto3/tests/verificar_nucleo.cpp -o build/verificar_nucleo.exe
build/verificar_nucleo.exe
g++ -std=c++17 -Wall -Wextra -IProyecto3/tests/stubs -IProyecto3/firmware/BancoFrenado Proyecto3/tests/verificar_seguridad.cpp -o build/verificar_seguridad.exe
build/verificar_seguridad.exe
```

En esta máquina se usó `python -m ziglang c++` en lugar de g++ (paquete Zig
instalado únicamente en build/venv). Para reproducirlo en PowerShell:

```powershell
$env:ZIG_GLOBAL_CACHE_DIR = Join-Path (Get-Location) 'build/zig-global'
$env:ZIG_LOCAL_CACHE_DIR = Join-Path (Get-Location) 'build/zig-local'
```

Regresión histórica: `test_historical_regression_oa_and_coast` verifica las
cantidades exactas de las seis capturas históricas. Las dos de `ajuste/brutos`
son capturas mezcladas y el lector las rechaza; el informe registra sus líneas.
No editar los originales para conseguir aceptación.

Compilación del sketch oficial con PlatformIO, sin upload ni monitor:

```text
platformio run --project-dir Proyecto3/tests/esp32s3
```

La configuración verifica ESP32-S3 con USB Hardware CDC y CDC al arrancar.
La ejecución registrada usa plataforma 7.1.3 y core Arduino 2.0.17 instalado.
La configuración del IDE documentada con core 3.x necesita su propia compilación
antes de una carga con esa versión. El descriptor DevKitC-1 permite verificar
el objetivo ESP32-S3; confirmar memoria y placa reales antes de una carga manual.

## Cierre reproducible desde Proyecto3

`& .\scripts\Verificar-CierreV36.ps1` ejecuta el análisis por cohortes dos veces
y exige SHA256 idénticos en resultados, tablas y figuras; después corre toda
la suite Python y los cuatro arneses `nucleo`, `seguridad`, `logger` y
`reset_sensor`, compila firmware sin carga y compila/renderiza el paper.
Requiere las herramientas locales de `../build` descritas en el informe de cierre.

El arnés `verificar_reset_sensor.cpp` reproduce el intercalado entre reset y
muestreo. Antes de mover reloj/GPIO dentro del bloqueo falla en
`reset_callback_interleaving_no_false_gap`; después verifica todos los campos,
rollover, dos pulsos nuevos, bloqueo manual en actividad y orden antes de motor.
`test_cierre_v36.py` cubre el segundo inicio antes de enviar y después de FIN,
los intervalos reales recuperados y las hipótesis matemáticas/de simulación.
Los casos sintéticos están etiquetados y nunca entran al ajuste experimental.

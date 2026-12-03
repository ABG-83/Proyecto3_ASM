// =============================================================================
// Antibloqueo.h — archivo de la estructura inicial (no se compila: BancoFrenado.ino
// solo incluye Banco.h).
//
// EXTRA 1 "antibloqueo simplificado" IMPLEMENTADO en V4.0:
//   - deteccion: control::LockDetector en ControlCore.h (intervalo real vs intervalo
//     esperado con la misma marca una vuelta antes, y piso de velocidad corregida);
//   - accion: absTrigger() y el bloque "EXTRA 1" de controlTick() en Banco.h;
//   - comandos ABS1/ABS0 ABSR ABSV ABSMS ABSK (requieren PIDEXP1 + SOSTEN1);
//   - procedimiento y justificacion de umbrales: documentacion/ensayos/Procedimiento_Extras_V40.md.
// Se denomina antibloqueo simplificado; NO mide deslizamiento rueda-vehiculo.
// =============================================================================
#pragma once

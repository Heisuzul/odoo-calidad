# Lecciones aprendidas

## Aciertos que repetiríamos
- Definir factores, criterios, métricas y umbrales de aceptación antes de medir, y numerar los escenarios (PNF-001 a PNF-008) retomando las fichas técnicas del proyecto.
- Usar scripts reproducibles con datos fijos (200 productos, 20 reglas, semilla fija en la carga): pudimos repetir las pruebas 01 y 04 después de corregir errores y comparar en las mismas condiciones.
- Reportar media, mediana, p95 y desviación, y no solo el promedio: con 20 usuarios la media fue 251 ms pero el p95 llegó a 578 ms, algo que el promedio oculta.
- Combinar dos instrumentos de seguridad (script propio y OWASP ZAP): coincidieron en cabeceras faltantes, SameSite, CSP y gestor de bases de datos expuesto, lo que da más confianza en esos hallazgos.
- Incluir una comprobación previa y el estado «No evaluada» en el script de seguridad: evita presentar como aprobada una prueba que no pudo ejecutarse.

## Aspectos a mejorar en otra ocasión
- Ejecutar la prueba de fuerza bruta al final. La primera corrida la hizo a mitad del script, Odoo bloqueó temporalmente el login y varias verificaciones dieron resultados falsos que hubo que descartar y repetir.
- Seguir el orden del procedimiento: se ejecutaron las pruebas de tiempos antes de preparar los 200 productos y hubo que repetirlas.
- Medir con el servidor en otra máquina o con límites de CPU en Docker: cliente y servidor compartieron computador y compitieron por recursos.
- Muestrear CPU y memoria con mayor frecuencia y durante más tiempo: docker stats dio una muestra cada unos 2 s (7 por nivel). Y expresar la CPU como porcentaje de la capacidad desde el diseño, porque Docker la reporta por núcleo (picos de más de 700 %).
- Validar el resultado esperado de cada verificación de seguridad contra la documentación de Odoo antes de ejecutar: Z1 (lectura de existencias por un usuario interno) puede ser comportamiento por diseño, no un defecto.
- Ampliar el alcance: la carga máxima fue de 20 usuarios virtuales y 15 iteraciones; no se probó estabilidad prolongada ni el punto de quiebre, ni se aplicó el cuestionario de percepción.

// Parámetros del vigilante de salud (etapa 6, F5). Es el código del nodo «Parámetros» de salud_recepcion.json.
// Cambiar de modo es cambiar `modo`, y nada más:
//   'empujado'  la PC manda el latido cada 5 minutos (vigilante_salud.py) y el tic de n8n solo mira el silencio. Es el de hoy.
//   'directo'   n8n consulta url_salud en cada tic. Para cuando el servicio esté en un servidor que n8n alcance; la clave va
//               en la variable RECEPCION_API_CLAVE de n8n, nunca aquí.
// Los mismos valores están en cierre_semanal/juez_salud.py (POR_OMISION), para el modo local del vigilante.
const P = {
  modo: 'empujado',
  url_salud: 'http://SERVIDOR:8080/api/v1/salud',
  utc_horas: -4,                                                    // la hora de la empresa (sin horario de verano)
  // Cuándo el silencio es una falla (1 = lunes). 09:00 a 17:00 MIENTRAS EL SERVICIO ESTÉ EN LA LAPTOP (decisión del 11/11/2026:
  // llega después de las 07:00 y se va antes de las 19:00). En el servidor vuelve a '07:00' y '19:00'.
  horario: { dias: [1, 2, 3, 4, 5], desde: '09:00', hasta: '17:00' },
  silencio_min: 15,                                                 // sin latido por más de esto, en horario: «no responde o la PC está apagada»
  confirmar: 2,                                                     // una alerta sale si aparece en 2 latidos seguidos
  resolver: 2,                                                      // y se da por resuelta con 2 latidos sin ella
  cierre: {
    completa: { desde: '07:30', hasta: '18:10', max_min: 45 },      // la vuelta de cada media hora
    corta: { desde: '07:05', hasta: '18:55', max_min: 20 },         // la vuelta de cada 10 minutos
    avisar_error: true,                                             // y si la última vuelta completa terminó con error
  },
  destinos_respaldo: [],                                            // chats a quienes avisar si la PC nunca mandó su lista
};
return $input.all().map(i => ({ json: Object.assign({}, i.json, { P }) }));

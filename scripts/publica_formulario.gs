/**
 * Crea el formulario «Publica tu evento» de Agenda SDQ y su hoja de respuestas, en la cuenta de Google de quien lo corre.
 *
 * Cómo usarlo (una sola vez):
 *   1. Abre https://script.google.com con la cuenta de Google de Agenda SDQ y crea un proyecto nuevo.
 *   2. Borra lo que trae y pega este archivo completo. Guarda.
 *   3. Elige la función crearFormulario y pulsa Ejecutar. Google pide permiso para crear formularios y hojas: acéptalo
 *      (si dice «Google no ha verificado esta aplicación», es porque el script es tuyo: Avanzado > Ir a ...).
 *   4. En el registro de ejecución salen tres enlaces: el público del formulario (el que va en el sitio), el de edición y
 *      el de la hoja. El enlace público va en FORMULARIO_URL de agenda/paginas.py.
 *
 * Los títulos de las preguntas son los que lee agenda/envios.py: si cambias uno aquí, cámbialo allá también.
 * Google Forms no deja subir archivos sin iniciar sesión con Google, así que el flyer se pide como enlace.
 */
function crearFormulario() {
  var form = FormApp.create('Publica tu evento · Agenda SDQ');
  form.setDescription(
    'Envía un evento cultural en Santo Domingo para la agenda de agendasdq.com. Es gratis y no hace falta cuenta.\n\n' +
    'Cada envío lo revisa una persona antes de publicarse y lo comparamos con el enlace oficial que nos des. ' +
    'Si todavía no hay hora o precio, déjalos en blanco: en la agenda saldrán «por confirmar». ' +
    'Criterio completo: https://agendasdq.com/publica/');
  form.setCollectEmail(false);
  form.setAllowResponseEdits(false);
  form.setProgressBar(false);
  form.setConfirmationMessage(
    '¡Gracias! Revisamos cada envío antes de publicarlo; puede tardar unos días. ' +
    'Si falta algo y dejaste tu correo, te escribimos.');

  form.addTextItem().setTitle('Título del evento').setRequired(true);

  form.addDateItem().setTitle('Fecha')
    .setHelpText('Si hay varias funciones, pon aquí la primera y las demás abajo.')
    .setRequired(true);
  form.addTimeItem().setTitle('Hora de inicio')
    .setHelpText('Déjala en blanco si todavía no se sabe.');
  form.addParagraphTextItem().setTitle('Otras fechas y horas')
    .setHelpText('Opcional. Una por línea, por ejemplo: sábado 12 de diciembre, 8:30 p. m.');

  form.addTextItem().setTitle('Lugar')
    .setHelpText('Nombre de la sala, galería, bar o espacio.')
    .setRequired(true);
  form.addTextItem().setTitle('Dirección o sector')
    .setHelpText('Opcional. Por ejemplo: Calle Las Damas, Ciudad Colonial.');

  var precio = form.addMultipleChoiceItem().setTitle('Precio').setRequired(true);
  precio.setChoiceValues(['Gratis', 'De pago', 'Todavía no se sabe']);
  form.addTextItem().setTitle('Monto en RD$')
    .setHelpText('Solo si es de pago. Un monto (500) o un rango (800 a 1,500).');

  var cat = form.addCheckboxItem().setTitle('Categoría')
    .setHelpText('Marca una o dos.')
    .setRequired(true);
  cat.setChoiceValues(['Música', 'Teatro', 'Danza', 'Arte', 'Cine', 'Gastronomía', 'Literatura u otra cultura']);
  cat.setValidation(FormApp.createCheckboxValidation().requireSelectAtMost(2).build());

  var url = FormApp.createTextValidation().requireTextIsUrl()
    .setHelpText('Escribe un enlace completo, que empiece con https://').build();
  form.addTextItem().setTitle('Enlace oficial')
    .setHelpText('Página del evento, boletería o publicación del organizador (Instagram vale). Con él verificamos los datos.')
    .setValidation(url)
    .setRequired(true);
  form.addTextItem().setTitle('Enlace al flyer')
    .setHelpText('Opcional. Un enlace a la imagen o a la publicación donde aparece.')
    .setValidation(FormApp.createTextValidation().requireTextIsUrl().build());

  form.addParagraphTextItem().setTitle('Descripción breve')
    .setHelpText('Opcional, hasta 280 caracteres.')
    .setValidation(FormApp.createParagraphTextValidation().requireTextLengthLessThanOrEqualTo(280).build());

  var quien = form.addMultipleChoiceItem().setTitle('¿Quién envía?').setRequired(true);
  quien.setChoiceValues(['Organizo el evento', 'Trabajo en el lugar', 'Voy a ir o lo vi anunciado']);

  form.addTextItem().setTitle('Correo de contacto')
    .setHelpText('Opcional. Solo para preguntarte si falta algo. No se publica.')
    .setValidation(FormApp.createTextValidation().requireTextIsEmail().build());

  // Hoja de respuestas, con dos columnas de revisión a la derecha.
  var hoja = SpreadsheetApp.create('Publica tu evento · respuestas');
  hoja.setSpreadsheetLocale('es_DO');
  hoja.setSpreadsheetTimeZone('America/Santo_Domingo');
  form.setDestination(FormApp.DestinationType.SPREADSHEET, hoja.getId());
  SpreadsheetApp.flush();

  var respuestas = hoja.getSheets().filter(function (s) { return s.getFormUrl(); })[0] || hoja.getSheets()[0];
  var ultima = respuestas.getLastColumn();
  if (ultima >= 10) {  // los títulos de las preguntas ya están en la fila 1
    respuestas.getRange(1, ultima + 1, 1, 2).setValues([['Estado', 'Notas de revisión']]).setFontWeight('bold');
    var estados = SpreadsheetApp.newDataValidation()
      .requireValueInList(['Pendiente', 'Aprobado', 'Rechazado', 'Publicado'], true).build();
    respuestas.getRange(2, ultima + 1, 999, 1).setDataValidation(estados);
    respuestas.setFrozenRows(1);
  } else {
    Logger.log('Aviso: la hoja todavía no tiene los títulos de las preguntas. Agrega a mano, a la derecha de la ' +
               'última columna, dos columnas llamadas «Estado» y «Notas de revisión».');
  }
  hoja.getSheets().forEach(function (s) {
    if (s.getSheetId() !== respuestas.getSheetId() && s.getLastRow() === 0) hoja.deleteSheet(s);
  });

  Logger.log('Formulario (enlace público, va en el sitio): ' + form.getPublishedUrl());
  Logger.log('Formulario (edición): ' + form.getEditUrl());
  Logger.log('Hoja de respuestas: ' + hoja.getUrl());
}

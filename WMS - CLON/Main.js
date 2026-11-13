/**
 * ============================================================================
 * WMS UNIFIED V10.1 - PUNTO DE ENTRADA (Main.gs)
 * ============================================================================
 */

function doGet(e) {
  // CLAVE: Debe ser createTemplateFromFile, NO createHtmlOutputFromFile
  const template = HtmlService.createTemplateFromFile('Index');
  
  const htmlOutput = template.evaluate();
  
  return htmlOutput
    .setTitle('WMS DPE Unified v10.1')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.DEFAULT)
    .addMetaTag('viewport', 'width=device-width, initial-scale=1, maximum-scale=1, user-scalable=0')
    .setSandboxMode(HtmlService.SandboxMode.IFRAME);
}

function include(filename) {
  // CLAVE: Debe usar createTemplateFromFile().evaluate() para permitir recursividad
  return HtmlService.createTemplateFromFile(filename).evaluate().getContent();
}
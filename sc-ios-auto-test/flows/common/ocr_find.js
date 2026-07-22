var serverPort = typeof UI_SERVER_PORT !== 'undefined' ? UI_SERVER_PORT : '3100';
var wdaPort = typeof WDA_PORT !== 'undefined' ? WDA_PORT : '8432';
var targetText = typeof OCR_TEXT !== 'undefined' ? OCR_TEXT : '';

try {
    var url = 'http://localhost:' + serverPort + '/ocr?wdaPort=' + wdaPort + '&text=' + encodeURIComponent(targetText);
    var resp = http.get(url);
    var data = json(resp.body);
    output.found = data.found || false;
    output.text = data.text || '';
    output.confidence = data.confidence || 0;
    output.x = data.center_x_pct ? (Math.round(data.center_x_pct) + '%') : '0';
    output.y = data.center_y_pct ? (Math.round(data.center_y_pct) + '%') : '0';
    output.center_x = data.center_x || 0;
    output.center_y = data.center_y || 0;
} catch (e) {
    output.ocrError = String(e);
    output.found = false;
    output.text = targetText;
    output.x = '0';
    output.y = '0';
}

var serverPort = typeof UI_SERVER_PORT !== 'undefined' ? UI_SERVER_PORT : '3100';
var wdaPort = typeof WDA_PORT !== 'undefined' ? WDA_PORT : '8432';

try {
    var resp = http.get('http://localhost:' + serverPort + '/check?wdaPort=' + wdaPort);
    var data = json(resp.body);
    output.page = data.page;
    output.popups = data.popups;
    output.srcLen = data.srcLen;
} catch (e) {
    output.checkUiError = String(e);
    output.page = { name: 'unknown' };
    output.popups = { list: '' };
}
